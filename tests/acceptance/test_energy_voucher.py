# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The energy voucher on the real server: alone, with a carbon tax, compared with the law, and refused."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps

# Ten thousand households. Their vouchers, read by hand in the scale of 2025: 194, 176, 76 and 0 EUR
_TABLE = """\
household_id,household_weight,income,energy_transport_fuel,energy_transport_diesel,energy_natural_gas,tax_income,tax_units
1,4000,9000,0,0,0,5000,1
2,3000,20000,500,0,0,12000,1.8
3,2000,38000,0,800,900,22000,2.1
4,1000,80000,900,900,0,70000,1.5
"""
_FUELS = {"covered_categories": ["transport_fuel", "heating_fuel", "natural_gas"]}


def _voucher(times: float = 1, **scale: Any) -> dict[str, Any]:
    policy = {"name": "voucher", "policy_type": "energy_voucher", "rate_schedule": {"2026": times}}
    return {**policy, "extra_params": scale}


def _tax(rate: float) -> dict[str, Any]:
    return {"name": "tax", "policy_type": "carbon_tax", "rate_schedule": {"2026": rate}, **_FUELS}


@pytest.fixture()
def table(api: TestClient) -> str:
    answer = api.post("/api/populations/upload", files={"file": ("mine.csv", _TABLE.encode())})
    assert answer.status_code == 200, answer.text
    return str(answer.json()["id"])


def _ask(api: TestClient, population: str, *policies: dict[str, Any], **request: Any) -> Any:
    years = {"start_year": 2026, "end_year": 2026}
    body = {"policies": list(policies), "population_id": population, **years, **request}
    return api.post("/api/runs", json=body)


def _run(api: TestClient, population: str, *policies: dict[str, Any], **request: Any) -> str:
    answer = _ask(api, population, *policies, **request)
    assert answer.status_code == 200, answer.text
    return str(answer.json()["run_id"])


def _effects(api: TestClient, run_id: str) -> dict[str, Any]:
    answer = api.post("/api/indicators/effects", json={"run_id": run_id})
    assert answer.status_code == 200, answer.text
    return dict(answer.json())


def _changes(run_id: str) -> list[float]:
    """Return what the run changes for each household."""
    result = deps.get_result_cache().get(run_id)
    assert result is not None and result.panel_output is not None
    panel = result.panel_output.table
    law = "current_law_disposable_income"
    before = law if law in panel.column_names else "income"
    columns = (panel[name].to_pylist() for name in ("disposable_income", before))
    return [after - before for after, before in zip(*columns, strict=True)]


def test_doubling_every_voucher_costs_what_they_cost_today(api: TestClient, table: str) -> None:
    run_id = _run(api, table, _voucher(2))
    effects = _effects(api, run_id)

    today = 4000 * 194 + 3000 * 176 + 2000 * 76
    assert effects["data"]["spending"][0] == 2 * today
    assert effects["data"]["budget"][0] == -today  # compared with the voucher in force
    assert effects["data"]["entitled"][0] == 9000
    assert _changes(run_id) == [194, 176, 76, 0]
    assert effects["metadata"]["compared_with"] == "current_law"
    assert effects["metadata"]["current_law_rate"] is None  # no carbon tax in this run
    assert effects["metadata"]["energy_voucher"]["sent"]["vouchers"] == 4_200_000


def test_the_voucher_in_force_changes_nothing(api: TestClient, table: str) -> None:
    assert _changes(_run(api, table, _voucher())) == [0, 0, 0, 0]
    alone = _run(api, table, _voucher(), compare_with="no_carbon_tax")
    assert _changes(alone) == [194, 176, 76, 0]


def test_other_ceilings_help_other_households(api: TestClient, table: str) -> None:
    raised = _voucher(ceilings=[5700, 6800, 11000, 20000])
    # The third one goes from the last band to the one before: 126 EUR instead of 76
    assert _changes(_run(api, table, raised)) == [0, 0, 50, 0]


def test_a_tax_and_a_voucher_together_change_what_each_changes_alone(api: TestClient, table: str) -> None:
    tax, voucher = _tax(100), _voucher(2)
    for compare_with in ("current_law", "no_carbon_tax"):
        both, first, second = (
            _changes(_run(api, table, *policies, compare_with=compare_with))
            for policies in ((tax, voucher), (tax,), (voucher,))
        )
        assert both == pytest.approx([a + b for a, b in zip(first, second, strict=True)])
        assert min(both) < 0 < max(both)


def test_the_carbon_tax_does_not_change_when_a_voucher_is_added(api: TestClient, table: str) -> None:
    revenue = [_effects(api, _run(api, table, *policies))["data"]["revenue"][0] for policies in (
        (_tax(100),), (_tax(100), _voucher()), (_voucher(), _tax(100))
    )]  # fmt: skip
    assert revenue == pytest.approx([revenue[0]] * 3)
    assert revenue[0] > 0


def test_the_record_says_the_law_and_what_is_not_counted(api: TestClient, table: str) -> None:
    result = deps.get_result_cache().get(_run(api, table, _tax(100), _voucher(2)))
    assert result is not None
    recorded = {entry["key"]: entry for entry in result.manifest.assumptions}

    law = recorded["comparison_point"]
    assert law["value"]["rate_eur_per_tonne"] == 44.6
    assert law["value"]["energy_voucher"]["scale"]["ceilings"] == [5700, 6800, 7850, 11000]
    assert "service-public.gouv.fr/particuliers/vosdroits/F33667" in law["source"]["fr"]
    assert "Every household entitled" in str(recorded["energy_voucher.take_up"]["value"])


def test_a_population_that_does_not_say_who_is_entitled_is_refused(api: TestClient) -> None:
    answer = _ask(api, "fr-deciles-2017", _voucher())

    assert answer.status_code == 422, answer.text
    assert "tax_income" in answer.json()["why"]["en"] and "tax_income" in answer.json()["why"]["fr"]
    assert "fr-types-2019" in answer.json()["fix"]["fr"]


def test_an_income_tax_and_a_voucher_are_not_simulated_together(api: TestClient) -> None:
    cut = {"name": "cut", "policy_type": "tax_benefit", "extra_params": {"changes": {"first_rate": 0.11}}}
    answer = _ask(api, "fr-foyers-2019", cut, _voucher())

    assert answer.status_code == 422, answer.text
    assert "foyers fiscaux" in answer.json()["why"]["fr"]


def test_two_vouchers_are_not_simulated_together(api: TestClient, table: str) -> None:
    answer = _ask(api, table, _voucher(), _voucher(2))

    assert answer.status_code == 422, answer.text
    assert "one energy voucher" in answer.json()["what"]["en"]


def test_a_table_with_one_of_the_two_columns_is_refused(api: TestClient) -> None:
    rows = [line.rsplit(",", 1)[0] for line in _TABLE.splitlines()]
    answer = api.post("/api/populations/upload", files={"file": ("mine.csv", "\n".join(rows).encode())})

    assert answer.status_code == 422, answer.text
    assert answer.json()["fix"]["fr"] == "Ajoutez tax_units, ou retirez tax_income"


def test_on_french_households_it_gives_the_cost_its_range_and_its_known_errors(api: TestClient) -> None:
    run_id = _run(api, "fr-types-2019", _voucher(), compare_with="no_carbon_tax")
    effects = _effects(api, run_id)

    data, about = effects["data"], effects["metadata"]["energy_voucher"]
    entitled, spending = data["entitled"][0], data["spending"][0]
    assert entitled == pytest.approx(5.115e6, rel=1e-3)
    assert spending == pytest.approx(764.5e6, rel=1e-3)
    # The mean voucher is near the one of those sent in 2025, the number is not: some must ask for it
    assert spending / entitled == pytest.approx(151.43, rel=0.05)
    assert entitled > 1.2 * about["sent"]["vouchers"]
    assert [check["obtained"] for check in about["failed_checks"]] == [73.4, 6.8, 28.6]
    assert all({"en", "fr"} <= set(check["explanation"]) for check in about["failed_checks"])

    answer = api.post("/api/indicators/sensitivity", json={"run_id": run_id})
    assert answer.status_code == 200, answer.text
    ranges = answer.json()["data"]
    assert (
        min(ranges["entitled_households"]) / 1e6,
        max(ranges["entitled_households"]) / 1e6,
    ) == pytest.approx((4.30, 5.51), abs=0.01)
    assert (min(ranges["budget"]) / 1e6, max(ranges["budget"]) / 1e6) == pytest.approx((-816, -656), abs=1)
    assert len(ranges["variant"]) == 6  # those of the carbon tax change nothing here


def test_a_tax_at_100_euros_and_doubled_vouchers_on_french_households(api: TestClient) -> None:
    run_id = _run(api, "fr-types-2019", _tax(100), _voucher(2))
    data = _effects(api, run_id)["data"]

    everyone, first, second, *others = data["mean_effect"][:11]
    assert first > 0 > second and max(others) < 0
    # The tax comes back to the State, less what the vouchers cost more than today
    tax_alone = _effects(api, _run(api, "fr-types-2019", _tax(100)))["data"]["budget"][0]
    assert data["budget"][0] == pytest.approx(tax_alone - 764.5e6, rel=1e-3)
    assert data["losers"][1] / data["households"][1] == pytest.approx(0.286, abs=0.001)
