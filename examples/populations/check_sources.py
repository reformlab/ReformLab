#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Say which public sources of the populations changed, or no longer answer, and which population they touch.

GitHub runs it each week (``.github/workflows/sources.yml``). It reads the sources in the recipes of
``data/populations/`` and in the descriptions of populations, and changes nothing.

It first asks for the headers alone. A file is then downloaded, unless its date says that it is older than the
day it was read.

A site can close its addresses to automated readers, in its ``robots.txt`` or by refusing the request. The
source is then "not controlled", and nothing else is tried.

    uv run python examples/populations/check_sources.py [FOLDER OF THE REPOSITORY]
"""

from __future__ import annotations

import hashlib
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from email.utils import format_datetime, parsedate_to_datetime
from http.client import HTTPException
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import yaml

from reformlab.text import Text, in_both, read_written

READER = "weekly-source-check"  # the name given to the sites
TIMEOUT_SECONDS = 120
TRIES = 3
REFUSED = (401, 403, 405, 406, 429, 451)
NO_HEADERS_ALONE = (405, 501)  # what a site says when it only knows how to send the whole file


@dataclass(frozen=True)
class Verdict:
    """What the control says of a source, and what to do about it, if anything."""

    says: Text
    fix: Text | None = None
    alarm: bool = False


SAME = Verdict(Text("unchanged", "inchangée"))
ANSWERS = Verdict(
    Text(
        "still there. Its figures were copied by hand", "toujours là. Ses chiffres ont été recopiés à la main"
    )
)
CHANGED = Verdict(
    Text("the file changed", "le fichier a changé"),
    Text(
        "Compare it with the one used, then build the population again: its figures may move",
        "Comparez-le avec celui utilisé, puis refaites la population : ses chiffres peuvent bouger",
    ),
    alarm=True,
)
GONE = Verdict(
    Text("nothing is at this address any more", "il n'y a plus rien à cette adresse"),
    Text("Look for the new address, or keep a copy", "Cherchez la nouvelle adresse, ou gardez une copie"),
    alarm=True,
)
SILENT = Verdict(
    Text(f"no answer, after {TRIES} tries", f"pas de réponse, après {TRIES} essais"),
    Text("Start the control again tomorrow", "Relancez le contrôle demain"),
    alarm=True,
)
CLOSED = Verdict(
    Text("not controlled: the site refuses automated readers", "non contrôlée : le site refuse les robots"),
    Text("Open it by hand from time to time", "Ouvrez-la à la main de temps en temps"),
)
UNKNOWN = Verdict(
    Text(
        "not controlled: the site does not say if automated readers may come",
        "non contrôlée : le site ne dit pas si les robots peuvent venir",
    ),
    CLOSED.fix,
)


@dataclass
class Source:
    """A public file or page, with the populations made from it."""

    title: Text
    address: str
    sha256: str | None
    read_on: date | None
    populations: list[str] = field(default_factory=list)


def sources_of(repository: Path) -> list[Source]:
    """Return each address once, from the recipes and the descriptions of the repository."""
    recipes = sorted(repository.glob("data/populations/*/recipe.json"))
    descriptions = sorted(
        [
            *repository.glob("data/populations/**/description.yaml"),
            *repository.glob("tests/fixtures/**/description.yaml"),
            *repository.glob("examples/populations/*/description.yaml"),
        ]
    )
    found: dict[str, Source] = {}
    for path in [*recipes, *descriptions]:
        population: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))  # JSON is YAML too
        for one in population["sources"]:
            address = one.get("file") or one["url"]
            try:
                read_on = date.fromisoformat(str(one["downloaded"]))
            except ValueError:
                read_on = None
            title = in_both(read_written(one["title"]))
            source = found.setdefault(address, Source(title, address, one.get("sha256"), read_on))
            if population["id"] not in source.populations:
                source.populations.append(population["id"])
    return list(found.values())


class Control:
    """Asks each site once for its rules, then for each file."""

    def __init__(self, pause_seconds: float = 30) -> None:
        self.pause_seconds = pause_seconds
        self.rules: dict[str, RobotFileParser | Verdict] = {}

    def verdict(self, source: Source) -> Verdict:
        """Say if a source is still what the population was made from."""
        site = "{0.scheme}://{0.netloc}".format(urlsplit(source.address))
        if site not in self.rules:
            self.rules[site] = self._rules_of(site)
        rules = self.rules[site]
        if isinstance(rules, Verdict):
            return rules
        if not rules.can_fetch(READER, source.address):
            return CLOSED
        for left in reversed(range(TRIES)):
            try:
                if self._is_as_read(source):
                    return SAME if source.sha256 else ANSWERS
                return SAME if self._read(source) == source.sha256 else CHANGED
            except (OSError, HTTPException) as exc:
                code = exc.code if isinstance(exc, urllib.error.HTTPError) else 0
                if code == 304:  # not modified since the day it was read
                    return SAME
                if code in REFUSED:
                    return CLOSED
                if 400 <= code < 500:
                    return GONE
                # The network, or the server today: another try can work
                print(f"{source.address}: {exc}", file=sys.stderr, flush=True)
            if left:
                time.sleep(self.pause_seconds)
        return SILENT

    def _rules_of(self, site: str) -> RobotFileParser | Verdict:
        """Read the rules of a site for automated readers. A site without a file allows everything."""
        rules = RobotFileParser()
        try:
            with _ask(f"{site}/robots.txt") as answer:
                rules.parse(answer.read().decode("utf-8", "replace").splitlines())
        except urllib.error.HTTPError as exc:
            if exc.code in REFUSED:
                return CLOSED
            if exc.code >= 500:
                return UNKNOWN
            rules.parse([])
        except (OSError, HTTPException):
            return UNKNOWN
        return rules

    def _is_as_read(self, source: Source) -> bool:
        """Say if the headers are enough: a page read by a person, or a file older than its reading."""
        try:
            with _ask(source.address, source.read_on, method="HEAD") as answer:
                modified = answer.headers.get("Last-Modified")
        except urllib.error.HTTPError as exc:
            if exc.code in NO_HEADERS_ALONE:
                return False
            raise
        if not source.sha256:
            return True
        try:
            return (
                bool(modified and source.read_on) and parsedate_to_datetime(modified).date() < source.read_on
            )
        except ValueError:  # not a date
            return False

    def _read(self, source: Source) -> str:
        """Return the SHA-256 of what is at an address, without keeping it."""
        digest, size = hashlib.sha256(), 0
        with _ask(source.address, source.read_on) as answer:
            while part := answer.read(1 << 20):
                digest.update(part)
                size += len(part)
            expected = answer.headers.get("Content-Length")
        if expected and size != int(expected):
            raise OSError(f"cut after {size} of {expected} bytes")
        return digest.hexdigest()


def _ask(address: str, since: date | None = None, method: str = "GET") -> Any:
    headers = {"User-Agent": READER}
    if since:  # a site that knows the date of its file then sends nothing
        headers["If-Modified-Since"] = format_datetime(
            datetime(since.year, since.month, since.day, tzinfo=UTC), usegmt=True
        )
    request = urllib.request.Request(address, headers=headers, method=method)
    return urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS)


def report(verdicts: list[tuple[Source, Verdict]]) -> Text:
    """Write what the control found, the worst first."""
    count = Counter("alarm" if one.alarm else "closed" if one.fix else "fine" for _, one in verdicts)
    english = [
        f"# Public sources: {count['alarm']} to look at, {count['closed']} not controlled, "
        f"{count['fine']} fine\n"
    ]
    french = [
        f"# Sources publiques : {count['alarm']} à regarder, {count['closed']} non contrôlées, "
        f"{count['fine']} en ordre\n"
    ]
    for source, verdict in sorted(verdicts, key=lambda one: (not one[1].alarm, not one[1].fix)):
        fix = verdict.fix or Text.same("")
        used = ", ".join(source.populations)
        where = Text(f"For {used}: {source.address}", f"Pour {used} : {source.address}")
        english.append(f"- **{source.title.en}**: {_sentences(verdict.says.en, fix.en, where.en)}")
        french.append(f"- **{source.title.fr}** : {_sentences(verdict.says.fr, fix.fr, where.fr)}")
    return Text("\n".join(english), "\n".join(french))


def _sentences(*parts: str) -> str:
    return ". ".join(part for part in parts if part)


def main(repository: Path) -> int:
    control = Control()
    verdicts = []
    for source in sources_of(repository):
        verdicts.append((source, control.verdict(source)))
        print(f"{verdicts[-1][1].says} | {source.address}", file=sys.stderr, flush=True)
    text = report(verdicts)
    print(f"{text.en}\n\n{text.fr}")
    return int(any(verdict.alarm for _, verdict in verdicts))


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]))
