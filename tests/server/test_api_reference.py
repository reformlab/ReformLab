# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The public API reference lists the routes of the server, all of them and no other."""

from __future__ import annotations

import re
from pathlib import Path

from reformlab.server.app import create_app

_PAGE = Path(__file__).resolve().parents[2] / "docs/src/content/docs/api-reference.mdx"


def test_every_route_is_documented_and_exists() -> None:
    page = _PAGE.read_text(encoding="utf-8")
    documented = set(re.findall(r"^\| `([A-Z]+ /api/[^`]+)`", page, re.MULTILINE))
    routes = {
        f"{method.upper()} {path}"
        for path, methods in create_app().openapi()["paths"].items()
        for method in methods
        if path.startswith("/api/")
    }
    assert documented == routes
