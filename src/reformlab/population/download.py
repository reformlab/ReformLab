# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Download a public file once, and say which file it is: its SHA-256 and its date."""

from __future__ import annotations

import http.client
import os
import shutil
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from reformlab.governance.hashing import hash_file

_TIMEOUT_SECONDS = 300

# Answers that trying again does not change: the address is no longer right.
_NO_LONGER_THERE = (400, 404, 410, 422)


@dataclass(frozen=True)
class DownloadedFile:
    """A file on disk, with what a recipe records about it."""

    path: Path
    sha256: str
    downloaded: str


class FileWithdrawnError(Exception):
    """The publisher no longer serves the file at its address."""


def download(url: str, path: Path) -> DownloadedFile:
    """Return the file of ``url``, from ``path`` if it is already there.

    Raises:
        FileWithdrawnError: If the publisher refuses the address.
        OSError: If the network or the server of the publisher fails, so trying later can work.
    """
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(path.name + ".part")
        try:
            with urllib.request.urlopen(url, timeout=_TIMEOUT_SECONDS) as answer, partial.open("wb") as file:
                shutil.copyfileobj(answer, file, length=1 << 20)
                expected = answer.headers.get("Content-Length")
            if expected and partial.stat().st_size != int(expected):
                raise OSError(f"{url} was cut after {partial.stat().st_size} of {expected} bytes")
        except urllib.error.HTTPError as exc:
            if exc.code in _NO_LONGER_THERE:
                raise FileWithdrawnError(
                    f"{url} is no longer served (HTTP {exc.code}). The publisher moved or replaced "
                    "the file. Look for its new address on the page of the source"
                ) from exc
            raise
        except http.client.HTTPException as exc:
            raise OSError(f"{url} was cut: {exc}") from exc
        os.replace(partial, path)
    # The date of the file on disk is that of the download, also when it is used again later.
    day = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC).date().isoformat()
    return DownloadedFile(path=path, sha256=hash_file(path), downloaded=day)
