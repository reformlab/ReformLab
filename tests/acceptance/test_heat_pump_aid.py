# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What if the State paid for heat pumps again? The two examples of the list of policies, on the real server."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

_TYPES = "fr-types-2019"
_KEPT, _FORMER = "aid-heat-pumps", "aid-heat-pumps-former-certificates"


def _run(api: TestClient, template: str, population: str = _TYPES, **more: Any) -> str:
    policy = api.get(f"/api/templates/{template}").json()
    changes = policy["default_policy"]["changes"]
    aid = {
        "name": policy["name"],
        "policy_type": "purchase_aid",
        "extra_params": {"decision": "heating", "changes": changes},
    }
    years = {"start_year": 2027, "end_year": 2027}
    run = api.post("/api/runs", json={"population_id": population, **years, "policies": [aid], **more})
    assert run.status_code == 200, run.text
    return str(run.json()["run_id"])


def _choices(api: TestClient, run_id: str) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """The figures of the aid by payer, and all that is said beside them."""
    about = api.post("/api/indicators/choices", json={"run_id": run_id}).json()["metadata"]
    return {row["paid_by"]: row for row in about["aid"] if row["decision"] == "heating"}, about


def test_the_state_that_pays_again_costs_more_or_less_with_what_suppliers_do(api: TestClient) -> None:
    kept, about = _choices(api, _run(api, _KEPT))
    # Suppliers already pay almost all that both can: little is left for the State, and for the choices
    assert 5e6 < kept["state"]["cost"][0] < 20e6
    assert 0 < kept["state"]["more"][0] < 1_000
    assert kept["energy_suppliers"]["cost"][0] < 10e6

    run_id = _run(api, _FORMER)
    former, _ = _choices(api, run_id)
    state, suppliers = former["state"], former["energy_suppliers"]
    # Middle incomes get less than today: fewer heat pumps, at both ends of the range, and suppliers save more
    assert 120e6 < state["cost"][0] < 200e6 and -suppliers["cost"][0] > 1.5 * state["cost"][0]
    assert state["more"][1] < state["more"][0] < state["more"][2] < 0
    assert 0.95 < state["windfall"][0] / state["cost"][0] <= 1
    # Only what the State pays is public money
    effects = api.post("/api/indicators/effects", json={"run_id": run_id}).json()["data"]
    assert effects["aid_cost"][0] == pytest.approx(state["cost"][0])
    assert effects["budget"][0] == pytest.approx(-state["cost"][0], rel=0.05)

    # What is wrong is said beside the result, and the date of the rules with it
    said = about["decisions"]["heating"]
    assert "58,400" in said["check"]["en"] and "137 100 publiées par le SDES" in said["check"]["fr"]
    assert said["by_group"]["fr"].startswith("Ne comparez pas les dixièmes.")
    assert "Règles en vigueur le 11 décembre 2026" in str(about["assumptions"])


def test_what_the_state_pays_for_one_kind_of_home_is_the_one_computed_by_hand(api: TestClient) -> None:
    """A million owners of a large house on gas, one person with 10,000 EUR of tax income: very modest."""
    head = "household_id,household_weight,income,tax_income_of_home,persons,tenure,dwelling"
    more = "heating,surface_band,energy_natural_gas,energy_heating_fuel,energy_electricity,energy_wood"
    home = "10000,1,owner,house,gas,120 m2 or more,1500,0,3,0"
    table = "\n".join([f"{head},{more}", *(f"{i},100000,{12_000 + i},{home}" for i in range(10))])
    sent = api.post("/api/populations/upload", files={"file": ("one-home.csv", table.encode())})
    assert sent.status_code == 200, sent.text
    listed = api.get("/api/decisions").json()["decisions"]
    written = next(d["written"] for d in listed if d["id"] == "heating" and d["population"] == _TYPES)

    aid, _ = _choices(api, _run(api, _FORMER, sent.json()["id"], decisions=[written]))

    # 90 % of 12,000 EUR, less the certificates: 100 MWh cumac x 1.11 for the climate x 5, at 13 EUR
    by_home = 0.90 * 12_000 - 100 * 1.11 * 5 * 13
    assert by_home == pytest.approx(3_585)
    # From 2023, 4.07 % of the old boilers are replaced every year, 18.68 % of them by a heat pump
    pumps = 1e6 * (1 - 0.0407) ** 4 * 0.0407 * 0.1868
    assert aid["state"]["windfall"][0] == pytest.approx(by_home * pumps, rel=1e-3)
    cost, added = aid["state"]["cost"][0], aid["state"]["more"][0]
    assert cost == pytest.approx(by_home * (pumps + added), rel=1e-3) and added > 0
