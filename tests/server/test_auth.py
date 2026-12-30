# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The shared password: who gets in, for how long, and how many tries."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from reformlab.server import auth


@pytest.fixture(autouse=True)
def nobody_connected() -> Iterator[None]:
    auth._active_sessions.clear()
    auth._login_attempts.clear()
    yield
    auth._active_sessions.clear()
    auth._login_attempts.clear()


def _login(client: TestClient, password: str = "test-password-123") -> str:
    answer = client.post("/api/auth/login", json={"password": password})
    assert answer.status_code == 200
    return str(answer.json()["token"])


def _templates(client: TestClient, authorization: str) -> int:
    return client.get("/api/templates", headers={"Authorization": authorization}).status_code


def test_each_login_gives_its_own_token(client: TestClient) -> None:
    first, second = _login(client), _login(client)

    assert first != second and len(first) == 64
    assert _templates(client, f"Bearer {first}") == _templates(client, f"Bearer {second}") == 200


@pytest.mark.parametrize("authorization", ["", "Bearer ", "Bearer invalid", "invalid"])
def test_nothing_is_shown_without_a_valid_token(authorization: str, client: TestClient) -> None:
    assert _templates(client, authorization) == 401


def test_a_token_stops_working_after_logout(client: TestClient) -> None:
    header = {"Authorization": f"Bearer {_login(client)}"}
    client.post("/api/auth/logout", headers=header)

    assert client.get("/api/templates", headers=header).status_code == 401


def test_the_sixth_wrong_password_is_blocked(client: TestClient) -> None:
    tries = [client.post("/api/auth/login", json={"password": p}).status_code for p in ["", *"abcde"]]

    assert tries == [401] * 5 + [429]


def test_without_a_password_on_the_server_nobody_gets_in(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("REFORMLAB_PASSWORD")

    assert client.post("/api/auth/login", json={"password": ""}).status_code == 401


def test_old_sessions_and_tries_are_forgotten() -> None:
    now = 1_000_000.0
    auth._active_sessions.update({"old": now - auth.SESSION_TTL_SECONDS - 1, "new": now})
    auth._login_attempts.update({"old": [now - auth._RATE_LIMIT_WINDOW - 1], "new": [now]})

    auth._prune_expired_sessions(now)
    auth._prune_login_attempts(now)

    assert set(auth._active_sessions) == set(auth._login_attempts) == {"new"}
