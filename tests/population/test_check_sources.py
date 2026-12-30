# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The weekly control of the public sources, in front of a real server on this machine."""

from __future__ import annotations

import hashlib
import json
import runpy
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_CONTROL: dict[str, Any] = runpy.run_path(str(_ROOT / "examples" / "populations" / "check_sources.py"))
_FILE = b"region,households\nnorth,40\n"
_ANSWERS = {
    "/robots.txt": (200, b"User-agent: *\nDisallow: /closed/\nDisallow: *.zip\n"),  # as INSEE does
    "/same.csv": (200, _FILE),
    "/page.html": (200, b"<p>40 households</p>"),
    "/changed.csv": (200, b"region,households\nnorth,41\n"),
    "/closed/file.csv": (200, _FILE),
    "/refused.csv": (403, b""),
    "/broken.csv": (503, b""),
}


class _Site(BaseHTTPRequestHandler):
    asked: list[str]

    def do_GET(self) -> None:
        self.asked.append(self.path)
        code, body = _ANSWERS.get(self.path, (404, b""))
        if self.path == "/dated.csv":
            # A site that knows the date of its file: it sends nothing if it is older
            code, body = (304, b"") if self.headers["If-Modified-Since"] else (200, _FILE)
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: Any) -> None:
        pass


@pytest.fixture()
def site() -> Iterator[HTTPServer]:
    _Site.asked = []
    server = HTTPServer(("127.0.0.1", 0), _Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def _repository(folder: Path, site: str, files: dict[str, bool]) -> Path:
    """Write two populations made from the files. ``True``: the recipe holds the SHA-256 of the file used."""
    for population, names in (("one", list(files)), ("two", list(files)[:1])):
        sources = [
            {"title": {"en": f"Table {name}", "fr": f"Tableau {name}"}, "url": f"{site}/page.html"}
            | {"file": f"{site}/{name}", "downloaded": "2026-12-30"}
            | {"sha256": hashlib.sha256(_FILE).hexdigest() if files[name] else None}
            for name in names
        ]
        path = folder / "data" / "populations" / population / "recipe.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"id": population, "sources": sources}), encoding="utf-8")
    return folder


def _control(repository: Path) -> tuple[dict[str, Any], Any]:
    control = _CONTROL["Control"](pause_seconds=0)
    verdicts = [(source, control.verdict(source)) for source in _CONTROL["sources_of"](repository)]
    return {source.address.split("/", 3)[-1]: verdict for source, verdict in verdicts}, _CONTROL["report"](
        verdicts
    )


def test_each_source_is_said_unchanged_changed_gone_or_not_controlled(
    site: HTTPServer, tmp_path: Path
) -> None:
    address = f"http://127.0.0.1:{site.server_port}"
    files = {"changed.csv": True, "same.csv": True, "dated.csv": True, "page.html": False, "gone.csv": True}
    files |= {"broken.csv": True, "closed/file.csv": True, "refused.csv": True, "packed.zip": True}
    found, text = _control(_repository(tmp_path, address, files))

    names = ("CHANGED", "SAME", "SAME", "ANSWERS", "GONE", "SILENT", "CLOSED", "CLOSED", "CLOSED")
    assert found == {file: _CONTROL[name] for file, name in zip(files, names, strict=True)}
    assert {file for file, verdict in found.items() if verdict.alarm} == {
        "changed.csv",
        "gone.csv",
        "broken.csv",
    }

    # A file closed to automated readers is never asked for, and a refusal is not insisted on
    assert not {"/closed/file.csv", "/packed.zip"} & set(_Site.asked)
    assert _Site.asked.count("/refused.csv") == 1
    assert _Site.asked.count("/broken.csv") == 3
    assert _Site.asked.count("/robots.txt") == 1

    english, french = text.en.splitlines(), text.fr.splitlines()
    assert english[0] == "# Public sources: 3 to look at, 3 not controlled, 3 fine"
    assert french[0] == "# Sources publiques : 3 à regarder, 3 non contrôlées, 3 en ordre"
    assert english[2] == (
        "- **Table changed.csv**: the file changed. Compare it with the one used, then build the population "
        f"again: its figures may move. For one, two: {address}/changed.csv"
    )


def test_a_site_that_does_not_say_who_may_come_is_not_controlled(tmp_path: Path) -> None:
    server = HTTPServer(("127.0.0.1", 0), _Site)
    port = server.server_port
    server.server_close()  # nobody listens there any more
    found, _ = _control(_repository(tmp_path, f"http://127.0.0.1:{port}", {"same.csv": True}))
    assert found == {"same.csv": _CONTROL["UNKNOWN"]}


def test_every_population_of_the_repository_is_controlled() -> None:
    controlled = {name for source in _CONTROL["sources_of"](_ROOT) for name in source.populations}
    recipes = {path.parent.name for path in (_ROOT / "data" / "populations").glob("*/recipe.json")}
    assert recipes | {"es-tables-2019"} <= controlled
