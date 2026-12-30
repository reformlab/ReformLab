# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""ReformLab against published results on the French carbon component at 44.6 EUR/tCO2.

The gaps below are the ones written and discussed in
``data/populations/fr-deciles-2017/_sources.md``. If one of them moves, the test fails:
the page must then be corrected, not the number alone.
"""

from __future__ import annotations

import csv
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps

_POPULATION = "fr-deciles-2017"
_FOLDER = Path(__file__).resolve().parents[2] / "data" / "populations" / _POPULATION
_HOUSEHOLDS = 29_478_400
_YEAR = 2018
_RATE = 44.6
_FUELS = ["transport_fuel"]
_HOMES = ["heating_fuel", "natural_gas"]


def _run(
    api: TestClient,
    template: str = "carbon-tax-flat-no-redistribution",
    covered: list[str] = [*_FUELS, *_HOMES],
    rates: dict[int, float] = {_YEAR: _RATE},
    population: str = _POPULATION,
) -> str:
    response = api.post(
        "/api/runs",
        json={
            "template_name": template,
            "policy": {
                "rate_schedule": {str(year): rate for year, rate in rates.items()},
                "covered_categories": covered,
            },
            "start_year": min(rates),
            "end_year": max(rates),
            "population_id": population,
            "compare_with": "no_carbon_tax",
        },
    )
    assert response.status_code == 200, response.text
    return str(response.json()["run_id"])


def _indicator(api: TestClient, kind: str, run_id: str) -> dict[str, list[Any]]:
    response = api.post(f"/api/indicators/{kind}", json={"run_id": run_id})
    assert response.status_code == 200, response.text
    data: dict[str, list[Any]] = response.json()["data"]
    return data


def _fiscal(api: TestClient, run_id: str) -> dict[str, float]:
    data = _indicator(api, "fiscal", run_id)
    return dict(zip(data["metric"], data["value"], strict=True))


def _by_decile(api: TestClient, run_id: str) -> dict[tuple[str, int, str], float]:
    data = _indicator(api, "distributional", run_id)
    keys = zip(data["field_name"], data["decile"], data["metric"], strict=True)
    return dict(zip(keys, data["value"], strict=True))


def _variants(api: TestClient, run_id: str, column: str) -> dict[tuple[int, str], float]:
    data = _indicator(api, "sensitivity", run_id)
    return dict(zip(zip(data["year"], data["variant"], strict=True), data[column], strict=True))


@pytest.mark.parametrize(
    ("covered", "published", "gap", "gap_without_biofuels"),
    [
        # Callonnec et al., March 2019, part 2 and table 3: paid by households in 2019.
        pytest.param(_FUELS, 3.1313e9, 0.148, 0.042, id="motor fuels"),
        pytest.param(_HOMES, 2.1e9, -0.088, -0.088, id="homes"),
        pytest.param([*_FUELS, *_HOMES], 5.2e9, 0.060, -0.004, id="total"),
        # Malliet, OFCE policy brief 62, January 2020: 176 EUR per household.
        pytest.param([*_FUELS, *_HOMES], 176.0 * _HOUSEHOLDS, 0.062, -0.002, id="mean"),
    ],
)
def test_gaps_with_the_published_amounts_are_the_documented_ones(
    api: TestClient, covered: list[str], published: float, gap: float, gap_without_biofuels: float
) -> None:
    run_id = _run(api, covered=covered)
    revenue = _fiscal(api, run_id)["revenue"]
    assert revenue / published - 1 == pytest.approx(gap, abs=0.002)
    fossil = _variants(api, run_id, "revenue")[_YEAR, "fossil_carbon_only"]
    assert fossil / published - 1 == pytest.approx(gap_without_biofuels, abs=0.002)


@pytest.mark.parametrize(
    ("covered", "published", "gap", "lowest", "highest"),
    [
        # The same publications. The range goes up to the official total, by construction. The other
        # split between tenths keeps the total of all fuels, not the one of homes alone.
        pytest.param(_FUELS, 3.1313e9, -0.073, -0.103, 0.0, id="motor fuels"),
        pytest.param(_HOMES, 2.1e9, -0.102, -0.111, 0.0, id="homes"),
        pytest.param([*_FUELS, *_HOMES], 176.0 * 29_253_125, -0.070, -0.089, 0.017, id="mean"),
    ],
)
def test_types_of_households_give_the_documented_gaps_and_range(
    api: TestClient, covered: list[str], published: float, gap: float, lowest: float, highest: float
) -> None:
    run_id = _run(api, covered=covered, rates={2019: _RATE}, population="fr-types-2019")
    assert _fiscal(api, run_id)["revenue"] / published - 1 == pytest.approx(gap, abs=0.001)
    gaps = [revenue / published - 1 for revenue in _variants(api, run_id, "revenue").values()]
    assert [min(gaps), max(gaps)] == pytest.approx([lowest, highest], abs=0.001)


def test_the_two_causes_of_the_motor_fuel_gap_add_up_to_the_published_amount(
    api: TestClient,
) -> None:
    revenue = _variants(api, _run(api, covered=_FUELS), "revenue")
    central, litres, fossil = (
        revenue[_YEAR, name] for name in ("central", "traffic_statistics", "fossil_carbon_only")
    )
    assert central - litres == pytest.approx(0.20e9, abs=0.005e9)
    assert litres * fossil / central == pytest.approx(3.08e9, abs=0.005e9)


def test_tax_per_litre_is_the_one_of_the_french_tariffs() -> None:
    """11.8 cents per litre of diesel and 10.2 of petrol in 2018: Ecalle, FIPECO, 2021."""
    from reformlab.data.emission_factors import HOUSEHOLD_FUEL_FACTORS

    cents = {name: kg / 1000 * _RATE * 100 for name, kg, _, _ in HOUSEHOLD_FUEL_FACTORS}
    assert cents["transport_diesel"] == pytest.approx(11.8, rel=0.015)
    assert cents["transport_fuel"] == pytest.approx(10.2, rel=0.015)


def test_gaps_by_tenth_are_the_documented_ones(api: TestClient) -> None:
    computed = _by_decile(api, _run(api))
    with (_FOLDER / "published_results.csv").open(encoding="utf-8") as file:
        published = [float(row["carbon_component_eur"]) for row in csv.DictReader(file)]
    gaps = [
        computed["carbon_tax", decile, "mean"] / amount - 1
        for decile, amount in enumerate(published, start=1)
    ]
    assert gaps == pytest.approx(
        [0.13, 0.12, 0.12, 0.18, 0.15, 0.03, 0.11, 0.02, -0.05, -0.02], abs=0.0051
    )
    counts = {computed["carbon_tax", decile, "count"] for decile in range(1, 11)}
    assert counts == {_HOUSEHOLDS / 10}


def test_range_starts_from_the_stored_run_and_follows_each_year(api: TestClient) -> None:
    run_id = _run(api, rates={2017: 30.5, 2018: 44.6})
    data = _indicator(api, "sensitivity", run_id)
    assert data["variant"][0] == "central"
    assert all(data["source"])

    revenue = _variants(api, run_id, "revenue")
    fiscal = _indicator(api, "fiscal", run_id)
    stored = {
        year: value
        for year, metric, value in zip(fiscal["year"], fiscal["metric"], fiscal["value"], strict=True)
        if metric == "revenue"
    }
    assert stored == pytest.approx({year: revenue[year, "central"] for year in (2017, 2018)})
    assert revenue[2018, "central"] / revenue[2017, "central"] == pytest.approx(44.6 / 30.5)
    # 30.5 EUR/t is already in the 2017 consumption, so households react only in 2018.
    assert revenue[2017, "behavioural_response"] == pytest.approx(revenue[2017, "central"])
    assert revenue[2018, "behavioural_response"] < revenue[2018, "central"]


def test_another_distribution_keeps_the_total(api: TestClient) -> None:
    run_id = _run(api)
    revenue = _variants(api, run_id, "revenue")
    poorest = _variants(api, run_id, "mean_tax_d1")
    central, other = (_YEAR, "central"), (_YEAR, "other_distribution")
    assert revenue[other] == pytest.approx(revenue[central], rel=1e-3)
    assert poorest[other] < 0.9 * poorest[central]


def test_dividend_is_shared_between_all_households(api: TestClient) -> None:
    """The weighted budget balances, and the poorest tenth gains on average."""
    run_id = _run(api, template="carbon-tax-flat-lump-sum-dividend")
    fiscal = _fiscal(api, run_id)
    assert fiscal["balance"] == pytest.approx(0.0, abs=1.0)

    computed = _by_decile(api, run_id)
    dividend = computed["redistribution", 1, "mean"]
    assert dividend == pytest.approx(fiscal["revenue"] / _HOUSEHOLDS)
    assert dividend > computed["carbon_tax", 1, "mean"]
    assert dividend < computed["carbon_tax", 10, "mean"]


def test_a_reform_is_read_against_a_run_at_the_rate_in_force(api: TestClient) -> None:
    """What the screen advises. A rate halved for the poorest is a gain for them, not a loss."""
    effects = {}
    for template in ("carbon-tax-flat-no-redistribution", "carbon-tax-progressive-no-redistribution"):
        body = {"template_name": template, "population_id": _POPULATION, "start_year": 2026, "end_year": 2026}
        body["compare_with"] = "no_carbon_tax"
        run_id = api.post("/api/runs", json=body).json()["run_id"]
        effects[template] = _indicator(api, "effects", run_id)["mean_effect"]
    in_force, reform = effects.values()
    assert (in_force[1], in_force[10]) == pytest.approx((-109, -245), abs=0.5)  # _sources.md
    # The rate is multiplied by 0.5 in the lowest tenth and by 1.5 in the highest.
    assert reform[1] - in_force[1] == pytest.approx(-in_force[1] / 2)
    assert reform[10] - in_force[10] == pytest.approx(in_force[10] / 2)


@pytest.fixture()
def editable_population(api: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A copy of the population that a test may damage."""
    folder = tmp_path / "data" / "populations" / _POPULATION
    shutil.copytree(_FOLDER, folder)
    monkeypatch.setenv("REFORMLAB_DATA_DIR", str(tmp_path / "data"))
    return folder


@pytest.mark.parametrize(
    ("file", "old", "new", "reason"),
    [
        # Same carbon and same revenue, but no longer the households of the run.
        ("data.csv", "14762.28", "14762.29", "not the one this run used"),
        ("sensitivity.json", '"energy_natural_gas"', '"energy_coal"', "unknown column"),
        ("sensitivity.json", "[", "{", "not a list of variants"),
    ],
)
def test_range_is_refused_when_a_file_no_longer_fits(
    api: TestClient, editable_population: Path, file: str, old: str, new: str, reason: str
) -> None:
    run_id = _run(api)
    path = editable_population / file
    path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    answer = api.post("/api/indicators/sensitivity", json={"run_id": run_id})
    assert answer.status_code == 422
    assert reason in answer.json()["detail"]["why"]


def test_effect_on_income_is_the_dividend_minus_the_tax(api: TestClient) -> None:
    template = "carbon-tax-flat-lump-sum-dividend"
    body = {"population_id": _POPULATION, "start_year": 2026, "end_year": 2027}
    body["compare_with"] = "no_carbon_tax"
    run_id = api.post("/api/runs", json={**body, "template_name": template}).json()["run_id"]
    effects = _indicator(api, "effects", run_id)
    shown = {
        (year, decile): value
        for year, decile, value in zip(
            effects["year"], effects["decile"], effects["mean_effect"], strict=True
        )
    }
    assert sorted(shown) == [(year, decile) for year in (2026, 2027) for decile in range(11)]
    assert set(effects["households"]) == {_HOUSEHOLDS, _HOUSEHOLDS / 10}
    about = api.post("/api/indicators/effects", json={"run_id": run_id}).json()["metadata"]
    assert (about["population_years"], about["weighted"]) == ([2017], True)
    # Everything collected is paid back, so what the poorest tenth gains others lose.
    assert shown[2026, 0] == pytest.approx(0, abs=1e-6)
    assert shown[2026, 1] > 0 > shown[2026, 10]

    central = {d: _variants(api, run_id, f"mean_effect_d{d}")[2026, "central"] for d in range(1, 11)}
    taxes = {d: _variants(api, run_id, f"mean_tax_d{d}")[2026, "central"] for d in range(1, 11)}
    assert central == pytest.approx({d: shown[2026, d] for d in range(1, 11)})
    assert _variants(api, run_id, "mean_effect_d0")[2026, "central"] == pytest.approx(0, abs=1e-6)
    dividend = sum(taxes.values()) / 10
    assert central == pytest.approx({d: dividend - tax for d, tax in taxes.items()})
    revenue = dict(zip(effects["year"], effects["revenue"], strict=True))
    assert revenue[2026] == pytest.approx(dividend * _HOUSEHOLDS)


def test_range_is_refused_for_a_run_that_did_not_record_its_population(api: TestClient) -> None:
    run_id = _run(api)
    result = deps.get_result_cache().get(run_id)
    assert result is not None
    assert result.manifest.data_hashes.pop("population")
    answer = api.post("/api/indicators/sensitivity", json={"run_id": run_id})
    assert answer.status_code == 422
    assert "did not record" in answer.json()["detail"]["why"]


def test_range_is_refused_without_documented_alternatives(api: TestClient) -> None:
    response = api.post(
        "/api/runs",
        json={
            "template_name": "carbon-tax-flat-no-redistribution",
            "start_year": 2026,
            "end_year": 2026,
            "population_id": "made-up-100",
        },
    )
    answer = api.post("/api/indicators/sensitivity", json={"run_id": response.json()["run_id"]})
    assert answer.status_code == 422
    assert "no alternative inputs" in answer.json()["detail"]["why"]
