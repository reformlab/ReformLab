# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""An assistant tries policies through the MCP server: a real client, the real server, no mock."""

from __future__ import annotations

import copy
import csv
import json
import sys
from pathlib import Path
from typing import Any

import anyio
import pytest
from fastapi.testclient import TestClient
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

import reformlab.server.mcp as server
from reformlab.server import reading
from reformlab.server.mcp import MAX_COMBINATIONS, mcp
from tests.assistant import ask

pytestmark = pytest.mark.usefixtures("api")

_FUELS = ["transport_fuel", "heating_fuel", "natural_gas"]
_PARAMETERS = {"covered_categories": _FUELS, "rate_schedule": 100}
_TAX = {"policy": "carbon_tax", "name": "tax", "parameters": _PARAMETERS}
_STUDY = {"population": "fr-types-2019", "policies": [_TAX], "start_year": 2026}


def test_the_figures_are_those_of_the_screen_and_both_see_the_same_runs(api: TestClient) -> None:
    row = ask("simulate", **_STUDY)["runs"][0]
    ours = ask("read_run", run_id=row["run_id"], group_by="heating")

    policy = {"name": "tax", "policy_type": "carbon_tax"} | _PARAMETERS | {"rate_schedule": {"2026": 100}}
    request = {"portfolio_name": "On screen", "policies": [policy], "population_id": "fr-types-2019"}
    run = api.post("/api/runs", json=request | {"start_year": 2026, "end_year": 2026}).json()["run_id"]
    effects = api.post("/api/indicators/effects", json={"run_id": run}).json()["data"]
    heating = api.post("/api/indicators/effects", json={"run_id": run, "group_by": "heating"}).json()["data"]
    variants = api.post("/api/indicators/sensitivity", json={"run_id": run}).json()["data"]

    budgets = [effects["budget"][0], min(variants["budget"]), max(variants["budget"])]
    poorest = [effects["mean_effect"][1], min(variants["mean_effect_d1"]), max(variants["mean_effect_d1"])]
    assert row["budget"] == [round(value / 1e6) for value in budgets]
    assert row["effects"]["1"] == [float(f"{value:.3g}") for value in poorest]
    means = zip(heating["heating"], heating["mean_effect"], strict=True)
    assert {name: group["mean_effect"] for name, group in ours["groups"]["results"].items()} == {
        name: float(f"{value:.3g}") for name, value in means
    }

    assert {run, row["run_id"]} == {one["run_id"] for one in ask("list_runs")["runs"]}
    assert {run, row["run_id"]} == {one["run_id"] for one in api.get("/api/results").json()}


def test_one_call_tries_every_combination_and_reports_what_is_done() -> None:
    done = []

    async def sweep() -> Any:
        async def progress(number: float, total: float | None, message: str | None) -> None:
            done.append((number, total))

        async with Client(mcp) as client:
            vary = {"tax.rate_schedule": [60, 100], "tax.redistribution_type": ["", "lump_sum"]}
            arguments = _STUDY | {"vary": vary, "tenths": [1]}
            return await client.call_tool("simulate", arguments, progress_callback=progress)

    answer = anyio.run(sweep).structured_content
    runs = {(run["tax.rate_schedule"], run["tax.redistribution_type"]): run for run in answer["runs"]}

    assert done == [(1, 4), (2, 4), (3, 4), (4, 4)]
    # What the State keeps goes with the rise above 44.6 EUR. Paid back, it keeps nothing at any rate.
    assert runs[100, ""]["budget"][0] / runs[60, ""]["budget"][0] == pytest.approx(55.4 / 15.4, rel=0.01)
    assert runs[100, "lump_sum"]["budget"] == runs[60, "lump_sum"]["budget"]
    assert runs[100, "lump_sum"]["effects"]["1"][0] > 0 > runs[100, ""]["effects"]["1"][0]
    assert sum("not a confidence interval" in limit for limit in answer["limits"]) == 1


def test_a_policy_can_be_left_out_of_some_combinations() -> None:
    law = _TAX | {"name": "law", "parameters": _PARAMETERS | {"rate_schedule": 44.6}}
    vary = {"tax": [True, False], "tax.rate_schedule": [10, 20]}
    runs = ask("simulate", **_STUDY | {"policies": [law, _TAX], "vary": vary})["runs"]
    tried = [(run["tax"], run.get("tax.rate_schedule")) for run in runs]
    assert tried == [(True, 10), (True, 20), (False, None)]  # without the tax, its rate changes nothing
    assert runs[2]["budget"] == [0, 0, 0]


def test_every_way_to_pay_a_rise_back_is_tried_from_one_example() -> None:
    """The weights of the example go with its own way: the two others do not need to give them up."""
    law = _TAX | {"name": "law", "parameters": _PARAMETERS | {"rate_schedule": 44.6}}
    rise = {"policy": "carbon-tax-flat-progressive-dividend", "name": "rise"}
    rise |= {"parameters": {"rate_schedule": 35.4}}
    ways = {"rise.redistribution_type": ["", "lump_sum", "progressive_dividend"]}
    study = _STUDY | {"policies": [law, rise], "vary": ways}
    kept, equal, by_tenth = ask("simulate", **study)["runs"]

    assert kept["budget"][0] > 0 > kept["effects"]["1"][0]
    assert by_tenth["effects"]["1"][0] > equal["effects"]["1"][0] > 0
    # All is paid back: the State gains nothing, and the rounding of the computer is not shown
    assert equal["budget"][0] == by_tenth["budget"][0] == 0


def test_the_effect_on_what_households_own_has_its_own_range() -> None:
    study = _STUDY | {"population": "fr-deciles-2017", "end_year": 2036, "decisions": ["car", "heating"]}
    answer = ask("simulate", **study, vary={"tax.rate_schedule": [44.6, 150]})
    law, high = (run["equipment"]["electric_cars"] for run in answer["runs"])
    assert law["effect"] == [0, 0, 0]
    assert high["with_policies"] == [9.11, 8.79, 18.9] and high["with_current_law"] == 8.79
    assert high["effect"] == [0.322, 0.131, 0.415]
    assert sum("20.8% of electric cars" in limit for limit in answer["limits"]) == 1
    read = ask("read_run", run_id=answer["runs"][1]["run_id"])["equipment_by_group"]["electric_cars"]
    assert [*read] == [str(tenth) for tenth in range(1, 11)]
    assert read["10"]["with_policies"] > 2 * read["1"]["with_policies"] and read["1"]["effect"] > 0
    # One year in five gives the same figures: households have chosen every year
    (lighter,) = ask("simulate", **study, step_years=5, vary={"tax.rate_schedule": [150]})["runs"]
    assert {**lighter, "run_id": ""} == {**answer["runs"][1], "run_id": ""}
    read = ask("read_run", run_id=lighter["run_id"])
    assert read["years"] == [2026, 2031, 2036] and [*read["all_households"]] == ["2026", "2031", "2036"]
    assert "This run has no year 2030" in ask("read_run", run_id=lighter["run_id"], year=2030)


def test_an_aid_for_solar_panels_is_costed_and_tried_at_several_levels() -> None:
    """What does an aid of 1,000 euros for solar panels cost, and how many more are installed?"""
    listed = ask("list_policies_and_populations")["decision_examples"]["solar_panels"]
    assert listed["can_change"]["small_aid"]["value"] == 0

    aid = {"policy": "aid-solar-panels", "name": "aid"}
    study = {"population": "fr-types-2019", "start_year": 2026, "policies": [aid], "group_by": ["dwelling"]}
    aids = {f"aid.changes.{size}_aid": [0, 1000] for size in ("small", "large")}
    nothing, _, _, both = ask("simulate", **study, vary=aids)["runs"]
    assert nothing["aid_cost"] == [0, 0, 0] == nothing["budget"]

    # 0.192 % and 0.433 % of 16.5 million houses take one each year without the aid. All of them receive it
    houses, options = both["choices"]["solar_panels"]["choosing"], both["choices"]["solar_panels"]["options"]
    assert houses == pytest.approx(16.54e6, rel=0.001)
    assert (options["small"]["before"], options["large"]["before"]) == (0.192, 0.433)
    assert both["aid_windfall"] == [round(houses * 0.00625 * 1000 / 1e6)] * 3
    more, *ends = (sum(options[size]["more"][i] for size in ("small", "large")) for i in range(3))
    assert more == pytest.approx(houses * 0.00625 * 0.046, rel=0.02)  # 4.6 % more, for 7.2 % of the price
    assert both["aid_cost"] == [round(houses * 0.00625 / 1e3 + n / 1e3) for n in (more, *ends)]
    assert both["budget"] == [-both["aid_cost"][i] for i in (0, 2, 1)]
    # What one more costs the State: 108 M EUR for 4,793 installations
    aid = both["aid"]["solar_panels"]
    assert aid["more"] == aid["more_so_far"] == pytest.approx([more, *ends], abs=2)
    assert aid["state"]["cost"] == both["aid_cost"] == [108, 106, 113]
    assert aid["state"]["cost_per_more"] == [22566, 11878, 43939]
    assert sum(both["aid_share_by_tenth"]["state"]) == pytest.approx(100, abs=0.1)

    read = ask("read_run", run_id=both["run_id"], group_by=["dwelling"])
    # Only those who live in a house can install some, and they pay much more than the aid: no gain of income
    received = read["aid_received"]["state"]
    assert received["house"]["share_pct"] == 100 and received["flat"]["households"] == 0
    assert received["house"]["million_eur"] == received["house"]["change_million_eur"] == 108
    assert received["house"]["households"] == pytest.approx(108_158, abs=50)
    assert read["groups"]["results"]["house"]["winners_pct"] == 0
    (policy,) = read["policies"]
    assert policy["parameters"]["changes"] == {"small_aid": 1000, "large_aid": 1000}
    # What gives each end of the range of the installations, not only of the budget
    causes = ask("explain_run", run_id=both["run_id"])["range"]["more"]["solar_panels"]
    half, twice = (f"Buyers of solar panels react {how} as much" for how in ("half", "twice"))
    assert causes["small"] == causes["large"] == {"lowest_with": half, "highest_with": twice}
    assert causes["nothing"] == {"lowest_with": twice, "highest_with": half}


def test_an_assistant_writes_another_decision_from_the_example() -> None:
    given = ask("describe_decision", decision="solar_panels")
    assert "sales_if_10_percent_cheaper" in given["format"]
    mine = given["decision"] | {"id": "mine", "who": {"dwelling": ["flat"], "panels": ["none"]}}
    study = {"population": "fr-types-2019", "start_year": 2026, "decisions": [mine]}

    def aid(amount: float) -> dict[str, Any]:
        parameters = {"decision": "mine", "changes": {"small_aid": amount}}
        return {"policies": [{"policy": "purchase_aid", "parameters": parameters}]}

    run = ask("simulate", **study, **aid(1000))["runs"][0]
    assert run["choices"]["mine"]["options"]["small"]["more"][0] > 0
    by_size = ask("read_run", run_id=run["run_id"], group_by="surface_band")["choices"]
    assert "large" in by_size["120 m2 or more"]["mine"]["options"]
    assert by_size["30 to 39 m2"]["mine"]["options"]["large"]["after"] == 0

    refused = ask("simulate", **study, **aid(20_000))
    assert "more than its price, 9,000 EUR" in refused
    assert "There is no example with this name" in ask("describe_decision", decision="boat")


def test_an_assistant_makes_a_population_from_tables_and_simulates_on_it(api: TestClient) -> None:
    given = ask("describe_population")
    assert {"start", "add", "link", "check"} <= given["words"].keys() and "tables" in given["words"]["add"]
    inputs = {name: given[name] for name in ("description", "tables")}

    tried = ask("make_population", **inputs)
    assert tried["id"] is None and (tried["rows"], tried["households"]) == (10_000, 1_800_000)
    assert [(one["used"], one["compared"]) for one in tried["closeness"]] == [(True, 38), (False, 9)]
    lines = {name: table["lines"] for name, table in tried["tables"].items()}
    assert lines["gas.csv"]["Persons in the home: 1"] == {"published": 900, "obtained": 900}
    assert lines["persons.csv"]["Persons in the home: 1"] == {
        "published": 620,
        "in_percent": 34.44,
        "obtained": 34.45,
    }
    assert "persons and income" in tried["pairs"]["apart"]

    wrong = inputs["tables"] | {
        "heating.csv": inputs["tables"]["heating.csv"].replace("owner,gas,45", "owner,gas,40")
    }
    assert "heating.csv" in ask("make_population", **inputs | {"tables": wrong})
    kept = ask("make_population", **inputs, keep=True)["id"]
    listed = {one["id"]: one for one in ask("list_policies_and_populations")["populations"]}
    assert listed[kept]["has_range"] and listed[kept]["group_by"]["heating"]["about"] == "Heating"
    assert {name: ask("describe_population", population=kept)[name] for name in inputs} == inputs
    # 700 litres for each of the cars, from 600 to 800
    study = {"population": kept, "start_year": 2024, "compare_with": "none"}
    tax = _TAX | {"parameters": {"covered_categories": ["transport_fuel"], "rate_schedule": 100}}
    budget, low, high = ask("simulate", **study, policies=[tax])["runs"][0]["budget"]
    assert (low / budget, high / budget) == pytest.approx((6 / 7, 8 / 7), rel=0.01)


def test_an_energy_voucher_is_tried_with_a_tax_and_says_who_is_entitled() -> None:
    law = ask("list_policies_and_populations")["law_in_force"]
    assert [*law["carbon_tax"]["policy"]["rate_schedule"].values()] == [44.6]
    assert law["energy_voucher"]["policy"]["changes"]["ceiling_4"] == 11000

    double = {"policy": "energy_voucher", "name": "voucher", "parameters": {"rate_schedule": 2}}
    vary = {"tax": [True, False], "voucher.changes.ceiling_4": [11000, 11100]}
    study = _STUDY | {"policies": [_TAX, double], "vary": vary, "group_by": ["decile", "heating"]}
    both, _, alone, higher = ask("simulate", **study)["runs"]
    assert both["entitled"] == alone["entitled"] == [5_107_156, 4_277_537, 5_518_894]
    assert higher["entitled"][0] - alone["entitled"][0] == pytest.approx(55_500, rel=0.01)
    assert (both["budget"][0], alone["budget"][0]) == (5202, -755)

    read = ask("read_run", run_id=alone["run_id"], group_by=["decile", "heating"])
    everyone = read["all_households"]["2026"]
    spending, lowest, highest = everyone["spending"]
    assert spending == 2 * 755  # every voucher, and not only what the policy adds
    assert lowest == pytest.approx(2 * 644, abs=2) and highest == pytest.approx(2 * 809, abs=2)
    assert everyone["revenue"] is None  # no policy of the run is a tax
    entitled = [group["entitled"] for group in read["groups"]["results"].values()]
    assert sum(entitled) == pytest.approx(5_107_156, abs=30)
    limits = " ".join(read["limits"])
    assert "The State sent 4.2 million vouchers in 2025" in limits
    assert "do not conclude on who is entitled to it in these groups" in limits
    assert "74.5 here, 59.9 published" in limits
    for check in ask("explain_run", run_id=alone["run_id"])["checks"]:
        ours = "our calculation" in check["source"]
        assert ("our_other_calculation" in check, "published" in check) == (ours, not ours)

    assert everyone["spending_by_policy"] == {"Cost of the vouchers": everyone["spending"]}
    given_back = _TAX | {"parameters": _TAX["parameters"] | {"redistribution_type": "lump_sum"}}
    run = ask("simulate", **_STUDY | {"policies": [given_back, double]})["runs"][0]["run_id"]
    everyone = ask("read_run", run_id=run)["all_households"]["2026"]
    assert everyone["spending_by_policy"]["Cost of the vouchers"] == [spending, lowest, highest]
    back = everyone["spending_by_policy"]["Carbon tax given back to households"]
    assert back == everyone["revenue"]
    assert everyone["spending"][0] == pytest.approx(back[0] + spending, abs=1)

    tax = ask("simulate", **_STUDY)
    assert "entitled" not in tax["runs"][0]
    assert not any("entitled to the energy voucher in 2021" in limit for limit in tax["limits"])


def test_a_gap_with_another_calculation_of_ours_is_not_called_published(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recipe = copy.deepcopy(reading.recipe_of("fr-types-2019"))
    for check in recipe["checks"]:
        check["passed"] = False
    monkeypatch.setattr(reading, "recipe_of", lambda _: recipe)
    double = {"policy": "energy_voucher", "parameters": {"rate_schedule": 2}}
    limits = " ".join(ask("simulate", **_STUDY | {"policies": [double]})["limits"])
    assert "5,107 here, 5,228 in another calculation of ours" in limits
    assert "74.5 here, 59.9 published" in limits


def test_two_columns_are_crossed_and_each_says_the_same_as_alone() -> None:
    run = ask("simulate", **_STUDY)["runs"][0]["run_id"]
    crossed = ask("read_run", run_id=run, group_by=["decile", "heating"])["groups"]["results"]
    alone = ask("read_run", run_id=run, group_by="heating")["groups"]["results"]
    assert len(crossed) == 50
    for heating, group in alone.items():
        parts = [part for name, part in crossed.items() if name.endswith(f", {heating}")]
        households = sum(part["households"] for part in parts)
        assert households == pytest.approx(group["households"], abs=10)
        mean = sum(part["mean_effect"] * part["households"] for part in parts) / households
        assert mean == pytest.approx(group["mean_effect"], abs=1)


def test_a_run_says_which_columns_can_group_it() -> None:
    run = ask("simulate", **_STUDY)["runs"][0]["run_id"]
    answer = ask("read_run", run_id=run, group_by="region")
    assert "cannot be grouped by region, only by decile, " in answer and "heating" in answer


def test_the_range_is_computed_once(monkeypatch: pytest.MonkeyPatch) -> None:
    run = ask("simulate", **_STUDY)["runs"][0]
    monkeypatch.setattr("reformlab.templates.sensitivity.household_sensitivity", None)
    assert ask("read_run", run_id=run["run_id"])["all_households"]["2026"]["budget"] == run["budget"]


def test_a_sweep_that_lasts_too_long_says_what_it_did_not_try(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "MAX_SECONDS", 0)
    answer = ask("simulate", **_STUDY, vary={"tax.rate_schedule": [60, 80, 100]})
    assert [run["tax.rate_schedule"] for run in answer["runs"]] == [60]
    assert answer["not_tried"] == [{"tax.rate_schedule": 80}, {"tax.rate_schedule": 100}]


def test_a_sweep_can_be_stopped_and_keeps_what_is_done() -> None:
    async def stop_after_the_first() -> None:
        async with Client(mcp) as client:
            with anyio.CancelScope() as scope:

                async def progress(number: float, total: float | None, message: str | None) -> None:
                    scope.cancel()

                arguments = _STUDY | {"vary": {"tax.rate_schedule": list(range(40, 90))}}
                await client.call_tool("simulate", arguments, progress_callback=progress)
            await anyio.sleep(0.5)

    anyio.run(stop_after_the_first)
    assert 1 <= len(ask("list_runs", limit=100)["runs"]) < 10


def test_one_value_inside_others_can_be_tried_and_the_others_stay() -> None:
    by_tenth = {"policy": "carbon-tax-flat-progressive-dividend", "name": "tax"}
    study = _STUDY | {"policies": [by_tenth], "vary": {"tax.income_weights.decile_10": [0, 3]}}
    nothing, much = ask("simulate", **study)["runs"]

    assert nothing["effects"]["1"][0] > much["effects"]["1"][0] > 0
    assert nothing["effects"]["10"][0] < much["effects"]["10"][0]
    weights = ask("read_run", run_id=much["run_id"])["policies"][0]["parameters"]["income_weights"]
    assert (weights["decile_1"], weights["decile_10"]) == (1.5, 3)  # the one of the example, and the new one


def test_a_reform_of_the_income_tax_is_listed_as_the_screen_shows_it(api: TestClient) -> None:
    """The server says what each type of policy is: nothing here is written for one of them."""
    shipped = api.get("/api/templates").json()["templates"]
    answer = ask("list_policies_and_populations")
    assert set(answer["policies"]) == {one["type"] for one in shipped}

    cut = next(one for one in shipped if one["id"] == "income-tax-cut-2020")
    listed = {one["name"]: one for one in answer["policies"]["tax_benefit"]["changes"]}
    assert listed["first_rate"] == {
        "name": "first_rate",
        "label": cut["parameters"][1]["label"]["en"],
        "unit": cut["parameters"][1]["unit"]["en"],
        "in_force": 0.14,
        "lowest": 0,
        "highest": 1,
    }
    assert list(listed) == [one["name"] for one in cut["parameters"]]
    assert "tax_households" in next(one for one in answer["populations"] if one["id"] == "fr-foyers-2019")


def test_a_mistake_is_refused_with_its_reason_before_anything_runs() -> None:
    too_many = {"tax.rate_schedule": list(range(MAX_COMBINATIONS + 1))}
    misspelt = _TAX | {"parameters": {"covered_category": _FUELS}}
    wrong_rate = _TAX | {"parameters": _PARAMETERS | {"rate_schedule": "abc"}}
    cut = {"policy": "tax_benefit", "parameters": {"first_rate": 0.11}}
    refused = {
        "Its arguments are population, start_year, policies": {"varry": {}},
        "61 combinations are too many": {"vary": too_many},
        "There is no parameter with this name": {"policies": [misspelt]},
        "`vary` cannot try 'taxe.rate_schedule'": {"vary": {"taxe.rate_schedule": [1]}},
        "library (fr-deciles-2017, ": {"population": "fr-2050"},
        "solar_panels, or a population that describes it": {
            "population": "made-up-100",
            "decisions": ["car", "heating"],
        },
        "The table cannot be saved": {"save_table": "../../table"},
        "It has no argument 'compared_with'": {"compared_with": "none"},
        "start_year: Input should be a valid integer": {"start_year": "soon"},
        "tenths.0: Input should be greater than or equal to 1": {"tenths": [0]},
        "Start in 2019 or later": {"start_year": 1990, "end_year": 2026},
        "Use one of: carbon_tax, tax_benefit, energy_voucher": {"policies": [{"policy": "vat"}]},
        "Give changes.first_rate": {"policies": [cut]},
        'Write it as {"2026": 44.6}': {"policies": [wrong_rate]},
    }
    for words, change in refused.items():
        answer = ask("simulate", **_STUDY | change)
        assert words in answer
        assert all(part in answer for part in ("what: ", "why: ", "fix: "))
    assert ask("list_runs")["runs"] == []


def test_a_combination_that_cannot_be_computed_does_not_stop_the_others() -> None:
    fuels = {"tax.covered_categories": [["coal"], _FUELS]}
    coal, usual = ask("simulate", **_STUDY, vary=fuels)["runs"]
    assert "coal" in coal["refused"]
    assert usual["budget"][0] > 0
    assert [run["run_id"] for run in ask("list_runs")["runs"]] == [usual["run_id"]]  # no failed run is left


def test_a_run_of_an_earlier_version_is_listed_and_says_to_run_it_again(tmp_path: Path) -> None:
    old, new = (ask("simulate", **_STUDY)["runs"][0]["run_id"] for _ in range(2))
    record = tmp_path / "results" / old / "metadata.json"
    written = json.loads(record.read_text())
    del written["version"]
    record.write_text(json.dumps(written | {"compare_with": "no_carbon_tax"}))

    listed = {run["run_id"]: run for run in ask("list_runs")["runs"]}
    assert listed.keys() == {old, new} and "problem" not in listed[new]
    assert listed[old]["problem"] == "Made with an earlier version: run it again"
    assert listed[old]["title"] == listed[new]["title"]
    assert "fix: Run the simulation again" in ask("read_run", run_id=old)


def test_the_whole_table_goes_to_a_new_file() -> None:
    study = _STUDY | {"end_year": 2027, "vary": {"tax.rate_schedule": [60, 100]}, "save_table": "rates"}
    path = Path(ask("simulate", **study)["table"])
    with path.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 2 * 2 * 11  # rates, years, all households and ten tenths
    low, budget, high = (float(rows[0][f"budget{end}_eur"]) for end in ("_lowest", "", "_highest"))
    assert low < budget < high and budget > 1e6  # in EUR, not in million as in the answer
    assert "cannot be saved" in ask("simulate", **study)


def test_the_command_talks_to_the_program_that_starts_it(tmp_path: Path) -> None:
    """Nothing else than the protocol may be printed: one stray line would break the connection."""
    root = Path(__file__).resolve().parents[2]
    command = StdioServerParameters(
        command=sys.executable, args=["-m", "reformlab.server.mcp"], cwd=root, env={"HOME": str(tmp_path)}
    )
    assert ask("simulate", stdio_client(command), **_STUDY)["runs"][0]["budget"][0] > 0
    assert list((tmp_path / ".reformlab/results").iterdir())
