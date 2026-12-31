# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A tax on a purchase, alone or with an aid: the State receives it, and buyers count it as the price.

The figures are counted by hand on ``fr-deciles-2017``, ten rows of as many households, with the invented
decision ``next_car``: 5 % of them buy a car, 20 % an electric one, 50 % a light one, 30 % a heavy one, and
1,000 EUR more lower the logit of a car by 0.05.
"""

from __future__ import annotations

import io
from math import exp
from typing import Any

import pytest
from fastapi.testclient import TestClient

from reformlab.governance.replication import import_replication_package, reproduce_from_package
from reformlab.investment import load_example
from reformlab.server import dependencies as deps
from tests.assistant import ask

_DECILES, _HOMES, _TYPES = "fr-deciles-2017", "made-up-homes", "fr-types-2019"
_TENTH = 2_947_840  # households in each row


def _policy(decision: str = "next_car", /, **changes: Any) -> dict[str, Any]:
    named = {name.replace("__", "."): change for name, change in changes.items()}
    extra = {"decision": decision, "changes": named}
    return {"name": "Malus", "policy_type": "purchase_aid", "extra_params": extra}


def _run(api: TestClient, *policies: dict[str, Any], population: str = _DECILES, **more: Any) -> str:
    request = {"population_id": population, "start_year": 2026, "end_year": 2026, "policies": [*policies]}
    answer = api.post("/api/runs", json=request | more)
    assert answer.status_code == 200, answer.text
    return str(answer.json()["run_id"])


def _read(api: TestClient, address: str, run_id: str, **more: Any) -> dict[str, Any]:
    answer = api.post(address, json={"run_id": run_id} | more)
    assert answer.status_code == 200, answer.text
    return dict(answer.json())


def _taken(
    aid: float = 0, tax: float = 0, *, electric: float = 0.2, heavy: float = 0.3, reaction: float = -0.05
) -> tuple[float, float]:
    """The shares of the electric and of the heavy cars, once an aid and a tax change what they cost."""
    odds = (
        electric * exp(-reaction * aid / 1000),
        0.7 + 0.3 - electric - heavy,
        heavy * exp(reaction * tax / 1000),
    )
    return odds[0] / sum(odds), odds[2] / sum(odds)


def test_a_malus_is_paid_by_those_who_still_buy(api: TestClient) -> None:
    run = _run(api, _policy(heavy__tax=2000))
    buyers, heavy = 0.05 * 10 * _TENTH, _taken(tax=2000)[1]
    assert heavy < 0.3

    effects = _read(api, "/api/indicators/effects", run)
    data = {name: values[0] for name, values in effects["data"].items()}
    assert data["revenue"] == pytest.approx(buyers * heavy * 2000)
    assert data["budget"] == pytest.approx(data["revenue"]) and data["spending"] is None
    assert data["purchase_tax"] == pytest.approx(data["revenue"])
    # Every value of the example changes in turn: the lowest and the highest revenue
    others = [buyers * share / 0.05 * heavy * 2000 for share in (0.03, 0.08)]
    others += [buyers * _taken(tax=2000, **one)[1] * 2000 for one in ({"heavy": 0.2}, {"heavy": 0.45})]
    assert data["purchase_tax_lowest"] == pytest.approx(min(others))
    assert data["purchase_tax_highest"] == pytest.approx(max(others))
    ranges = _read(api, "/api/indicators/sensitivity", run)["data"]
    assert (min(ranges["budget"]), max(ranges["budget"])) == pytest.approx((min(others), max(others)))
    assert ranges["revenue"] == ranges["budget"]
    # It is not in the incomes, as the price of the car is not: the assumptions of the run say so
    assert data["mean_effect"] == 0
    said = _read(api, "/api/indicators/investment", run)["metadata"]["assumptions"]
    assert any("the tax paid on it" in text["en"] for text in said)

    # Each group, below 0 because households pay it
    view = _read(api, "/api/views", run, view="aid", by=["decile"], year=2026)["data"]
    assert {*view["paid_by"]} == {"buyers"}
    assert view["aid"] == pytest.approx([-data["revenue"] / 10] * 10)
    assert view["aided"] == pytest.approx([buyers * heavy / 10] * 10)
    # What goes on a purchase that would be made anyway, at most
    (of_buyers,) = (row for row in _read(api, "/api/indicators/choices", run)["metadata"]["aid"])
    assert (of_buyers["paid_by"], of_buyers["cost"][0]) == ("buyers", pytest.approx(data["revenue"]))
    assert of_buyers["windfall"][0] == pytest.approx(buyers * min(0.3, heavy) * 2000)
    assert of_buyers["more"][0] == pytest.approx(buyers * (heavy - 0.3))


def test_a_bonus_and_a_malus_together(api: TestClient) -> None:
    """4,000 EUR for the electric cars of five tenths, 2,000 EUR on the heavy cars of all."""
    bonus = {"amount": 4000, "who": {"income_decile": {"at_most": 5}}}
    run = _run(api, _policy(electric__aid=bonus, heavy__tax=2000))
    (electric, with_both), (_, with_malus) = _taken(aid=4000, tax=2000), _taken(tax=2000)
    of_a_tenth = 0.05 * _TENTH
    given = 5 * of_a_tenth * electric * 4000
    taken = 5 * of_a_tenth * (with_both + with_malus) * 2000

    data = {name: values[0] for name, values in _read(api, "/api/indicators/effects", run)["data"].items()}
    assert data["revenue"] == pytest.approx(taken) and data["spending"] == pytest.approx(given)
    assert data["budget"] == pytest.approx(taken - given)
    state = _read(api, "/api/views", run, view="budget", by=[])
    bars = {name: values[0] for name, values in state["data"].items()}
    assert (bars["received"], bars["paid_purchase_aid"]) == (pytest.approx(taken), pytest.approx(-given))
    # Each one more electric car costs the State what it gives, less what it takes
    (of_state,) = (
        row
        for row in _read(api, "/api/indicators/choices", run)["metadata"]["aid"]
        if row["paid_by"] == "state"
    )
    more = of_a_tenth * (5 * (electric - 0.2) + 5 * (_taken(tax=2000)[0] - 0.2))
    assert of_state["more"][0] == pytest.approx(more)
    assert of_state["cost_per_more"][0] == pytest.approx((given - taken) / more)


def test_two_policies_on_the_same_option_add_up(api: TestClient) -> None:
    by_tenth = _policy(heavy__tax=[1000] * 5 + [3000] * 5)
    share_of_the_price = _policy(heavy__tax={"value": "heavy_price", "times": 0.1})
    both = _read(api, "/api/indicators/effects", _run(api, by_tenth, share_of_the_price))["data"]
    amounts = [4800] * 5 + [6800] * 5
    assert both["revenue"][0] == pytest.approx(
        sum(0.05 * _TENTH * _taken(tax=amount)[1] * amount for amount in amounts)
    )


def test_a_tax_can_change_every_year(api: TestClient) -> None:
    by_year = {"value": {"2026": 0, "2027": 1000, "2028": 3000}, "by": "year"}
    run = _run(api, _policy(heavy__tax=by_year), end_year=2028)
    effects = _read(api, "/api/indicators/effects", run)["data"]
    revenue = [r for r, tenth in zip(effects["revenue"], effects["decile"], strict=True) if tenth == 0]
    expected = [0.05 * 10 * _TENTH * _taken(tax=tax)[1] * tax for tax in (0, 1000, 3000)]
    assert revenue == pytest.approx(expected)


def test_a_malus_already_in_the_law_is_replaced(api: TestClient) -> None:
    """The decision gives a tax today: the State gains the difference, and the chart shows both."""
    car = load_example("next_car") | {"id": "mine"}
    source = {"label": "Malus", "unit": "EUR", "source": "An assumption"}
    car["values"] = [*car["values"], {"name": "malus", "role": "cost", "value": 1000, **source}]
    car["options"] = [one | ({"tax": "malus"} if one["id"] == "heavy" else {}) for one in car["options"]]
    run = _run(api, _policy("mine", malus=2000), decisions=[car])

    buyers = 0.05 * 10 * _TENTH
    before, after = buyers * 0.3 * 1000, buyers * _taken(tax=1000)[1] * 2000
    state = _read(api, "/api/views", run, view="budget", by=[])
    bars = {name: values[0] for name, values in state["data"].items()}
    assert bars["received"] == pytest.approx(after)
    assert bars["replaced_purchase_aid"] == pytest.approx(-before)
    assert bars["change"] == pytest.approx(after - before)
    assert _read(api, "/api/indicators/effects", run)["data"]["purchase_tax"][0] == pytest.approx(
        after - before
    )
    # What it costs, for the screen
    request = {"population_id": _DECILES, "start_year": 2026, "end_year": 2026, "decisions": [car]}
    options = api.post("/api/runs/options", json=request | {"policies": [_policy("mine", malus=2000)]}).json()
    assert (options[2]["today"]["tax"], options[2]["with_policies"]["tax"]) == (1000, 2000)


def test_a_malus_on_the_cars_of_a_real_population(api: TestClient) -> None:
    """Several markets: the option is named with its market. Fewer new petrol cars, and less fuel tax."""
    run = _run(api, _policy("car", new__fuel__tax=1000), population=_TYPES)
    data = {name: values[0] for name, values in _read(api, "/api/indicators/effects", run)["data"].items()}
    assert data["purchase_tax_lowest"] < data["revenue"] < data["purchase_tax_highest"]
    chosen = _read(api, "/api/indicators/choices", run)["data"]
    rows = [dict(zip(chosen, row, strict=True)) for row in zip(*chosen.values(), strict=True)]
    (new,) = (r for r in rows if (r["way"], r["option"], r["group"]) == ("new", "fuel", 0))
    assert new["after"] < new["before"]
    assert data["revenue"] == pytest.approx(new["weight"] * new["after"] * 1000)
    item = next(
        one
        for one in api.get("/api/decisions").json()["decisions"]
        if (one["id"], one["population"]) == ("car", _TYPES)
    )
    assert [one["key"] for one in item["options"]][:2] == ["new.electric", "new.fuel"]


def test_the_same_with_groups_only_and_when_done_again(api: TestClient) -> None:
    malus = _policy(
        electric__aid=1000, heavy__tax={"amount": 2000, "who": {"income_decile": {"at_least": 4}}}
    )
    whole, kept = _run(api, malus), _run(api, malus, keep="groups")
    asked = [_read(api, "/api/indicators/effects", run)["data"] for run in (whole, kept)]
    assert asked[0] == asked[1]

    package = api.get(f"/api/results/{whole}/export/replication").content
    again = reproduce_from_package(
        import_replication_package(io.BytesIO(package)),
        deps.get_adapter(),
        population_path=deps.get_population_library().find(_DECILES).data_path,
    )
    assert again.passed, again.differences


@pytest.mark.parametrize(
    ("changes", "population", "why"),
    [
        ({"heavi__tax": 10}, _DECILES, "'option' is 'heavi': choose among electric, light and heavy"),
        ({"heavy__tax": -10}, _DECILES, "'tax' is -10, and must be 0 or more"),
        ({"electric__aid": 40000}, _DECILES, "is 40,000 EUR, more than its price, 35,000 EUR"),
        (
            {"heavy__tax": {"amount": 10, "who": {"tenure": ["owner"]}}},
            _DECILES,
            "The population has no tenure",
        ),
        ({"heavy__tax": {"amount": 10, "until": 2027}}, _DECILES, "The format has no 'until' here"),
        (
            {"heavy__tax": {"value": {"2027": 10}, "by": "year"}},
            _DECILES,
            "No number is given for year = 2026",
        ),
    ],
)
def test_what_cannot_be_computed_is_refused(
    api: TestClient, changes: dict[str, Any], population: str, why: str
) -> None:
    request = {
        "population_id": population,
        "start_year": 2026,
        "end_year": 2026,
        "policies": [_policy(**changes)],
    }
    answer = api.post("/api/runs", json=request)
    assert answer.status_code == 422, answer.text
    assert why in answer.json()["why"]["en"]


@pytest.mark.usefixtures("api")
def test_an_assistant_looks_for_a_balanced_bonus_and_malus() -> None:
    known = ask("list_policies_and_populations")["decision_examples"]["next_car"]
    assert [*known["options"]] == ["electric", "light", "heavy"]
    policy = {"policy": "purchase_aid", "name": "cars", "parameters": {"decision": "next_car"}}
    policy["parameters"]["changes"] = {"electric.aid": 4000, "heavy.tax": 2000}
    study = {"population": _DECILES, "start_year": 2026, "policies": [policy]}
    runs = ask("simulate", **study, vary={"cars.changes.heavy.tax": [0, 2000, 4000]})["runs"]
    budgets = [run["budget"][0] for run in runs]
    assert budgets == sorted(budgets) and budgets[0] < 0 < budgets[-1]
    assert [run["purchase_tax"][0] for run in runs[1:]] == sorted(run["purchase_tax"][0] for run in runs[1:])
    assert runs[1]["budget"][0] == pytest.approx(
        runs[1]["purchase_tax"][0] - runs[1]["aid_cost"][0], rel=0.01
    )
