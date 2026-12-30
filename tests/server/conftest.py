# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Test fixtures for server API tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from reformlab.server.result_store import ResultStore


@pytest.fixture(autouse=True, scope="session")
def _isolated_home(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Keep the policy sets, results and uploads of the tests out of the user's home."""
    import reformlab.server.dependencies as deps

    home = tmp_path_factory.mktemp("reformlab-home")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("REFORMLAB_REGISTRY_PATH", str(home / "registry"))
        patch.setenv("REFORMLAB_UPLOADED_POPULATIONS_DIR", str(home / "uploaded-populations"))
        patch.setattr(deps, "_result_store", ResultStore(base_dir=home / "results"))
        patch.setattr(deps, "_population_resolver", None)
        yield


@pytest.fixture(autouse=True)
def _set_test_password(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the shared password env var for all server tests."""
    monkeypatch.setenv("REFORMLAB_PASSWORD", "test-password-123")


@pytest.fixture()
def client() -> TestClient:
    """Create a FastAPI test client."""
    from reformlab.server.app import create_app

    app = create_app()
    return TestClient(app)


@pytest.fixture()
def client_with_dirs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> TestClient:
    """Create a FastAPI test client with custom data directories."""
    from reformlab.server.app import create_app

    monkeypatch.setenv("REFORMLAB_DATA_DIR", str(tmp_path / "data"))
    uploaded_dir = str(tmp_path / ".reformlab" / "uploaded-populations")
    monkeypatch.setenv("REFORMLAB_UPLOADED_POPULATIONS_DIR", uploaded_dir)

    app = create_app()
    return TestClient(app)


@pytest.fixture()
def auth_token(client: TestClient) -> str:
    """Authenticate and return a valid session token."""
    response = client.post(
        "/api/auth/login",
        json={"password": "test-password-123"},
    )
    assert response.status_code == 200
    return response.json()["token"]


@pytest.fixture()
def auth_headers(auth_token: str) -> dict[str, str]:
    """Return headers with a valid auth token."""
    return {"Authorization": f"Bearer {auth_token}"}


@pytest.fixture()
def store(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ResultStore:
    """An empty folder of runs, that the server uses with an empty memory."""
    import reformlab.server.dependencies as deps

    store = ResultStore(tmp_path / "results")
    monkeypatch.setattr(deps, "_result_store", store)
    monkeypatch.setattr(deps, "_result_cache", deps.ResultCache())
    return store


@pytest.fixture()
def runs_api(store: ResultStore, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """A client already logged in, on a server that computes with a mock and saves in ``store``."""
    import reformlab.server.dependencies as deps
    from reformlab.computation.mock_adapter import MockAdapter

    monkeypatch.setattr(deps, "_adapter", MockAdapter())
    token = client.post("/api/auth/login", json={"password": "test-password-123"}).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client
