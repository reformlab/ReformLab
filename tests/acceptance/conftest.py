# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Shared client of the acceptance tests: a fresh server with its default adapter."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps

_REPO_ROOT = Path(__file__).resolve().parents[2]
_PASSWORD = "acceptance-test"
# Built by a script on some computers, never in the repository: no answer recorded here may hold them
_NOT_SHIPPED = {"fr-families-2019", "fr-households-2019"}


@pytest.fixture()
def api(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[TestClient]:
    """Authenticated client on a fresh server: its own engine, the shipped and the test populations."""
    from reformlab.server.app import create_app
    from reformlab.server.result_store import ResultStore

    monkeypatch.setenv("REFORMLAB_PASSWORD", _PASSWORD)
    shipped = tmp_path / "shipped" / "populations"
    shipped.mkdir(parents=True)
    for folder in (_REPO_ROOT / "data" / "populations").iterdir():
        if folder.name not in _NOT_SHIPPED:
            (shipped / folder.name).symlink_to(folder, target_is_directory=True)
    monkeypatch.setenv("REFORMLAB_DATA_DIR", str(shipped.parent))
    shutil.copytree(_REPO_ROOT / "tests/fixtures/populations", tmp_path / "uploaded")
    monkeypatch.setenv("REFORMLAB_UPLOADED_POPULATIONS_DIR", str(tmp_path / "uploaded"))
    monkeypatch.delenv("REFORMLAB_RUNTIME_MODE", raising=False)

    # Fresh singletons, so no adapter injected by another test can leak in here.
    monkeypatch.setattr(deps, "_adapter", None)
    monkeypatch.setattr(deps, "_result_store", ResultStore(base_dir=tmp_path / "results"))
    monkeypatch.setenv("REFORMLAB_REGISTRY_PATH", str(tmp_path / "registry"))

    client = TestClient(create_app(), raise_server_exceptions=False)
    login = client.post("/api/auth/login", json={"password": _PASSWORD})
    client.headers["Authorization"] = f"Bearer {login.json()['token']}"
    yield client
