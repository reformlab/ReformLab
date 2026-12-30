# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The addresses of the policy sets saved by the user, under /api/portfolios."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

_TAX = {
    "name": "Carbon Tax",
    "policy_type": "carbon_tax",
    "rate_schedule": {"2025": 50, "2026": 60.5},
    "covered_categories": ["transport_fuel"],
    "extra_params": {"redistribution_type": "lump_sum"},
}
_SUBSIDY = {"name": "Subsidy", "policy_type": "subsidy", "rate_schedule": {"2025": 5000.0}}
_BODY = {"name": "my-set", "description": "Two policies", "policies": [_TAX, _SUBSIDY]}


@pytest.fixture()
def api(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> TestClient:
    """A logged-in client, on an empty store."""
    monkeypatch.setenv("REFORMLAB_REGISTRY_PATH", str(tmp_path))
    client.headers.update(auth_headers)
    return client


def test_a_login_is_needed(client: TestClient) -> None:
    assert client.get("/api/portfolios").status_code == 401


def test_a_saved_set_comes_back_as_the_screen_sent_it(api: TestClient) -> None:
    created = api.post("/api/portfolios", json=_BODY)
    assert created.status_code == 201

    detail = api.get("/api/portfolios/my-set").json()
    tax, subsidy = detail.pop("policies")
    assert detail == {
        "name": "my-set",
        "description": "Two policies",
        "version_id": created.json()["version_id"],
        "policy_count": 2,
    }
    assert tax == {
        "name": "Carbon Tax",
        "policy_type": "carbon_tax",
        "rate_schedule": {"2025": 50.0, "2026": 60.5},
        "parameters": {"covered_categories": ["transport_fuel"], "redistribution_type": "lump_sum"},
    }
    assert (subsidy["policy_type"], subsidy["parameters"]) == ("subsidy", {})
    assert api.get("/api/portfolios").json() == [detail]


def test_the_policies_of_a_set_are_replaced(api: TestClient) -> None:
    first = api.post("/api/portfolios", json=_BODY).json()["version_id"]

    updated = api.put("/api/portfolios/my-set", json={"policies": [_TAX]})

    assert updated.status_code == 200
    assert updated.json() == api.get("/api/portfolios/my-set").json()
    assert (updated.json()["description"], updated.json()["policy_count"]) == ("Two policies", 1)
    assert updated.json()["version_id"] != first
    renamed = api.put("/api/portfolios/my-set", json={"description": "One policy", "policies": [_TAX]})
    assert renamed.json()["description"] == "One policy"


def test_a_deleted_set_is_gone(api: TestClient) -> None:
    api.post("/api/portfolios", json=_BODY)

    assert api.delete("/api/portfolios/my-set").status_code == 204
    assert api.get("/api/portfolios").json() == []


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/absent", None),
        ("PUT", "/absent", {"policies": [_TAX]}),
        ("DELETE", "/absent", None),
    ],
)
def test_a_set_that_does_not_exist(
    api: TestClient, method: str, path: str, body: dict[str, Any] | None
) -> None:
    response = api.request(method, f"/api/portfolios{path}", json=body)

    assert response.status_code == 404
    assert response.json()["what"]["en"] == "Policy set 'absent' not found"


def test_a_name_already_taken(api: TestClient) -> None:
    api.post("/api/portfolios", json=_BODY)

    response = api.post("/api/portfolios", json=_BODY)

    assert response.status_code == 409
    assert "'my-set 2'" in response.json()["fix"]["en"]


@pytest.mark.parametrize("name", ["a", "validate", "Taxe à 100 €/t, 2030?", "a" * 60])
def test_a_name_is_what_the_user_writes(api: TestClient, name: str) -> None:
    assert api.post("/api/portfolios", json={**_BODY, "name": name}).status_code == 201
    assert api.get(f"/api/portfolios/{quote(name, safe='')}").json()["name"] == name


@pytest.mark.parametrize("name", ["", " space first", "..", "a" * 61])
def test_an_invalid_name(api: TestClient, name: str) -> None:
    response = api.post("/api/portfolios", json={**_BODY, "name": name})

    assert response.status_code == 422
    assert "60 characters at most" in response.json()["fix"]["en"]


@pytest.mark.parametrize(
    ("policies", "why"),
    [
        ([], "nothing to simulate"),
        ([_SUBSIDY, {**_TAX, "policy_type": "window_tax"}], "window_tax"),
        ([{**_TAX, "rate_schedule": {"next year": 50}}], "'next year' is not a whole number"),
        ([{**_TAX, "extra_params": {"income_weights": "equal"}}], "'equal'"),
    ],
)
def test_policies_that_cannot_be_read(api: TestClient, policies: list[dict[str, Any]], why: str) -> None:
    api.post("/api/portfolios", json=_BODY)

    for response in (
        api.post("/api/portfolios", json={**_BODY, "name": "other", "policies": policies}),
        api.put("/api/portfolios/my-set", json={"policies": policies}),
        api.post("/api/portfolios/validate", json={"policies": policies}),
    ):
        assert response.status_code == 422
        assert why in response.json()["why"]["en"]
        assert response.json()["what"]["en"] and response.json()["fix"]["en"]


@pytest.mark.parametrize(
    ("policy_type", "parameters"),
    [
        ("vehicle_malus", {"emission_threshold": 100.0, "threshold_schedule": {"2026": 90.0}}),
        ("energy_poverty_aid", {"income_ceiling": 12000.0, "base_aid_amount": 200.0}),
    ],
)
def test_a_policy_that_is_not_simulated_can_be_saved(
    api: TestClient, policy_type: str, parameters: dict[str, Any]
) -> None:
    policy = {
        "name": "Other",
        "policy_type": policy_type,
        "rate_schedule": {"2025": 1},
        "extra_params": parameters,
    }
    assert api.post("/api/portfolios", json={**_BODY, "policies": [policy]}).status_code == 201

    saved = api.get("/api/portfolios/my-set").json()["policies"][0]["parameters"]
    assert parameters.items() <= saved.items()


def test_two_taxes_on_the_same_thing_are_pointed_out(api: TestClient) -> None:
    answer = api.post("/api/portfolios/validate", json={"policies": [_TAX, _SUBSIDY]})
    assert answer.json() == {"overlaps": []}

    (overlap,) = api.post("/api/portfolios/validate", json={"policies": [_TAX, _TAX]}).json()["overlaps"]

    assert (overlap["policy_indices"], overlap["categories"]) == ([0, 1], ["transport_fuel"])
    assert "their amounts add up" in overlap["description"]["en"]


def test_a_damaged_set_does_not_hide_the_others(api: TestClient, tmp_path: Path) -> None:
    api.post("/api/portfolios", json=_BODY)
    version = api.post("/api/portfolios", json={**_BODY, "name": "damaged"}).json()["version_id"]
    (tmp_path / "damaged" / "versions" / f"{version}.yaml").write_text("name: other")

    assert [item["name"] for item in api.get("/api/portfolios").json()] == ["my-set"]
    assert api.get("/api/portfolios/damaged").status_code == 422
    assert api.delete("/api/portfolios/damaged").status_code == 204
