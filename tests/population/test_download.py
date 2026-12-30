# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Downloads from a small server on this machine: what is recorded, and what each failure says."""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from reformlab.population.download import FileWithdrawnError, download

CONTENT = b"a public table"


class _Publisher(BaseHTTPRequestHandler):
    requests: list[str] = []

    def do_GET(self) -> None:
        self.requests.append(self.path)
        self.send_response({"/moved": 404, "/busy": 503}.get(self.path, 200))
        self.send_header("Content-Length", str(len(CONTENT) + (10 if self.path == "/cut" else 0)))
        self.end_headers()
        self.wfile.write(CONTENT)

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture()
def publisher(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    _Publisher.requests.clear()
    server = HTTPServer(("127.0.0.1", 0), _Publisher)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    thread.join()
    server.server_close()


def test_a_file_is_downloaded_once_and_recognised(publisher: str, tmp_path: Path) -> None:
    path = tmp_path / "new folder" / "table.csv"
    first = download(f"{publisher}/table", path)
    assert path.read_bytes() == CONTENT
    assert first.sha256 == hashlib.sha256(CONTENT).hexdigest()
    assert first.downloaded == datetime.now(tz=UTC).date().isoformat()
    assert download(f"{publisher}/table", path) == first
    assert _Publisher.requests == ["/table"]


@pytest.mark.parametrize(
    ("address", "error"), [("moved", FileWithdrawnError), ("busy", OSError), ("cut", OSError)]
)
def test_a_failure_says_whether_trying_later_can_work(
    publisher: str, tmp_path: Path, address: str, error: type[Exception]
) -> None:
    with pytest.raises(error):
        download(f"{publisher}/{address}", tmp_path / "table.csv")
    assert not (tmp_path / "table.csv").exists()
