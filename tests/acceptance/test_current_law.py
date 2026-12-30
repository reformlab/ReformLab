# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A reform is compared with the carbon tax in force, 44.6 EUR/tCO2, unless the user says otherwise."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps

_POPULATION = "fr-deciles-2017"
_HOUSEHOLDS = 29_478_400
_FLAT = "carbon-tax-flat-no-redistribution"
_DIVIDEND = "carbon-tax-flat-lump-sum-dividend"
_YEARS = (2026, 2027)


def _run(api: TestClient, rate: float, template: str = _FLAT, **request: Any) -> str:
    response = api.post(
        "/api/runs",
        json={
            "template_name": template,
            "policy": {"rate_schedule": {str(year): rate for year in _YEARS}},
            "start_year": _YEARS[0],
            "end_year": _YEARS[1],
            "population_id": _POPULATION,
            **request,
        },
    )
    assert response.status_code == 200, response.text
    return str(response.json()["run_id"])


def _indicator(api: TestClient, kind: str, run_id: str) -> dict[str, Any]:
    response = api.post(f"/api/indicators/{kind}", json={"run_id": run_id})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _effects(api: TestClient, run_id: str) -> dict[str, list[float]]:
    data: dict[str, list[float]] = _indicator(api, "effects", run_id)["data"]
    return data


def _stated(run_id: str) -> dict[str, Any]:
    result = deps.get_result_cache().get(run_id)
    assert result is not None
    entries = [entry for entry in result.manifest.assumptions if entry["key"] == "comparison_point"]
    assert len(entries) == 1
    return dict(entries[0])


def test_the_tax_in_force_changes_nothing(api: TestClient) -> None:
    run_id = _run(api, 44.6)
    effects = _effects(api, run_id)
    assert len(effects["mean_effect"]) == 2 * 11
    assert effects["mean_effect"] == pytest.approx([0.0] * 22, abs=1e-9)
    assert effects["budget"] == pytest.approx([0.0] * 22, abs=1.0)
    # The tax itself is still there: 5.51 billion euros, as against no carbon tax.
    assert effects["revenue"][0] == pytest.approx(5.51e9, rel=0.002)


def test_a_reform_has_the_effect_of_the_rate_it_adds(api: TestClient) -> None:
    """100 EUR/t compared with the law is 55.4 EUR/t compared with nothing, tenth by tenth."""
    reform = _effects(api, _run(api, 100.0))
    added = _effects(api, _run(api, 55.4, compare_with="no_carbon_tax"))
    assert reform["mean_effect"] == pytest.approx(added["mean_effect"])
    assert reform["mean_effect"][1] < -100
    assert reform["budget"] == pytest.approx(added["revenue"])


def test_paying_the_whole_tax_back_costs_the_state_the_tax_in_force(api: TestClient) -> None:
    """Households no longer bear 44.6 EUR/t, and the State loses what it brought in."""
    dividend = _effects(api, _run(api, 100.0, _DIVIDEND))
    in_force = _effects(api, _run(api, 44.6, compare_with="no_carbon_tax"))
    assert dividend["budget"][0] == pytest.approx(-in_force["revenue"][0])
    assert dividend["mean_effect"][0] == pytest.approx(in_force["revenue"][0] / _HOUSEHOLDS)


def test_the_answer_and_the_manifest_say_what_the_reform_is_compared_with(api: TestClient) -> None:
    by_default, chosen = _run(api, 100.0), _run(api, 100.0, compare_with="no_carbon_tax")

    law = _stated(by_default)
    assert law["is_default"] is True
    assert (law["value"]["point"], law["value"]["rate_eur_per_tonne"]) == ("current_law", 44.6)
    assert "Guide 2026" in law["source"]
    assert "heating gas" in law["value"]["assumption"]
    assert (_stated(chosen)["value"], _stated(chosen)["is_default"]) == ({"point": "no_carbon_tax"}, False)

    for run_id, point, rate in ((by_default, "current_law", 44.6), (chosen, "no_carbon_tax", None)):
        about = _indicator(api, "effects", run_id)["metadata"]
        assert (about["compared_with"], about["current_law_rate"]) == (point, rate)
        assert _indicator(api, "sensitivity", run_id)["metadata"]["compared_with"] == point


def test_the_range_surrounds_the_effect_against_the_law(api: TestClient) -> None:
    run_id = _run(api, 100.0)
    shown = _effects(api, run_id)["mean_effect"]
    data = _indicator(api, "sensitivity", run_id)["data"]
    rows = [i for i, year in enumerate(data["year"]) if year == _YEARS[0]]
    central = next(i for i in rows if data["variant"][i] == "central")
    for tenth in range(11):
        values = data[f"mean_effect_d{tenth}"]
        assert values[central] == pytest.approx(shown[tenth])
        assert min(values[i] for i in rows) < shown[tenth]

    unchanged = _indicator(api, "sensitivity", _run(api, 44.6))["data"]
    assert unchanged["mean_effect_d1"] == pytest.approx([0.0] * len(unchanged["year"]), abs=1e-9)


def test_a_policy_set_is_compared_with_the_law_too(api: TestClient) -> None:
    policies = [
        {
            "name": name,
            "policy_type": "carbon_tax",
            "rate_schedule": {str(year): rate for year in _YEARS},
            "covered_categories": covered,
            "exemptions": [],
            "thresholds": [],
            "extra_params": {},
        }
        for name, rate, covered in (
            ("cars", 44.6, ["transport_fuel"]),
            ("homes", 100.0, ["heating_fuel", "natural_gas"]),
        )
    ]
    body = {"name": "homes-at-100", "policies": policies, "resolution_strategy": "sum"}
    assert api.post("/api/portfolios", json=body).status_code == 201
    response = api.post(
        "/api/runs",
        json={
            "portfolio_name": "homes-at-100",
            "start_year": _YEARS[0],
            "end_year": _YEARS[1],
            "population_id": _POPULATION,
        },
    )
    assert response.status_code == 200, response.text
    effects = _effects(api, response.json()["run_id"])
    homes = {"rate_schedule": {str(year): 55.4 for year in _YEARS}}
    homes_only = {**homes, "covered_categories": ["heating_fuel", "natural_gas"]}
    added = _effects(api, _run(api, 55.4, policy=homes_only, compare_with="no_carbon_tax"))
    assert effects["mean_effect"] == pytest.approx(added["mean_effect"])
    assert effects["budget"] == pytest.approx(added["revenue"])
