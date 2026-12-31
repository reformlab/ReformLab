# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""An aid for a purchase, as a policy among others: how it is written, and what it is added to."""

from __future__ import annotations

from functools import reduce
from operator import getitem
from typing import Any

import pytest
from fastapi.testclient import TestClient

from reformlab.investment import InvestmentRun, load_example

_HOMES, _TYPES = "made-up-homes", "fr-types-2019"
_AID = {"small_aid": 1000, "large_aid": 1000}


def _aid(decision: str = "solar_panels", **changes: Any) -> dict[str, Any]:
    extra = {"decision": decision, "changes": changes}
    return {"name": "Aid", "policy_type": "purchase_aid", "extra_params": extra}


def _voucher(times: float) -> dict[str, Any]:
    return {"name": "Voucher", "policy_type": "energy_voucher", "rate_schedule": {"2026": times}}


def _request(population: str, *policies: dict[str, Any], **more: Any) -> dict[str, Any]:
    years = {"start_year": 2026, "end_year": 2026}
    return {"population_id": population, **years, "policies": [*policies], **more}


def _range(api: TestClient, run_id: str) -> dict[str, dict[str, Any]]:
    """The totals of 2026 with each documented value changed, by variant."""
    data = api.post("/api/indicators/sensitivity", json={"run_id": run_id}).json()["data"]
    return {name: {key: data[key][i] for key in data} for i, name in enumerate(data["variant"])}


def _effects(api: TestClient, population: str, *policies: dict[str, Any], **more: Any) -> dict[str, Any]:
    """The effects of 2026 on all households, and what the answer says of the run."""
    run = api.post("/api/runs", json=_request(population, *policies, **more))
    assert run.status_code == 200, run.text
    answer = api.post("/api/indicators/effects", json={"run_id": run.json()["run_id"]}).json()
    first = {name: values[0] for name, values in answer["data"].items()}
    return first | {"about": answer["metadata"], "run_id": run.json()["run_id"]}


def test_an_aid_and_a_voucher_are_added(api: TestClient) -> None:
    """The voucher changes no choice, and the aid changes no income: the budget is the sum."""
    aid, voucher = _aid(**_AID), _voucher(2)
    of_aid, of_voucher = (_effects(api, _TYPES, one) for one in (aid, voucher))
    alone = [of_aid["budget"], of_voucher["budget"]]
    both = _effects(api, _TYPES, aid, voucher)
    assert both["budget"] == pytest.approx(sum(alone)) and max(alone) < -100e6
    assert both["aid_cost"] == pytest.approx(-alone[0])
    assert both["about"]["policy_types"] == ["energy_voucher", "purchase_aid"]
    assert both["revenue"] is None  # neither is a tax
    # The range has what other incomes change in the vouchers, and what other buyers change in the aid
    by_aid, by_voucher, ranges = (_range(api, one["run_id"]) for one in (of_aid, of_voucher, both))
    incomes = [name for name in by_voucher if name.startswith("voucher_")]
    assert incomes and {*incomes, *by_aid} == {*ranges}
    for name in incomes:
        for amount in ("paid_energy_voucher", "entitled_households", "mean_effect_d0", "mean_effect_d1"):
            assert ranges[name][amount] == pytest.approx(by_voucher[name][amount])
        assert ranges[name]["budget"] == pytest.approx(by_voucher[name]["budget"] + alone[0])
    assert ranges["panels_high"]["budget"] == pytest.approx(by_aid["panels_high"]["budget"] + alone[1])

    # With a tax that gives everything back as well, each has its bar in the chart of the State
    tax: dict[str, Any] = {"name": "Tax", "policy_type": "carbon_tax", "rate_schedule": {"2026": 80}}
    tax |= {"covered_categories": ["natural_gas"], "extra_params": {"redistribution_type": "lump_sum"}}
    of_all = _effects(api, _TYPES, aid, voucher, tax)
    asked = {"run_id": of_all["run_id"], "view": "budget", "by": [], "year": 2026}
    state = {name: values[0] for name, values in api.post("/api/views", json=asked).json()["data"].items()}
    paid = [f"paid_{one}" for one in ("carbon_tax", "energy_voucher", "purchase_aid")]
    replaced = [f"replaced_{one}" for one in ("carbon_tax", "energy_voucher", "purchase_aid")]
    assert [*state] == ["year", "received", *paid, *replaced, "change"]
    assert state["received"] > 0 and max(state[one] for one in paid) < -90e6
    assert state["replaced_carbon_tax"] < 0 < state["replaced_energy_voucher"]
    assert state["replaced_purchase_aid"] == 0
    bars = [state[one] for one in ("received", *paid, *replaced)]
    assert sum(bars) == pytest.approx(state["change"]) == pytest.approx(of_all["budget"])
    assert -state["paid_purchase_aid"] == pytest.approx(of_all["aid_cost"]) == of_all["paid_purchase_aid"]


def test_an_aid_that_the_law_already_gives_is_replaced(api: TestClient) -> None:
    """The bar of the aid is all that the State pays. What it paid before is replaced, as for a voucher."""
    panels = load_example("solar_panels")
    given = [value | ({"value": 500} if value["name"] == "small_aid" else {}) for value in panels["values"]]
    run = _effects(api, _HOMES, _aid(small_aid=1500), decisions=[panels | {"values": given}])
    answer = api.post("/api/views", json={"run_id": run["run_id"], "view": "budget", "by": []}).json()
    state = {name: values[0] for name, values in answer["data"].items()}
    assert answer["metadata"]["payments"][0]["column"] == "paid_purchase_aid"
    (replaced,) = (law for law in answer["metadata"]["law"] if law["column"].startswith("replaced_"))
    assert replaced["column"] == "replaced_purchase_aid"
    assert replaced["name"]["en"] == "Replaced: the aid and the tax on purchases in force"
    assert state["received"] == 0 < state["replaced_purchase_aid"] < -state["paid_purchase_aid"] / 3
    assert state["change"] == pytest.approx(-run["aid_cost"], abs=0.01) == run["budget"]


def _state(api: TestClient, *policies: dict[str, Any], **more: Any) -> dict[str, Any]:
    """The bars of the State budget in 2027, what the answers say of them, and the range of 2027."""
    years = {"start_year": 2026, "end_year": 2027}
    made = api.post("/api/runs", json=_request(_TYPES, *policies, **years, **more)).json()
    run = {"run_id": made["run_id"]}
    chart = api.post("/api/views", json=run | {"view": "budget", "by": []}).json()
    data = api.post("/api/indicators/effects", json=run).json()["data"]
    whole = [i for i, tenth in enumerate(data["decile"]) if not tenth and data["year"][i] == 2027]
    effects = {name: values[whole[0]] for name, values in data.items()}
    ranges = api.post("/api/indicators/sensitivity", json=run).json()["data"]
    bars = {name: values[1] for name, values in chart["data"].items() if name != "year"}
    assert sum(bars.values()) - bars["change"] == pytest.approx(bars["change"], abs=0.01)
    assert bars["change"] == effects["budget"]
    return {
        "bars": bars,
        "names": {law["column"]: law["name"]["fr"] for law in chart["metadata"]["law"]},
        "effects": effects,
        "range": [revenue for i, revenue in enumerate(ranges["revenue"]) if ranges["year"][i] == 2027],
    }


def test_what_new_choices_change_in_a_law_that_no_policy_replaces(api: TestClient) -> None:
    """More electric cars pay less of the fuel tax in force: it is neither paid nor replaced by the aid."""
    aid = _aid("car", state_aid=3000)
    alone = _state(api, aid)
    lost = alone["bars"]["moved_carbon_tax"]
    assert -5e6 < lost < -0.1e6 and alone["effects"]["moved_carbon_tax"] == lost
    assert alone["bars"]["received"] == 0 and "replaced_carbon_tax" not in alone["bars"]
    words = "Effet des nouveaux choix : la taxe carbone déjà comprise dans les prix"
    assert alone["names"]["moved_carbon_tax"] == words
    assert alone["effects"]["revenue"] is None and {*alone["range"]} == {None}  # not a tax of 0

    # A user who sends the tax of today reads the whole of it, with its range
    taxes = {"rate_schedule": {"2026": 44.6, "2027": 44.6}}
    today = {"name": "Today", "policy_type": "carbon_tax", **taxes}
    fuels = {"covered_categories": ["transport_fuel", "heating_fuel", "natural_gas"]}
    both = _state(api, today | fuels, aid)
    paid = both["bars"]["received"]
    assert min(both["range"]) < paid < max(both["range"]) and paid == both["effects"]["revenue"] > 4e9
    assert paid + both["bars"]["replaced_carbon_tax"] == pytest.approx(lost, abs=1)
    assert both["bars"]["change"] == pytest.approx(alone["bars"]["change"], abs=1)


def test_a_voucher_does_not_replace_the_aid_in_force(api: TestClient) -> None:
    """No policy is about the panels that the State already aids: no bar, rather than two that cancel out."""
    panels = load_example("solar_panels")
    given = [value | ({"value": 500} if value["name"] == "small_aid" else {}) for value in panels["values"]]
    voucher = _voucher(2) | {"rate_schedule": {"2026": 2, "2027": 2}}
    run = _state(api, voucher, decisions=[panels | {"values": given}])
    assert run["bars"]["moved_purchase_aid"] == 0
    assert not {"paid_purchase_aid", "replaced_purchase_aid"} & {*run["bars"]}
    assert "paid_purchase_aid" not in run["effects"] and "moved_purchase_aid" not in run["effects"]
    assert run["effects"]["spending"] == run["effects"]["paid_energy_voucher"]


@pytest.mark.parametrize("keep", ["households", "groups"])
def test_who_receives_an_aid(api: TestClient, keep: str) -> None:
    """By tenth and by a column kept, apart from the effect on incomes: an aid makes no winner."""
    aid = _aid(small_aid=[1000] * 5 + [0] * 5, large_aid=0)
    run = _effects(api, _HOMES, aid, keep=keep, group_by=["tenure"] if keep == "groups" else [])
    assert run["aid_cost"] > 0 and (run["winners"], run["mean_effect"]) == (0, 0)
    assert run["about"]["aid_paid_by"] == {"state": {"en": "the State", "fr": "l'État"}}

    def received(by: str) -> dict[Any, dict[str, Any]]:
        asked = {"run_id": run["run_id"], "view": "aid", "by": [by], "year": 2026}
        answer = api.post("/api/views", json=asked)
        assert answer.status_code == 200, answer.text
        assert "the range is only known for the whole aid" in answer.json()["metadata"]["no_range"]["en"]
        data = answer.json()["data"]
        rows = [dict(zip(data, row, strict=True)) for row in zip(*data.values(), strict=True)]
        assert sum(row["aid"] for row in rows) == pytest.approx(run["aid_cost"])
        assert all(row["aid"] == row["aid_change"] and row["aid_by_law"] == 0 for row in rows)
        assert all(row["mean_aid"] == (pytest.approx(1000) if row["aided"] else None) for row in rows)
        return {row[by]: row for row in rows}

    tenths = received("decile")
    assert [tenth for tenth, row in tenths.items() if row["share"] > 0] == [1, 2, 3, 4, 5]
    assert sum(row["share"] for row in tenths.values()) == pytest.approx(100)
    assert {*received("tenure")} == {"owner", "private tenant", "social tenant"}


def test_a_run_without_aid_says_that_nobody_receives_one(api: TestClient) -> None:
    tax = {"name": "Tax", "policy_type": "carbon_tax", "rate_schedule": {"2026": 80}}
    run = _effects(api, _HOMES, tax | {"covered_categories": ["natural_gas"]})
    assert run["about"]["aid_paid_by"] == {}
    answer = api.post("/api/views", json={"run_id": run["run_id"], "view": "aid", "by": ["decile"]})
    assert "receive no aid" in answer.json()["why"]["en"]


def test_the_ways_to_write_an_aid(api: TestClient) -> None:
    """One amount for all, one for each tenth, one for each kind of owner, or a share of the price."""

    def cost(aid: Any) -> float:
        return float(_effects(api, _HOMES, _aid(small_aid=aid, large_aid=0))["aid_cost"])

    price = 9000
    assert cost({"value": 10, "percent_of": "small_price"}) == pytest.approx(cost(0.1 * price))
    assert cost([500] * 10) == pytest.approx(cost(500))
    lowest, others = cost([500] * 5 + [0] * 5), cost([0] * 5 + [500] * 5)
    assert 0 < lowest < cost(500) and lowest + others == pytest.approx(cost(500), rel=0.001)
    by_tenure = {"owner": 500, "private tenant": 0, "social tenant": 0}
    assert 0 < cost({"value": by_tenure, "by": "tenure"}) < cost(500)


@pytest.mark.parametrize(
    ("policies", "more", "why"),
    [
        ([_aid()], {}, "It has no 'changes'"),
        ([_aid(small_aid=500), _aid(small_aid=600)], {}, "Both give it a value"),
        ([_aid(small_price={"value": 90, "percent_of": "small_aid"}, small_aid={"value": 5,
          "percent_of": "small_price"})], {}, "is itself a share of another value"),
        ([_aid(small_aid={"value": {"yes": 5}, "by": "colour"})], {}, "has no colour"),
        ([_aid(small_aid={"value": {"owner": 500}, "by": "tenure"})], {}, "No number is given for tenure"),
        ([_aid(small_aid=500)], {"compare_with": "none"}, "its own effect would be counted"),
        ([], {}, "nothing to simulate"),
    ],
)  # fmt: skip
def test_an_aid_that_says_nothing_clear_is_refused(
    api: TestClient, policies: list[dict[str, Any]], more: dict[str, Any], why: str
) -> None:
    answer = api.post("/api/runs", json=_request(_HOMES, *policies, **more))
    assert answer.status_code == 422, answer.text
    assert why in answer.json()["why"]["en"]


def test_the_decisions_and_who_can_take_them(api: TestClient) -> None:
    listed = {(d["id"], d["population"]): d for d in api.get("/api/decisions").json()["decisions"]}
    solar = listed["solar_panels", None]
    assert solar["who"]["fr"] == (
        "Les ménages avec « Maison ou appartement » = maison et « Panneaux solaires » = aucun"
    )
    assert {_HOMES, _TYPES} <= set(solar["populations"])
    assert "has no dwelling" in solar["problems"]["fr-deciles-2017"]["en"]
    small = solar["options"][1]
    assert small["values"] == {"share": "small_share", "price": "small_price", "bill": "small_sold"}
    assert small["aid"] == {"state": "small_aid"}
    values = {value["name"]: value for value in solar["parameters"]}
    assert values["small_aid"]["can_change"] and not values["small_share"]["can_change"]
    assert solar["written"] == load_example("solar_panels")
    # The population of the average households describes its own
    car = listed["car", "fr-deciles-2017"]
    assert car["populations"] == ["fr-deciles-2017"] and car["options"][0]["way"]["en"] == "New car"


def test_every_group_of_a_value_is_said_in_words(api: TestClient) -> None:
    """A value can depend on a class of the decision, or on a column of the population: both have a name."""
    decisions = api.get("/api/decisions").json()["decisions"]
    values = [(one, value) for one in decisions for value in one["parameters"] if value["by"]]
    assert {value["by"] for _, value in values} >= {"aid_income", "dwelling"}
    for decision, value in values:
        words = decision["columns"].get(value["by"], decision["words"])
        assert {value["by"], *value["value"]} <= {*words}, value["name"]


def test_a_decision_is_checked_while_it_is_written(api: TestClient) -> None:
    mine = load_example("solar_panels") | {"id": "mine", "who": {"panels": ["large"], "roof": ["flat"]}}
    checked = api.post("/api/decisions", json={"written": mine}).json()
    assert checked["populations"] == [] and "has no roof" in checked["problems"][_TYPES]["en"]

    # The one before it says who has panels
    after = {**mine, "who": {"panels": ["large"]}, "start": {"battery": "none", "energy_electricity": 0}}
    alone, following = (
        api.post("/api/decisions", json={"written": after, "before": before}).json()
        for before in ([], ["solar_panels"])
    )
    assert "has no panels" in alone["problems"][_TYPES]["en"] and _TYPES in following["populations"]
    assert following["who"]["en"] == "Households with “Solar panels” = 6 kWp"

    # The format can go without ids and without values, not the form of the screen
    options = [{"name": "Nothing"}, {"name": "Insulation", "share": 1, "price": 1000}]
    short = {"name": "Works", "options": options, "sensitivity": 0}
    written = api.post("/api/decisions", json={"written": short}).json()["written"]
    assert [one["id"] for one in (written, *written["options"])] == ["Works", "Nothing", "Insulation"]
    assert written["values"] == []


def _end(name: str, end: str, value: float) -> dict[str, Any]:
    return {"name": f"{name}_{end}", "label": "Another value", "source": "A quote", "set": {name: value}}


@pytest.mark.parametrize(
    ("place", "wrong", "where", "why"),
    [
        (("options", 1, "price"), 9000, "options.1.price", "has no source"),
        (("options", 1, "name"), None, "options.1", "It does not say 'name'"),
        (("values", 2, "source"), None, "values.2", "'small_price' has no 'source'"),
        (("values", 2, "unit"), None, "values.2", "'small_price' has no 'unit'"),
        (("values", 2, "value"), None, "values.2.value", "It does not say 'value'"),
        (("values", 2, "source"), {"en": "A quote"}, "values.2", "source is not given in both languages"),
        (("variants", 0, "set"), None, "variants.0", "It does not say 'set'"),
        (("options", 1), "small", "options.1", "What is here must be an object, between { }"),
        (("variants",), {}, "", "'variants' must be a list, between [ ]"),
        # What a user can type
        (("name",), "", "name", "The name is empty"),
        (("options", 1, "name"), {"en": "", "fr": ""}, "options.1.name", "The name is empty"),
        (("options", 1, "name"), "Nothing", "options.1.name", "Two options are called 'Nothing'"),
        (("values", 0, "value"), 150, "values.0.value", "is 150%, and must be between 0 and 100%"),
        (
            ("values", 0, "value"),
            99.6,
            "values.1.value",
            "add up to 100.033%, and must",
        ),
        (("values", 2, "value"), -9000, "values.2.value", "is -9000, and must be 0 or more"),
        (("variants",), [_end("small_price", "low", 9500)], "values.2", "9500, is above 9000"),
        (("variants",), [_end("small_price", "high", 8000)], "values.2", "8000, is below 9000"),
        (("variants",), [_end("small_price", "low", -1)], "values.2.value", "must be 0 or more"),
    ],
)
def test_a_mistake_in_a_decision_says_where_it_is(
    api: TestClient, place: tuple[str | int, ...], wrong: Any, where: str, why: str
) -> None:
    """``None``: it is missing. The screen shows these words, for what is typed as for a file."""
    mine: Any = load_example("solar_panels")
    *path, key = place
    part = reduce(getitem, path, mine)
    if wrong is None:
        del part[key]
    else:
        part[key] = wrong
    refused = api.post("/api/decisions", json={"written": mine})
    assert refused.status_code == 422
    assert refused.json().get("where", "") == where and why in refused.json()["why"]["en"]


def test_the_words_of_a_decision_stay_its_own(api: TestClient) -> None:
    """Every decision written on screen calls its first option ``option_1``: none renames another."""

    def written(name: str, option: str, **more: Any) -> dict[str, Any]:
        column = f"{name}_taken"
        value = {"unit": "EUR", "source": "Made up", "label": "Price", "role": "cost"}
        return {
            "id": name,
            "name": name.capitalize(),
            "who": {column: ["none"]} | more,
            "start": {column: "none"},
            "options": [
                {"id": "none", "name": "Nothing"},
                {"id": "option_1", "name": option, "share": 1, "price": "cost", "sets": {column: "option_1"}},
            ],
            "sales_if_10_percent_cheaper": 0.1,
            "values": [{"name": "cost", "value": 5000, **value}],
            "words": {column: name.capitalize(), "option_1": option, "none": "not yet"},
        }

    battery = written("battery", "Battery of 5 kWh")
    control = written("control", "Box", battery_taken=["option_1"])
    said = api.post("/api/decisions", json={"written": control, "before": [battery]}).json()
    assert said["who"]["en"] == "Households with “Control” = not yet and “Battery” = Battery of 5 kWh"


def test_what_each_option_costs_today_and_with_the_policy(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The screen asks while the user types: the range, one calculation for each documented value, is not made
    monkeypatch.delattr(InvestmentRun, "_variants")
    request = _request(_HOMES, _aid(small_aid={"value": 10, "percent_of": "small_price"}))
    nothing, small, large = api.post("/api/runs/options", json=request).json()
    assert small["deciders"] == 2000  # those who live in one of the 20 kinds of houses, of 100 households
    assert (small["share"], large["share"]) == pytest.approx((0.00192, 0.00433))
    assert small["today"]["price"] == small["with_policies"]["price"] == 9000
    assert (small["today"]["aid"], small["with_policies"]["aid"]) == ({"state": 0}, {"state": 900})
    assert large["today"] == large["with_policies"]
    # What the panels save and sell in a year, in EUR
    assert nothing["today"]["bill"] == 0 > small["today"]["bill"] > large["today"]["bill"]
    # Without a policy, a decision shows its values of today
    asked = _request(_HOMES, decisions=["solar_panels"])
    assert [one["today"] for one in api.post("/api/runs/options", json=asked).json()][1] == small["today"]
