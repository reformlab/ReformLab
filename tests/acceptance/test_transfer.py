# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A targeted aid or levy on the real server: with other policies, by group, saved, compared, done again."""

from __future__ import annotations

import io
from typing import Any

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
        "Who meet the conditions: Low incomes",
        "Who meet the conditions: Large users",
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
    runs = {
        (run["transfer.amount"], run["transfer.values.claims"]): run
        for run in ask("simulate", **study, vary=vary)["runs"]
    }
    whole = runs[200, 100]["budget"][0]
    assert runs[100, 50]["budget"][0] == pytest.approx(whole / 4, abs=1) and -700 < whole < -400
    concerned = runs[100, 50]["concerned"]
    assert concerned["Who claim the aid or pay the levy"] == pytest.approx(
        concerned["Who meet the conditions"] / 2
    )
