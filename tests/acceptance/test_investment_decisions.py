# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Households buy cars and heating systems over the years, and a carbon tax changes what they buy."""

from __future__ import annotations

import json
import shutil
from io import BytesIO
from pathlib import Path
from typing import Any

import pyarrow.csv as pa_csv
import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps

_POPULATION = "fr-deciles-2017"
_FLAT = "carbon-tax-flat-no-redistribution"

# Electric cars among cars owned by households on 1 January, in %. SDES, cars on the road
# 2011-2026, private owners: https://www.statistiques.developpement-durable.gouv.fr/media/9530
_PUBLISHED_ELECTRIC_CARS = {2023: 1.200, 2024: 1.742, 2025: 2.271, 2026: 2.758}
# Main homes heated with gas, then with oil or bottled gas, in %. CEREN and SDES:
# https://www.statistiques.developpement-durable.gouv.fr/media/6410
_PUBLISHED_HOMES = {2023: (35.79, 8.76), 2024: (35.14, 7.94)}


def _request(rate: float, start: int, end: int, **more: Any) -> dict[str, Any]:
    return {
        "template_name": _FLAT,
        "policy": {"rate_schedule": {str(year): rate for year in range(start, end + 1)}},
        "start_year": start,
        "end_year": end,
        "population_id": _POPULATION,
        **more,
    }


def _run(api: TestClient, rate: float, start: int = 2026, end: int = 2035, **more: Any) -> str:
    response = api.post("/api/runs", json=_request(rate, start, end, **more))
    assert response.status_code == 200, response.text
    return str(response.json()["run_id"])


def _indicator(api: TestClient, kind: str, run_id: str) -> dict[str, Any]:
    response = api.post(f"/api/indicators/{kind}", json={"run_id": run_id})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _equipment(api: TestClient, run_id: str) -> dict[tuple[str, int], dict[str, Any]]:
    data = _indicator(api, "investment", run_id)["data"]
    rows = [dict(zip(data, values, strict=True)) for values in zip(*data.values(), strict=True)]
    return {(row["equipment"], row["year"]): row for row in rows}


def test_the_equipment_of_past_years_is_the_published_one(api: TestClient) -> None:
    """The tax in force since 2018, simulated from 2023: electric cars, homes on gas and on oil."""
    owned = _equipment(api, _run(api, 44.6, 2023, 2026, decisions=["car", "heating"]))

    for year, published in _PUBLISHED_ELECTRIC_CARS.items():
        # The tenths leave out owners whose standard of living is unknown: 1.25 % and not 1.20 in 2023
        assert owned["electric_cars", year]["policies"] == pytest.approx(published, abs=0.06), year
    for year, (gas, oil) in _PUBLISHED_HOMES.items():
        assert owned["gas_homes", year]["policies"] == pytest.approx(gas, abs=0.01)
        assert owned["oil_homes", year]["policies"] == pytest.approx(oil, abs=0.01)


def test_a_higher_tax_leads_to_more_electric_cars_and_fewer_homes_on_gas(api: TestClient) -> None:
    owned = _equipment(api, _run(api, 100.0, decisions=["car", "heating"]))

    first, last = owned["electric_cars", 2026], owned["electric_cars", 2035]
    assert first["policies"] == first["current_law"]  # bought in 2026, on the road in 2027
    assert last["current_law"] < last["policies"] < last["current_law"] + 0.5
    assert last["lowest"] < last["policies"] < last["highest"]
    assert last["policies_d10"] > 2 * last["policies_d1"]
    gas = owned["gas_homes", 2035]
    assert gas["current_law"] - 1 < gas["policies"] < gas["current_law"]
    assert gas["lowest"] < gas["policies"] < gas["highest"]
    # Oil boilers are barred: the tax has nothing left to change
    oil = owned["oil_homes", 2035]
    assert oil["policies"] == pytest.approx(oil["current_law"])


@pytest.mark.parametrize("keep", ["households", "groups"])
def test_what_each_household_owns_is_in_the_results(api: TestClient, keep: str) -> None:
    """In the file to download, an amount for each household and year. By group, the shares of the country."""
    run_id = _run(api, 100.0, 2026, 2028, decisions=["car", "heating"], keep=keep)
    shares = _equipment(api, run_id)

    def view(by: str) -> list[dict[str, Any]]:
        answer = api.post("/api/views", json={"run_id": run_id, "view": "owned", "by": [by], "year": 2028})
        assert answer.status_code == 200, answer.text
        assert answer.json()["metadata"]["things"]["gas_homes"]["fr"] == "Logements chauffés au gaz"
        data = answer.json()["data"]
        return [dict(zip(data, row, strict=True)) for row in zip(*data.values(), strict=True)]

    for by in ("year", "decile"):
        for row in view(by):
            year, tenth = (row[by], "") if by == "year" else (2028, f"_d{row[by]}")
            share = shares[row["thing"], year]
            assert row["share"] == pytest.approx(share[f"policies{tenth}"], rel=1e-9)
            assert row["share_by_law"] == pytest.approx(share[f"current_law{tenth}"], rel=1e-9)
            assert row["share"] == pytest.approx(100 * row["own"] / row["out_of"])

    file = api.get(f"/api/results/{run_id}/export/csv")
    if keep == "groups":
        assert file.status_code == 409
        return
    rows = pa_csv.read_csv(BytesIO(file.content))
    assert rows.num_rows == 30  # ten average households, over three years
    ends = ("", "_by_law", "_out_of")
    electric, by_law, cars = (rows[f"own_electric_cars{end}"].to_numpy() for end in ends)
    assert (electric[:10] == by_law[:10]).all() and (electric[10:] > by_law[10:]).all()
    assert (electric < cars).all() and 0.3 < cars.min() < cars.max() < 2
    assert "own_gas_homes" in rows.column_names and "own_gas_homes_out_of" not in rows.column_names


def test_the_results_can_keep_one_year_in_five(api: TestClient) -> None:
    """Households still choose every year: each figure of these years is that of the whole run."""
    every, some = (
        _run(api, 150.0, 2026, 2035, decisions=["car", "heating"], step_years=step) for step in (1, 5)
    )
    owned, theirs = _equipment(api, some), _equipment(api, every)
    assert {year for _, year in owned} == {2026, 2031, 2035}
    for thing, row in owned.items():
        assert row == pytest.approx(theirs[thing])
    for kind in ("effects", "sensitivity"):
        ours, all_years = (_indicator(api, kind, run_id)["data"] for run_id in (some, every))
        kept = [i for i, year in enumerate(all_years["year"]) if year in (2026, 2031, 2035)]
        assert len(ours["year"]) == len(kept) > 0
        for name, values in ours.items():
            assert values == [pytest.approx(all_years[name][i]) for i in kept], name

    # What the State received since the first year counts the years left out, once the run is saved too
    saved = [deps.get_result_store().load_from_disk(run_id) for run_id in (some, every)]
    budgets = [run.indicators("fiscal").table.to_pylist() for run in saved if run is not None]
    ours, theirs = (
        {row["metric"]: row["value"] for row in budget if row["year"] == 2035} for budget in budgets
    )
    assert ours == pytest.approx(theirs) and ours["cumulative_revenue"] > 9 * ours["revenue"] > 0

    detail = api.get(f"/api/results/{some}").json()
    assert (detail["start_year"], detail["end_year"], detail["step_years"]) == (2026, 2035, 5)
    assert detail["row_count"] == 30  # ten average households, over three years
    said = [run.manifest.warnings for run in saved if run is not None]
    assert ["kept every 5 years" in str(warnings) for warnings in said] == [True, False]

    response = api.post("/api/runs", json=_request(100.0, 2026, 2034, step_years=3))
    assert response.status_code == 422 and "Input should be 1, 2, 5 or 10" in response.text


def test_the_effect_has_its_own_range(api: TestClient) -> None:
    """How fast cars become electric is unknown, tax or no tax: the effect of the tax is better known."""
    owned = _equipment(api, _run(api, 150.0, 2026, 2036, decisions=["car", "heating"]))
    cars, gas, oil = (owned[name, 2036] for name in ("electric_cars", "gas_homes", "oil_homes"))
    assert (cars["lowest"], cars["highest"]) == pytest.approx((8.79, 18.86), abs=0.01)
    assert (cars["effect_lowest"], cars["effect_highest"]) == pytest.approx((0.13, 0.42), abs=0.01)
    assert cars["effect"] == pytest.approx(cars["policies"] - cars["current_law"])
    assert cars["effect"] == pytest.approx(0.32, abs=0.01)
    # When no gas system is replaced by another, whatever the tax, it changes nothing
    assert (gas["effect_lowest"], gas["effect_highest"]) == pytest.approx((-1.48, 0), abs=0.01)
    assert (oil["effect_lowest"], oil["effect_highest"]) == pytest.approx((0, 0))


def test_the_tax_in_force_changes_no_purchase_and_no_income(api: TestClient) -> None:
    run_id = _run(api, 44.6, decisions=["car", "heating"])
    for row in _equipment(api, run_id).values():
        assert row["policies"] == pytest.approx(row["current_law"])
    effects = _indicator(api, "effects", run_id)["data"]
    assert effects["mean_effect"] == pytest.approx([0.0] * len(effects["year"]), abs=1e-6)


def test_revenue_follows_what_still_burns_fuel(api: TestClient) -> None:
    """By hand for 2030: the energy of 2017, times the part of the equipment that still burns it."""
    without = _indicator(api, "effects", _run(api, 100.0))["data"]
    run_id = _run(api, 100.0, decisions=["car", "heating"])
    with_purchases = _indicator(api, "effects", run_id)["data"]
    owned = _equipment(api, run_id)

    households = 2_947_840
    litres_and_m3 = {  # first and last tenths: petrol, diesel, oil, gas
        1: (197.785, 410.779, 126.593, 271.453),
        10: (437.226, 908.073, 223.706, 723.65),
    }
    for tenth, (petrol, diesel, oil, gas) in litres_and_m3.items():
        column = f"policies_d{tenth}"
        cars = (100 - owned["electric_cars", 2030][column]) / (100 - 0.104)
        tonnes = (petrol * 2.32 + diesel * 2.62) / 1000 * cars
        tonnes += oil * 2.65 / 1000 * owned["oil_homes", 2030][column] / 12.37
        tonnes += gas * 2.086 / 1000 * owned["gas_homes", 2030][column] / 35.71
        paid = 100 * tonnes
        result = deps.get_result_cache().get(run_id)
        assert result is not None and result.panel_output is not None
        table = result.panel_output.table.to_pylist()
        row = next(r for r in table if r["year"] == 2030 and int(r["household_id"]) == tenth)
        assert row["carbon_tax"] == pytest.approx(paid, rel=1e-4)
        assert row["household_weight"] == households

    in_2030 = without["year"].index(2030)
    assert 0.8 < with_purchases["revenue"][in_2030] / without["revenue"][in_2030] < 0.9
    # The law in force is taxed on less energy too, so a reform weighs less on incomes
    assert without["mean_effect"][in_2030] < with_purchases["mean_effect"][in_2030] < 0


def test_the_range_covers_the_data_and_the_purchases(api: TestClient) -> None:
    run_id = _run(api, 100.0, decisions=["car", "heating"])
    data = _indicator(api, "sensitivity", run_id)["data"]
    rows = [i for i, year in enumerate(data["year"]) if year == 2035]
    names = [data["variant"][i] for i in rows]
    assert {"central", "survey_consumption", "electric_cars_fast", "gas_homes_fast"} <= {*names}
    assert len(names) == len(set(names))
    effects = _indicator(api, "effects", run_id)["data"]
    shown = effects["mean_effect"][effects["year"].index(2035)]
    assert data["mean_effect_d0"][rows[names.index("central")]] == pytest.approx(shown)
    fast = data["revenue"][rows[names.index("electric_cars_fast")]]
    assert fast < data["revenue"][rows[names.index("central")]]
    assert all(data["source"][i]["en"].strip() for i in rows)


def test_a_run_of_an_older_version_says_to_run_it_again(api: TestClient) -> None:
    run_id = _run(api, 100.0, end=2027, decisions=["car", "heating"])
    file = deps.get_result_store().folder / run_id / "metadata.json"
    saved = json.loads(file.read_text(encoding="utf-8"))
    del saved["version"]  # what a run of an older version does not have
    file.write_text(json.dumps(saved), encoding="utf-8")

    for kind in ("effects", "sensitivity", "investment", "choices", "fiscal"):
        answer = api.post(f"/api/indicators/{kind}", json={"run_id": run_id})
        assert answer.status_code == 409, answer.text
        assert "older version" in answer.json()["why"]["en"]
        assert answer.json()["fix"]["en"] == "Run the simulation again"
    assert [run["run_id"] for run in api.get("/api/results").json()] == [run_id]  # still in the list


def test_several_taxes_and_no_comparison_work_too(api: TestClient) -> None:
    """Two taxes of 50 EUR/t lead to the same purchases as one of 100."""
    years = {str(year): 50.0 for year in range(2026, 2031)}
    fuels = ["transport_fuel", "heating_fuel", "natural_gas"]
    tax = {"policy_type": "carbon_tax", "rate_schedule": years, "covered_categories": fuels}
    policies = [{"name": "one", **tax}, {"name": "two", **tax}]
    request = _request(100.0, 2026, 2030, decisions=["car", "heating"], compare_with="none")
    del request["template_name"], request["policy"]
    response = api.post("/api/runs", json={**request, "policies": policies})
    assert response.status_code == 200, response.text
    two = _equipment(api, response.json()["run_id"])
    one = _equipment(api, _run(api, 100.0, 2026, 2030, decisions=["car", "heating"]))
    assert two["electric_cars", 2030]["policies"] == pytest.approx(one["electric_cars", 2030]["policies"])


def test_the_manifest_holds_every_value_with_its_source(api: TestClient) -> None:
    run_id = _run(api, 100.0, decisions=["car", "heating"])
    result = deps.get_result_cache().get(run_id)
    assert result is not None
    (entry,) = [e for e in result.manifest.assumptions if e["key"] == "investment_decisions"]
    listed = api.get("/api/decisions").json()["decisions"]
    car, heating = [one for one in listed if one["population"] == _POPULATION]
    shown = [*car["parameters"], *heating["parameters"]]

    recorded = {value["name"]: value for d in entry["value"]["decisions"] for value in d["values"]}
    recorded["vat"] = entry["value"]["vat"]
    assert {parameter["name"] for parameter in shown} == set(recorded)
    for parameter in shown:
        assert parameter["source"]["en"].strip()
        assert recorded[parameter["name"]]["value"] == parameter["value"]
    assert set(entry["value"]["equipment"]) == {str(year) for year in range(2026, 2036)}
    left_out = [text["en"] for text in _indicator(api, "investment", run_id)["metadata"]["assumptions"]]
    said = {text["en"] for one in (car, heating) for text in one["assumptions"]}
    assert set(left_out) == said
    assert len(left_out) == 8 and "neither the price of what is chosen" in " ".join(left_out)

    without = deps.get_result_cache().get(_run(api, 100.0))
    assert without is not None
    assert "investment_decisions" not in [e["key"] for e in without.manifest.assumptions]


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"population_id": "made-up-100"}, "This population does not have it"),
        ({"population_id": None}, "No population was chosen"),
    ],
)
def test_what_cannot_be_simulated_is_refused_with_a_reason(
    api: TestClient, change: dict[str, Any], why: str
) -> None:
    request = _request(100.0, 2026, 2027, decisions=["car", "heating"])
    response = api.post("/api/runs", json={**request, **change})
    assert response.status_code == 422, response.text
    problem = response.json()
    assert why in problem["why"]["en"]
    assert problem["fix"]["en"]


@pytest.mark.parametrize("start", [2024, 2026])
def test_a_year_without_a_rate_is_refused_with_or_without_purchases(api: TestClient, start: int) -> None:
    """The templates have rates from 2026 to 2036 only: a longer run used to crash with purchases."""
    for purchases in (False, True):
        request = _request(100.0, 2026, 2036, decisions=["car", "heating"] if purchases else [])
        response = api.post("/api/runs", json={**request, "start_year": start, "end_year": 2040})
        assert response.status_code == 422, response.text
        problem = response.json()
        assert problem["what"]["en"] == "A policy cannot be computed"
        assert f"no rate for {2024 if start == 2024 else 2037}" in problem["why"]["en"]
        assert problem["fix"]["en"]


def test_a_run_without_decisions_has_no_equipment_to_show(api: TestClient) -> None:
    run_id = _run(api, 100.0, 2026, 2027)
    assert _indicator(api, "effects", run_id)["metadata"]["investment_decisions"] is False
    response = api.post("/api/indicators/investment", json={"run_id": run_id})
    assert response.status_code == 422


def test_houses_on_gas_choose_between_four_heating_systems(api: TestClient, tmp_path: Path) -> None:
    """On invented homes: 15 houses on gas out of 30 homes, 4.07 % of them a year."""
    _give_heating_decision(tmp_path / "uploaded" / "made-up-homes")
    listed = api.get("/api/decisions").json()["decisions"]
    (shown,) = [one for one in listed if one["population"] == "made-up-homes"]
    assert shown["first_year"] == 2023
    # The reader sees words for each group, and for the column that makes the groups: those of the decision,
    # or those of the population when the column is one of its own
    grouped = [p for p in shown["parameters"] if isinstance(p["value"], dict)]
    groups = {word for p in grouped for word in p["value"] if not word.isdigit()}
    by = {p["by"] for p in grouped if p["by"]}
    asked = api.get("/api/runs/group-columns", params={"population_id": "made-up-homes"}).json()["columns"]
    named = {column["name"] for column in asked if column["meaning"]}
    assert groups | (by - named) == set(shown["words"])
    run_id = _run(api, 100.0, population_id="made-up-homes", decisions=["heating"])

    # The result says beside its figures what has no source, and what must not be read in them
    about = _indicator(api, "investment", run_id)["metadata"]
    assert about["names"]["heat_pumps_from_gas"]["fr"] == "Logements passés du gaz à une pompe à chaleur"
    landlords = about["barriers"][0]
    assert (landlords["name"], landlords["value"], landlords["tested_range"]) == ("landlords", 100, [0, 100])
    assert landlords["source"]["en"].startswith("No source found")
    assert ["Do not compare groups" in text["en"] for text in about["by_group"]] == [True]

    # Each year 4.07 % of the houses still on gas replace their boiler: 18.68 % of them by a heat pump, and
    # 8.18 % by something else that is not gas
    owned = _equipment(api, run_id)
    first, second = (owned["heat_pumps_from_gas", year]["current_law"] for year in (2026, 2027))
    on_gas_in_2026 = 50 * (1 - 0.0407 * 0.2686) ** 3
    assert second - first == pytest.approx(0.0407 * 0.1868 * on_gas_in_2026, rel=0.005)
    pumps, gas = owned["heat_pumps_from_gas", 2035], owned["gas_homes", 2035]
    assert pumps["policies"] > pumps["current_law"] and gas["policies"] < gas["current_law"]
    assert gas["lowest"] < gas["policies"] < gas["highest"]


def test_the_tax_moves_real_homes_as_the_study_says(api: TestClient, tmp_path: Path) -> None:
    """The homes of the old ``fr-households-2019``, by type. They are not in the repository.

    Types made from the new table give other figures: ``validation/README.md`` says which table was used.
    """
    homes = Path.home() / ".reformlab" / "validation" / "heating-france-homes"
    if not homes.exists():
        pytest.skip("fr-households-2019 is not in the repository: see validation/heating_france/homes.py")
    shutil.copytree(homes, tmp_path / "uploaded" / homes.name)
    _give_heating_decision(tmp_path / "uploaded" / homes.name)
    owned = _equipment(api, _run(api, 100.0, population_id=homes.name, decisions=["heating"]))
    for name, change in {"heat_pumps_from_gas": 0.113, "gas_homes": -0.150}.items():
        last = owned[name, 2035]
        assert last["policies"] - last["current_law"] == pytest.approx(change, abs=0.002)


def _give_heating_decision(population: Path) -> None:
    decisions = Path(__file__).resolve().parents[2] / "examples/populations/fr-households-2019/decisions"
    shutil.copytree(decisions, population / "decisions")


def test_the_budget_of_the_state_leaves_out_what_energy_suppliers_pay_for_a_car(api: TestClient) -> None:
    """3,000 EUR of the State for an electric car under 16,880 EUR by tax part, on top of the aid of today."""
    aid = {"state_aid": {"under_ceiling": 3000, "above_ceiling": 0}}
    policy = {
        "name": "Aid for an electric car",
        "policy_type": "purchase_aid",
        "extra_params": {"decision": "car", "changes": aid},
    }
    request = {
        "population_id": "fr-types-2019",
        "start_year": 2026,
        "end_year": 2027,
        "policies": [policy],
    }
    run = api.post("/api/runs", json=request)
    assert run.status_code == 200, run.text
    run_id = run.json()["run_id"]

    paid = {
        (row["year"], row["paid_by"]): row
        for row in _indicator(api, "choices", run_id)["metadata"]["aid"]
        if row["decision"] == "car"
    }
    state, suppliers = paid[2026, "state"], paid[2026, "energy_suppliers"]
    assert 100e6 < state["cost"][0] < 150e6
    assert state["cost"][1] < state["cost"][0] < state["cost"][2]
    # Most of it goes to those who would buy an electric car anyway: IPP finds 81 % for the bonus of 2022
    assert 0.8 < state["windfall"][0] / state["cost"][0] < 0.95
    # Suppliers pay the aid of today for the cars that the State adds, and nothing more for the others
    assert 0 < suppliers["cost"][0] < state["more"][0] * 5745
    assert suppliers["windfall"][0] == 0

    effects = _indicator(api, "effects", run_id)["data"]
    assert effects["aid_cost"][0] == pytest.approx(state["cost"][0])
    assert effects["budget"][0] == pytest.approx(-state["cost"][0], rel=0.01)
