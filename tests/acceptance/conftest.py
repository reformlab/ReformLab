# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Shared client of the acceptance tests: a fresh server with its default adapter."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps

_REPO_ROOT = Path(__file__).resolve().parents[2]
_PASSWORD = "acceptance-test"


@pytest.fixture()
def api(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[TestClient]:
    """Authenticated client on a fresh server that uses its default adapter."""
    from reformlab.server.app import create_app
    from reformlab.server.result_store import ResultStore
    from reformlab.templates.registry import ScenarioRegistry

    monkeypatch.setenv("REFORMLAB_PASSWORD", _PASSWORD)
    monkeypatch.setenv("REFORMLAB_DATA_DIR", str(_REPO_ROOT / "data"))
    monkeypatch.setenv("REFORMLAB_UPLOADED_POPULATIONS_DIR", str(tmp_path / "uploaded"))
    monkeypatch.delenv("REFORMLAB_RUNTIME_MODE", raising=False)

    # Fresh singletons, so no adapter injected by another test can leak in here.
    monkeypatch.setattr(deps, "_adapter", None)
    monkeypatch.setattr(deps, "_population_resolver", None)
    monkeypatch.setattr(deps, "_result_store", ResultStore(base_dir=tmp_path / "results"))
    monkeypatch.setattr(deps, "_registry", ScenarioRegistry(tmp_path / "registry"))

    client = TestClient(create_app(), raise_server_exceptions=False)
    login = client.post("/api/auth/login", json={"password": _PASSWORD})
    client.headers["Authorization"] = f"Bearer {login.json()['token']}"
    yield client
