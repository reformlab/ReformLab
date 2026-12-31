# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A targeted aid or levy on the real server: with other policies, by group, saved, compared, done again."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from reformlab.governance.replication import import_replication_package, reproduce_from_package
from reformlab.server import dependencies as deps
from tests.assistant import ask

_DECILES, _HOMES, _TYPES = "fr-deciles-2017", "made-up-homes", "fr-types-2019"
_TENTH = 2_947_840  # households in each row of fr-deciles-2017


def _policy(name: str, **rules: Any) -> dict[str, Any]:
    return {"name": name, "policy_type": "transfer", "extra_params": rules}


_AID = _policy("Low incomes", amount=100, who={"income_decile": {"at_most": 3}}, take_up=0.5)
_LEVY = _policy("Large users", amount=50, who={"energy_natural_gas": {"above": 480}}, paid_by="households")
_TAX = {
    "name": "Tax", "policy_type": "carbon_tax", "rate_schedule": {"2026": 100},
    "covered_categories": ["transport_fuel", "heating_fuel", "natural_gas"],
}  # fmt: skip
_VOUCHER = {"name": "Voucher", "policy_type": "energy_voucher", "rate_schedule": {"2026": 2}}


def _run(api: TestClient, population: str, *policies: dict[str, Any], **more: Any) -> str:
    request = {"population_id": population, "start_year": 2026, "end_year": 2026}
    given = {"policies": [*policies]} if policies else {}
    answer = api.post("/api/runs", json=request | given | more)
    assert answer.status_code == 200, answer.text
    return str(answer.json()["run_id"])


def _sent(api: TestClient, table: str) -> str:
    """Send a table as a user does, with commas or spaces between its cells, and return its name."""
    content = "\n".join(",".join(line.split()) for line in table.strip().splitlines())
    answer = api.post("/api/populations/upload", files={"file": ("mine.csv", content.encode())})
    assert answer.status_code == 200, answer.text
    return str(answer.json()["id"])


def _effects(api: TestClient, run_id: str, **more: Any) -> dict[str, Any]:
    answer = api.post("/api/indicators/effects", json={"run_id": run_id} | more)
    assert answer.status_code == 200, answer.text
    return dict(answer.json())


def test_an_aid_and_a_levy_are_counted_by_hand(api: TestClient) -> None:
    """Three tenths receive 100 EUR, half of them claim it. Two tenths, the 9th and the 10th, pay 50 EUR."""
    effects = _effects(api, _run(api, _DECILES, _AID, _LEVY))
    data, about = effects["data"], effects["metadata"]

    given, taken = 3 * _TENTH * 100 / 2, 2 * _TENTH * 50
    assert (data["revenue"][0], data["spending"][0]) == (pytest.approx(taken), pytest.approx(given))
    assert data["budget"][0] == pytest.approx(taken - given)
    assert data["mean_effect"] == pytest.approx(
        [(given - taken) / _TENTH / 10, *[50] * 3, *[0] * 5, *[-50] * 2]
    )
    assert data["winners"][0] == pytest.approx(1.5 * _TENTH, rel=1e-6)
    assert data["losers"][0] == pytest.approx(2 * _TENTH, rel=1e-6)
    # Each one has its own line, with its name
    assert [column["name"]["en"] for column in about["counts"]] == [
        "Who have a right to the aid, or owe the levy: Low incomes",
        "Who have a right to the aid, or owe the levy: Large users",
        "Who claim the aid or pay the levy: Low incomes",
        "Who claim the aid or pay the levy: Large users",
    ]
    counted = [data[column["column"]][0] / _TENTH for column in about["counts"]]
    assert counted == pytest.approx([3, 2, 1.5, 2])
    assert [one["name"]["fr"] for one in about["payments"]] == ["Coût de l'aide ciblée : Low incomes"]


def test_with_other_policies_the_amounts_add_up(api: TestClient) -> None:
    """A carbon tax, a voucher and an aid: each one is computed alone, then they are added."""
    aid = _policy("Gas", amount=200, who={"heating": ["gas"], "income_decile": {"at_most": 3}})
    alone = [_effects(api, _run(api, _TYPES, one))["data"] for one in (_TAX, _VOUCHER, aid)]
    both = _effects(api, _run(api, _TYPES, _TAX, _VOUCHER, aid))["data"]
    assert both["budget"][0] == pytest.approx(sum(one["budget"][0] for one in alone))
    assert both["mean_effect"] == pytest.approx([sum(of) for of in zip(*(a["mean_effect"] for a in alone))])
    assert both["paid_transfer"][0] == pytest.approx(-alone[2]["budget"][0]) and alone[2]["budget"][0] < -4e8


def test_the_charts_say_who_it_concerns_and_what_it_costs(api: TestClient) -> None:
    run = _run(api, _DECILES, _AID, _LEVY)

    def view(**asked: Any) -> dict[str, Any]:
        answer = api.post("/api/views", json={"run_id": run, "year": 2026} | asked)
        assert answer.status_code == 200, answer.text
        return dict(answer.json())

    means = view(view="means", by=["decile"])
    first = means["metadata"]["counts"][0]["column"]
    assert means["data"][first] == [100] * 3 + [0] * 7  # in %
    claimed = means["metadata"]["counts"][2]["column"]
    assert means["data"][claimed] == [50] * 3 + [0] * 7
    budget = view(view="budget", by=[])["data"]
    assert budget["paid_transfer_1"] == [pytest.approx(-150 * _TENTH)]
    assert budget["received"] == [pytest.approx(100 * _TENTH)]
    bands = view(view="distribution", by=[], bands=[-100, 150, 50])["data"]
    of_band = {low: count for low, count in zip(bands["from"], bands["households"]) if count}
    assert of_band == {
        -100: pytest.approx(2 * _TENTH, abs=1),  # a loss of 50 is the smallest of its band
        0: pytest.approx(6.5 * _TENTH, abs=1),
        100: pytest.approx(1.5 * _TENTH, abs=1),
    }


def test_the_same_results_with_groups_only_and_from_a_saved_set(api: TestClient) -> None:
    whole = _effects(api, _run(api, _HOMES, _AID), group_by="heating")["data"]
    kept = _effects(api, _run(api, _HOMES, _AID, keep="groups", group_by=["heating"]), group_by="heating")
    assert kept["data"] == whole

    saved = {"name": "mine", "policies": [_AID, _LEVY]}
    assert api.post("/api/portfolios", json=saved).status_code == 201
    opened = api.get("/api/portfolios/mine").json()["policies"]
    assert [one["parameters"]["amount"] for one in opened] == [100, 50]
    direct, again = (
        _effects(api, run)["data"]
        for run in (_run(api, _DECILES, _AID, _LEVY), _run(api, _DECILES, portfolio_name="mine"))
    )
    assert again == direct


def test_two_runs_are_compared_and_a_run_is_done_again(api: TestClient) -> None:
    larger = _policy("Low incomes", amount=200, who={"income_decile": {"at_most": 3}}, take_up=0.5)
    runs = [_run(api, _DECILES, one) for one in (_AID, larger)]
    answer = api.post("/api/comparison", json={"run_ids": runs})
    assert answer.status_code == 200, answer.text

    package = api.get(f"/api/results/{runs[0]}/export/replication").content
    again = reproduce_from_package(
        import_replication_package(io.BytesIO(package)),
        deps.get_adapter(),
        population_path=deps.get_population_library().find(_DECILES).data_path,
    )
    assert again.passed, again.differences


def test_households_can_decide_what_they_buy_at_the_same_time(api: TestClient) -> None:
    """Nobody buys another car because of a yearly aid: the budget has the aid beside what the law takes."""
    without, with_aid = (
        _effects(api, _run(api, _DECILES, *some, decisions=["car", "heating"]))["data"]
        for some in ((), (_AID,))
    )
    assert without["budget"][0] == pytest.approx(0)
    assert with_aid["budget"][0] == pytest.approx(-150 * _TENTH)
    assert with_aid["mean_effect"] == pytest.approx([15, *[50] * 3, *[0] * 7])
    # The tax in force is taken too, but this is not what the levy brings
    levy = _run(api, _DECILES, _LEVY, decisions=["car", "heating"])
    ranges = api.post("/api/indicators/sensitivity", json={"run_id": levy}).json()["data"]
    assert ranges["variant"][0] == "central"
    assert ranges["revenue"][0] == pytest.approx(_effects(api, levy)["data"]["revenue"][0])


def test_an_aid_replaces_rules_that_the_user_writes(api: TestClient) -> None:
    """100 EUR for the first three tenths become 150 EUR for the first two."""
    before = {"amount": 100, "who": {"income_decile": {"at_most": 3}}}
    after = _policy("Fewer", amount=150, who={"income_decile": {"at_most": 2}}, replaces=before)
    run = _run(api, _DECILES, after)
    data = _effects(api, run)["data"]
    assert data["budget"][0] == pytest.approx(0, abs=1)
    assert data["mean_effect"] == pytest.approx([0, 50, 50, -100, *[0] * 7], abs=1e-9)
    assert (data["winners"][0], data["losers"][0]) == (pytest.approx(2 * _TENTH), pytest.approx(_TENTH))
    asked = {"run_id": run, "year": 2026, "view": "budget", "by": []}
    budget = api.post("/api/views", json=asked).json()["data"]
    assert budget["paid_transfer"] == [pytest.approx(-300 * _TENTH)]
    assert budget["replaced_transfer"] == [pytest.approx(300 * _TENTH)]
    # Nothing that this population documents changes the amounts: a refusal in words, not a failure
    refused = api.post("/api/indicators/sensitivity", json={"run_id": run})
    assert refused.status_code == 422 and "no other value" in refused.json()["why"]["en"]


def test_words_that_look_like_numbers_are_words(api: TestClient) -> None:
    """Departments 75 and 2A, and a size of 1, 2 or 3+: written as the table has them, or as a number."""
    table = _sent(
        api,
        """
        household_id household_weight income department size
        1            10               9000   75         1
        2            20               12000  2A         2
        3            40               15000  974        3+
        4            80               20000  75         3+
        """,
    )
    for who, households in (
        ({"department": ["75"]}, 90),
        ({"department": [75]}, 90),
        ({"department": ["2A", "974"]}, 60),
        ({"size": ["1", "3+"]}, 130),
        ({"size": [2]}, 20),
    ):
        data = _effects(api, _run(api, table, _policy("Aid", amount=1, who=who)))["data"]
        assert data["budget"][0] == pytest.approx(-households), who
    aid = _policy("Aid", amount=1, who={"department": ["13"]})
    refused = api.post(
        "/api/runs", json={"population_id": table, "start_year": 2026, "end_year": 2026, "policies": [aid]}
    )
    assert "never '13': it can be 2A, 75 and 974" in refused.json()["why"]["en"]


def test_a_food_voucher_needs_no_energy(api: TestClient) -> None:
    """The table only says who lives there and what they earn. A carbon tax is the only thing refused."""
    table = _sent(
        api,
        """
        household_id household_weight income persons children
        1            1000             9000   1       0
        2            2000             18000  4       2
        3            500              60000  3       1
        """,
    )
    (said,) = api.get(f"/api/populations/{table}").json()["warnings"]
    assert "nothing about energy" in said["en"] and "ne dit rien de l'énergie" in said["fr"]

    amount = {"value": 150, "times": {"column": "persons"}}
    food = _policy("Food", amount=amount, who={"income": {"below": 20000}}, take_up=0.8)
    data = _effects(api, _run(api, table, food))["data"]
    assert data["budget"][0] == pytest.approx(-0.8 * 150 * (1000 * 1 + 2000 * 4))
    refused = api.post(
        "/api/runs", json={"population_id": table, "start_year": 2026, "end_year": 2026, "policies": [_TAX]}
    )
    assert refused.status_code == 422 and "no carbon_emissions" in refused.json()["why"]["en"]


def test_a_levy_replaces_the_carbon_tax_while_households_decide(api: TestClient) -> None:
    """The same as a tax brought to 0 beside the levy: nobody pays the tax in force any more."""
    litres = {"column": "energy_transport_fuel", "plus": {"column": "energy_transport_diesel"}}
    levy = {"amount": {"value": 0.12, "times": litres}, "paid_by": "households"}
    no_tax = {**_TAX, "rate_schedule": {"2026": 0, "2027": 0, "2028": 0}}
    alone, beside = (
        _effects(api, _run(api, _DECILES, *some, decisions=["car"], end_year=2028))["data"]
        for some in (
            [_policy("Levy", **levy, replaces="carbon_tax")],
            [no_tax, _policy("Levy", **levy)],
        )
    )
    assert alone["budget"] == pytest.approx(beside["budget"]) and alone["budget"][-11] < 0
    assert alone["mean_effect"] == pytest.approx(beside["mean_effect"])


# A tenth of households in each row: gas for the first seven. Each year one home with gas in ten chooses its
# heating, and four of these in ten take a heat pump
_HOMES_WITH_GAS = (
    "household_id household_weight income heating energy_natural_gas energy_heating_fuel\n"
) + "\n".join(
    f"{i} 1000 {i * 5000} {'gas' if i <= 7 else 'electric'} {[1000, 2000, 0][(i > 4) + (i > 7)]} 0"
    for i in range(1, 11)
)
_STILL_GAS = [1, 0.96, 0.96**2]  # share of the first seven that still have gas, on 1 January of each year
_HEAT_PUMP: dict[str, Any] = {
    "name": "Heat pump", "id": "pump", "who": {"heating": ["gas"]}, "rate": "each_year",
    "options": [
        {"name": "Gas", "id": "gas", "sets": {"heating": "gas"}},
        {
            "name": "Heat pump", "id": "pump", "share": "pumps", "sets": {"heating": "heat pump"},
            "energy": {"energy_natural_gas": 0},
        },
    ],
    "sensitivity": "reaction", "years": 1, "interest": 0,
    "shown": {"pumps": {"name": "Heat pumps", "who": {"heating": ["heat pump"]}}},
    "values": [
        {"name": "each_year", "role": "owned", "label": "Who choose", "unit": "%", "value": 10,
         "source": "Invented"},
        {"name": "pumps", "role": "chosen", "label": "Pumps", "unit": "%", "value": 40, "source": "Invented"},
        {"name": "reaction", "role": "reaction", "label": "Reaction", "unit": "log-odds", "value": -0.1,
         "source": "Invented"},
    ],
}  # fmt: skip


def _with_pumps(
    api: TestClient, table: str, *policies: dict[str, Any], decision: dict[str, Any] = _HEAT_PUMP
) -> list[dict[str, float]]:
    """Return the overall effects of each year from 2026 to 2028, with this decision."""
    run = _run(api, table, *policies, decisions=[decision], end_year=2028)
    data = _effects(api, run)["data"]
    overall = [i for i, tenth in enumerate(data["decile"]) if tenth == 0]
    return [{name: of[i] for name, of in data.items() if name != "decile"} for i in overall]


def test_an_aid_follows_what_households_have_become(api: TestClient) -> None:
    """96 % of the homes heated with gas still are after a year, and 96 % of these after another one."""
    table, still = _sent(api, _HOMES_WITH_GAS), _STILL_GAS
    gas = _policy("Gas", amount=100, who={"heating": ["gas"]})
    assert [year["budget"] for year in _with_pumps(api, table, gas)] == pytest.approx(
        [-100 * 7000 * share for share in still]
    )
    left = _policy("Left", amount=100, who={"heating_at_first": ["gas"], "heating": ["heat pump"]})
    years = _with_pumps(api, table, left)
    assert [year["budget"] for year in years] == pytest.approx([-100 * 7000 * (1 - share) for share in still])
    assert [year["winners"] for year in years] == pytest.approx(
        [7000 * (1 - share) for share in still], abs=1
    )
    # A maximum is for each home: those that left gas have no bill, the others still have all of theirs
    bill = {"value": 0.1, "times": {"column": "energy_natural_gas"}, "at_most": 150}
    years = _with_pumps(api, table, _policy("Bill", amount=bill))
    assert [year["budget"] for year in years] == pytest.approx(
        [-(100 * 4000 + 150 * 3000) * share for share in still]
    )


def test_an_aid_for_electric_cars_follows_what_each_household_owns(api: TestClient) -> None:
    """100 EUR for the chance that the cars of the household are electric, and nothing without a car.

    The results also hold how many electric cars it can expect to own, out of how many cars: 0.3 to 1.9 here.
    """
    electric = _policy("Electric", amount=100, who={"car": ["electric"]})
    run = _run(api, _DECILES, electric, decisions=["car"], end_year=2028)
    rows = pa_csv.read_csv(io.BytesIO(api.get(f"/api/results/{run}/export/csv").content))
    own, cars, aid = (
        rows[name].to_numpy() for name in ("own_electric_cars", "own_electric_cars_out_of", "transfer")
    )
    assert aid == pytest.approx(100 * own / cars * np.minimum(cars, 1)) and (aid > 0).all()

    # The name of the result is not the one of the column: the refusal gives what to write
    wrong = _policy("Electric", amount=100, who={"own_electric_cars": {"above": 0}})
    request = {"population_id": _DECILES, "start_year": 2026, "end_year": 2026}
    answer = api.post("/api/runs", json=request | {"policies": [wrong], "decisions": ["car"]})
    assert answer.status_code == 422 and '{"car": ["electric"]}' in answer.json()["why"]["en"]


def test_an_energy_that_a_choice_brings_is_taxed(api: TestClient) -> None:
    """Those who leave gas burn 500 litres of oil, and burnt none: a levy and the carbon tax count them."""
    gas, pump = _HEAT_PUMP["options"]
    to_oil = _HEAT_PUMP | {
        "options": [gas, pump | {"energy": {"energy_natural_gas": 0, "energy_heating_fuel": "litres"}}],
        "values": [
            *({**one, "value": -1e-9} if one["name"] == "reaction" else one for one in _HEAT_PUMP["values"]),
            {
                "name": "litres",
                "role": "cost",
                "label": "Oil",
                "unit": "L",
                "value": 500,
                "source": "Invented",
            },
        ],
    }
    levy = _policy(
        "Levy", amount={"value": 0.1, "times": {"column": "energy_heating_fuel"}}, paid_by="households"
    )
    tax = {"policy_type": "carbon_tax", "name": "Tax", "covered_categories": ["heating_fuel"]}
    tax |= {"rate_schedule": {str(year): 100 for year in (2026, 2027, 2028)}}
    years = _with_pumps(api, _sent(api, _HOMES_WITH_GAS), levy, tax, decision=to_oil)
    expected = []
    for still in _STILL_GAS:
        litres, gas_left = (
            500 * 7000 * (1 - still),
            1e7 * still,
        )  # 4,000 homes with 1,000 m³, 3,000 with 2,000
        in_force = 0.0446 * (2.65 * litres + 2.086 * gas_left)
        expected.append((0.1 + 0.1 * 2.65) * litres - in_force)
    assert [year["budget"] for year in years] == pytest.approx(expected)


def test_the_range_of_a_levy_counts_what_households_have_become(api: TestClient, tmp_path: Path) -> None:
    """Other incomes change who pays, on the energy that is left. More gas brings as much more."""
    table = _sent(api, _HOMES_WITH_GAS)
    folder = tmp_path / "uploaded" / table
    pq.write_table(pa.table({"income": [i * 5000.0 for i in (12, *range(2, 11))]}), folder / "richer.parquet")
    said = {"label": {"en": "x", "fr": "x"}, "source": {"en": "x", "fr": "x"}}
    variants = [
        {"name": "more_gas", "scale": {"energy_natural_gas": 1.1}},
        {"name": "richer", "data": "richer.parquet"},
    ]
    (folder / "sensitivity.json").write_text(json.dumps([one | said for one in variants]))
    levy = _policy(
        "Levy",
        amount={"value": 0.1, "times": {"column": "energy_natural_gas"}},
        who={"income": {"above": 22000}},
        paid_by="households",
    )
    run = _run(api, table, levy, decisions=[_HEAT_PUMP], end_year=2027)
    found = api.post("/api/indicators/sensitivity", json={"run_id": run}).json()["data"]
    of_2027 = {
        name: (revenue, budget)
        for year, name, revenue, budget in zip(
            found["year"], found["variant"], found["revenue"], found["budget"], strict=True
        )
        if year == 2027
    }
    left = 0.1 * 2000 * 3000 * 0.96
    assert of_2027 == {
        "central": pytest.approx((left, left)),
        "more_gas": pytest.approx((1.1 * left, 1.1 * left)),
        "richer": pytest.approx((left + 0.1 * 1000 * 1000 * 0.96,) * 2),
    }


def test_its_own_assumption_is_in_the_range(api: TestClient) -> None:
    aid = _policy(
        "Low incomes",
        amount=100,
        who={"income_decile": {"at_most": 3}},
        values=[{"name": "claims", "value": 50, "unit": "%"}],
        take_up="claims",
        variants=[{"name": "all", "label": "All claim it", "source": "assumption", "set": {"claims": 100}}],
    )
    ranges = api.post("/api/indicators/sensitivity", json={"run_id": _run(api, _DECILES, aid)}).json()["data"]
    of_variant = dict(zip(ranges["variant"], ranges["budget"]))
    assert of_variant["all"] == pytest.approx(-300 * _TENTH)
    assert {round(cost) for name, cost in of_variant.items() if name != "all"} == {-150 * _TENTH}


def test_a_missing_column_is_refused_and_the_others_are_named(api: TestClient) -> None:
    aid = _policy("Owners", amount=100, who={"tenure": ["owner"]})
    request = {"population_id": _DECILES, "start_year": 2026, "end_year": 2026, "policies": [aid]}
    answer = api.post("/api/runs", json=request)
    assert answer.status_code == 422
    assert "The population has no column tenure. It has energy_heating_fuel" in answer.json()["why"]["en"]
    assert "La population n'a pas de colonne tenure" in answer.json()["why"]["fr"]


def test_a_calculation_too_long_is_refused_in_words(api: TestClient) -> None:
    amount: Any = 1
    for _ in range(900):
        amount = {"value": 1, "times": amount}
    request = {"population_id": _DECILES, "start_year": 2026, "end_year": 2026}
    answer = api.post("/api/runs", json=request | {"policies": [_policy("Long", amount=amount)]})
    assert answer.status_code == 422 and "too long" in answer.json()["why"]["en"]


def test_what_a_policy_can_depend_on_is_listed(api: TestClient) -> None:
    columns = api.get("/api/runs/group-columns", params={"population_id": _HOMES}).json()
    numbers = {one["name"]: one["unit"] and one["unit"]["en"] for one in columns["numbers"]}
    assert numbers["energy_natural_gas"] == "m³ per year" and numbers["persons"] is None
    assert not {"household_id", "household_weight", "tenure"} & {*numbers}


@pytest.mark.usefixtures("api")
def test_an_assistant_writes_a_rule_and_tries_it() -> None:
    listed = ask("list_policies_and_populations")
    assert "income_decile" in listed["format_of_rules"] and "transfer" in listed["policies"]
    here = next(one for one in listed["populations"] if one["id"] == _TYPES)
    assert here["numbers"]["energy_natural_gas"] == "Natural gas, m³ per year"

    rules = {"who": {"income_decile": {"at_most": 3}, "heating": ["gas"]}, "amount": 200, "take_up": "claims"}
    rules |= {"values": [{"name": "claims", "value": 100, "unit": "%"}]}
    study = {
        "population": _TYPES,
        "start_year": 2026,
        "policies": [{"policy": "transfer", "parameters": rules}],
    }
    vary = {"transfer.amount": [100, 200], "transfer.values.claims": [50, 100]}
    answer = ask("simulate", **study, vary=vary)
    runs = {(run["transfer.amount"], run["transfer.values.claims"]): run for run in answer["runs"]}
    whole = runs[200, 100]["budget"]
    assert runs[100, 50]["budget"] == pytest.approx(whole / 4, abs=1) and -700 < whole < -400
    # The other incomes of this population are those of the energy voucher, that this rule does not read
    assert any("no range" in limit and "how far they could be wrong" in limit for limit in answer["limits"])
    concerned = runs[100, 50]["concerned"]
    assert concerned["Who claim the aid or pay the levy"] == pytest.approx(
        concerned["Who have a right to the aid, or owe the levy"] / 2
    )
