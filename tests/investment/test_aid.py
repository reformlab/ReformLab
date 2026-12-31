# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What an aid costs, for whom, and what it brings. Expected values are found by hand, for 1,000 houses."""

from __future__ import annotations

from math import exp
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pytest

from reformlab.investment import InvestmentRun, assumptions_of, read_decision
from reformlab.templates.current_law import current_law
from reformlab.text import Refusal

_HOMES = pa.table(
    {
        "household_id": range(10),
        "income": [10_000.0 * i for i in range(1, 11)],
        "household_weight": [100.0] * 10,
        "energy_natural_gas": [500.0] * 10,
    }
)
_FIRST, _LAST = 2026, 2035


def _value(name: str, value: Any, unit: str = "EUR", role: str = "cost") -> dict[str, Any]:
    return {"name": name, "role": role, "label": name, "unit": unit, "value": value, "source": "Made up"}


def _purchase(name: str, share: float, aid: Any = "aid", given: float = 0, **more: Any) -> dict[str, Any]:
    """Each year, a share of those who do not have a thing buy it. 1,000 EUR less adds 2 to their log-odds."""
    bought = {"id": "yes", "name": name, "share": "share", "price": "price", "aid": aid}
    return {
        "id": name,
        "name": name,
        "who": {name: ["no"]},
        "start": {name: "no"},
        "options": [{"id": "no", "name": "Nothing"}, bought | {"sets": {name: "yes"}}],
        "sensitivity": "reaction",
        "values": [
            *(_value("share", share, "%", "chosen"), _value("reaction", -2, "log-odds", "reaction")),
            *(_value("price", 3000), _value("aid", given)),
        ],
        **more,
    }


def _run(
    decisions: list[dict[str, Any]], changes: dict[str, Any], last: int = _LAST, homes: pa.Table = _HOMES
) -> InvestmentRun:
    years = range(_FIRST, last + 1)
    read = tuple(read_decision(decision) for decision in decisions)
    return InvestmentRun(read, homes, (current_law(years, 44.6),), years, changes=changes)


def _aid(run: InvestmentRun, decision: str | None, year: int, payer: str = "state") -> dict[str, float]:
    """Return the results of a year, without their range."""
    rows = run.entry["value"]["aid"]
    asked = (year, decision, payer)
    row = next(row for row in rows if (row["year"], row["decision"], row["paid_by"]) == asked)
    return {key: figure[0] for key, figure in row.items() if isinstance(figure, list)}


def _more(run: InvestmentRun, decision: str, year: int) -> float:
    rows = run.choices().filter((pc.field("option") == "yes") & (pc.field("group") == 0))
    asked = (year, decision)
    return float(next(r["more"] for r in rows.to_pylist() if (r["year"], r["decision"]) == asked))


def _with_aid(share: float, amount: float) -> float:
    odds = share / (1 - share) * exp(2 * amount / 1000)
    return odds / (1 + odds)


def test_an_aid_kept_for_ten_years_mostly_brings_purchases_forward() -> None:
    run = _run([_purchase("thermostat", 10)], {"thermostat": {"aid": 200}})
    share, faster = 0.1, _with_aid(0.1, 200)
    spent = 0.0
    for_all = ("cost", "windfall", "withdrawn")
    for since, year in enumerate(range(_FIRST, _LAST + 1)):
        law, policies = 1000 * share * (1 - share) ** since, 1000 * faster * (1 - faster) ** since
        have_one = [1000 * (1 - (1 - each) ** (since + 1)) for each in (share, faster)]
        spent += 200 * policies
        found = _aid(run, "thermostat", year)
        assert found["cost"] == pytest.approx(200 * policies)
        assert found["windfall"] == pytest.approx(200 * min(law, policies))
        assert found["more"] == pytest.approx(policies - law) == _more(run, "thermostat", year)
        assert found["more_so_far"] == pytest.approx(have_one[1] - have_one[0])
        assert found["cost_per_more"] == pytest.approx(spent / (have_one[1] - have_one[0]))
        assert _aid(run, None, year) == pytest.approx({key: found[key] for key in for_all})
    # In the last year, those who would buy without the aid are more than those who still buy with it
    assert found["more"] < 0 < found["more_so_far"] and found["windfall"] == pytest.approx(found["cost"])


def test_an_aid_that_goes_down_is_taken_from_those_who_still_buy() -> None:
    run = _run([_purchase("pump", 10, given=400)], {"pump": {"aid": 100}}, _FIRST)
    fewer = _with_aid(0.1, -300)
    found = _aid(run, "pump", _FIRST)
    assert found["cost"] == pytest.approx(1000 * (fewer * 100 - 0.1 * 400))
    assert (found["windfall"], found["withdrawn"]) == pytest.approx((0, 1000 * fewer * 300))
    assert found["more"] == pytest.approx(1000 * (fewer - 0.1))
    assert found["cost_per_more"] == pytest.approx(found["cost"] / found["more"])  # saved for each one less


def test_those_who_ignore_an_aid_still_count_the_tax() -> None:
    barrier = {"name": "Nobody claims it", "share": "ignoring", "ignores": "aid"}
    pump = _purchase("pump", 10, barriers=[barrier])
    pump["values"].append(_value("ignoring", 100, "%", "barrier"))
    run = _run([pump], {"pump": {"yes.aid": 500, "yes.tax": 500}}, _FIRST)
    buy = 1000 * _with_aid(0.1, -500)
    state, buyers = (_aid(run, "pump", _FIRST, payer) for payer in ("state", "buyers"))
    assert (state["cost"], buyers["cost"]) == pytest.approx((500 * buy, 500 * buy))
    assert state["more"] == buyers["more"] == pytest.approx(buy - 100)


def test_what_is_given_to_some_and_taken_from_others_is_never_netted() -> None:
    """An aid of 300 EUR for all becomes 500 EUR for the five lowest tenths, and nothing for the others."""
    run = _run([_purchase("pump", 10, given=300)], {"pump": {"aid": [500] * 5 + [0] * 5}}, _FIRST)
    more, fewer = 500 * _with_aid(0.1, 200), 500 * _with_aid(0.1, -300)
    found = _aid(run, "pump", _FIRST)
    assert (found["windfall"], found["withdrawn"]) == pytest.approx((50 * 200, fewer * 300))
    assert found["cost"] == pytest.approx(500 * more - 300 * 100)
    # Less is paid, for more purchases: the cost of each is below zero
    run = _run([_purchase("pump", 10, given=300)], {"pump": {"aid": 200, "price": 2500}}, _FIRST)
    found = _aid(run, "pump", _FIRST)
    bought = 1000 * _with_aid(0.1, 400)
    assert found["cost_per_more"] == pytest.approx((200 * bought - 300 * 100) / (bought - 100))


def test_a_policy_can_give_euros_where_the_law_gives_a_share_of_the_price() -> None:
    pump = _purchase("pump", 10)
    pump["values"][-1] |= {"value": 10, "unit": "% of the price", "percent_of": "price"}
    run = _run([pump], {"pump": {"aid": {"value": 500, "percent_of": None}}}, _FIRST)
    assert _aid(run, "pump", _FIRST)["cost"] == pytest.approx(1000 * _with_aid(0.1, 200) * 500 - 100 * 300)
    # A number alone could be 100 % or 100 EUR
    for change in (100, {"value": {"no": 100}, "by": "pump"}):
        with pytest.raises(Refusal, match="its new value can be in % or in euros"):
            _run([pump], {"pump": {"aid": change}}, _FIRST).entry


def test_what_an_aid_brought_is_still_counted_once_nobody_can_receive_it() -> None:
    """The aid is for homes with an old roof, and every roof is new after a year."""
    homes = _HOMES.append_column("roof", pa.array(["old"] * 10))
    roof = _purchase("roof", 100, who={"roof": ["old"]})
    roof["options"] = [roof["options"][1] | {"sets": {"roof": "new"}}]
    del roof["start"]
    pump = _purchase("pump", 10, {"value": "aid", "times": "eligible"})
    pump["values"].append(_value("eligible", {"old": 1, "new": 0}, "times") | {"by": "roof"})
    run = _run([pump, roof], {"pump": {"aid": 200}}, _FIRST + 1, homes)
    faster = _with_aid(0.1, 200)
    found = _aid(run, "pump", _FIRST + 1)
    # In the second year, one home out of ten buys a pump, among those that have none
    assert found["cost"] == 0 and found["more"] == pytest.approx(100 * (0.1 - faster))
    assert found["more_so_far"] == pytest.approx(900 * (faster - 0.1))
    assert found["cost_per_more"] == pytest.approx(200 * 1000 * faster / found["more_so_far"])


def test_what_everybody_does_the_first_year_does_not_stop_the_next_ones() -> None:
    """Compulsory works: nobody is left to choose from the second year."""
    roof = _purchase("roof", 40)
    roof["options"][0] = {"id": "thin", "name": "20 cm", "sets": {"roof": "thin"}}
    run = _run([roof], {"roof": {"aid": 100}}, _FIRST + 2)
    first, last = _aid(run, "roof", _FIRST), _aid(run, "roof", _FIRST + 2)
    assert first["more"] == pytest.approx(1000 * (_with_aid(0.4, 100) - 0.4)) == last["more_so_far"]
    assert last["cost"] == last["more"] == 0


def test_an_average_household_only_counts_the_part_of_it_whose_aid_changes() -> None:
    """Each row is an average home, 30 % with oil and 70 % with gas. The aid becomes 3,000 EUR with oil."""
    boilers = {
        "oil": {"share": "oil_homes", "in_the_data": "oil_homes", "burns": []},
        "pump": {"share": "pump_homes", "in_the_data": "pump_homes", "burns": []},
        "gas": {"burns": []},
    }
    who = {"boiler": ["oil", "gas"]}
    pump = _purchase("pump", 10, who=who, owned={"column": "boiler", "states": boilers})
    del pump["start"]
    pump["options"][1]["sets"] = {"boiler": "pump"}
    pump["values"] += [_value("oil_homes", 30, "%", "owned"), _value("pump_homes", 0, "%", "owned")]
    aid = next(one for one in pump["values"] if one["name"] == "aid")
    with_oil, with_gas = 300, 700
    # (aid with oil, aid with gas), under the law. A pump is bought by 100 homes out of 1,000
    for law, by_law in (((0, 0), (0.1, 0.1)), ((0, 1000), _same_mean(0.1, 0.3, 1000))):
        aid |= {"value": {"oil": law[0], "gas": law[1]}, "by": "boiler"}
        run = _run([pump], {"pump": {"aid": {"oil": 3000, "gas": 0}}}, _FIRST)
        found = _aid(run, "pump", _FIRST)
        oil, gas = _with_aid(by_law[0], 3000), _with_aid(by_law[1], -law[1])
        assert found["cost"] == pytest.approx(with_oil * oil * 3000 - with_gas * by_law[1] * law[1])
        assert found["windfall"] == pytest.approx(with_oil * by_law[0] * 3000)
        assert found["withdrawn"] == pytest.approx(with_gas * gas * law[1])


def _same_mean(mean: float, part: float, amount: float) -> tuple[float, float]:
    """Return the shares of a ``part`` without an aid and of the others with it, from their mean."""
    low, high = 0.0, mean
    for _ in range(100):
        without = (low + high) / 2
        found = part * without + (1 - part) * _with_aid(without, amount)
        low, high = (without, high) if found < mean else (low, without)
    return without, _with_aid(without, amount)


def test_a_larger_aid_that_another_purchase_opens_is_in_the_cost_and_the_answer_says_so() -> None:
    """The aid for a pump is 100 EUR, or 400 EUR with a new roof: no policy changes it. One helps roofs."""
    pump = _purchase("pump", 20, given=100)
    aid = next(one for one in pump["values"] if one["name"] == "aid")
    aid |= {"value": {"no": 100, "yes": 400}, "by": "roof"}
    roof = _purchase("roof", 10)
    run = _run([roof, pump], {"roof": {"aid": 1000}}, _FIRST)
    found = _aid(run, "pump", _FIRST)
    assert found["cost"] > 0 == found["windfall"] == found["withdrawn"]
    assert _says_what_is_not_counted(run)


def _says_what_is_not_counted(run: InvestmentRun) -> bool:
    said = "ouvre une aide plus forte pour un achat suivant, cette aide plus forte n'est que dans le coût"
    return any(said in text.fr for text in assumptions_of(run.decisions, run.changes))


def test_the_answer_says_that_an_opened_aid_is_not_counted_only_when_an_aid_depends_on_a_purchase() -> None:
    two = [_purchase("roof", 10), _purchase("pump", 20, given=100)]
    assert not _says_what_is_not_counted(_run(two, {"roof": {"aid": 1000}}, _FIRST))
    # The rule that depends on the roof can be that of the policy
    by_roof = {"value": {"no": 100, "yes": 400}, "by": "roof"}
    assert _says_what_is_not_counted(_run(two, {"pump": {"aid": by_roof}}, _FIRST))
    # And one purchase can be made in stages: works in part, then in full with a larger aid
    works = _purchase("works", 10, given=100)
    works["options"].append({"id": "part", "name": "Part", "share": "share", "price": "price", "aid": "less"})
    works["options"][-1]["sets"] = {"works": "part"}
    works["who"] = {"works": ["no", "part"]}
    works["values"].append(_value("less", 0))
    assert not _says_what_is_not_counted(_run([works], {"works": {"less": 300}}, _FIRST))
    next(one for one in works["values"] if one["name"] == "aid").update(
        value={"no": 100, "part": 400}, by="works"
    )
    assert _says_what_is_not_counted(_run([works], {"works": {"less": 300}}, _FIRST))


def test_an_aid_for_one_purchase_brings_the_next_one() -> None:
    """Those who have a new roof can buy a heat pump, with an aid of 500 EUR that no policy changes."""
    pump = _purchase("pump", 20, given=500, who={"roof": ["yes"], "pump": ["no"]})
    run = _run([_purchase("roof", 10), pump], {"roof": {"aid": 1000}}, _FIRST + 1)
    faster = _with_aid(0.1, 1000)
    # In a year, one roof out of five is followed by a pump. The next year, one of the four others too
    more = [200 * (faster - 0.1)]
    more.append(200 * (0.8 * (faster - 0.1) + faster * (1 - faster) - 0.09))
    for year, pumps in zip((_FIRST, _FIRST + 1), more, strict=True):
        assert _more(run, "pump", year) == pytest.approx(pumps)
        of_pumps = _aid(run, "pump", year)
        assert of_pumps == pytest.approx({"cost": 500 * pumps, "windfall": 0, "withdrawn": 0})
        assert _aid(run, None, year)["cost"] == pytest.approx(500 * pumps + _aid(run, "roof", year)["cost"])


def test_each_payer_has_its_own_line_and_households_count_the_sum() -> None:
    """The State pays up to 1,200 EUR in all, less the premium of energy suppliers."""
    ceiling = {"value": "most", "minus": "premium"}
    paid = [
        {"paid_by": "state", "amount": {"value": "aid", "at_most": ceiling}},
        {"paid_by": "energy_suppliers", "amount": "premium"},
    ]
    purchase = _purchase("pump", 10, paid, given=500)
    purchase["values"] += [_value("premium", 300), _value("most", 1200)]
    # 500 and 300, then 900 and 300 EUR. A policy on the suppliers alone, above the ceiling: 0 and 1,500 EUR
    for changes, state, suppliers in (({"aid": 2000}, 900, 300), ({"premium": 1500}, 0, 1500)):
        run = _run([purchase], {"pump": changes}, _FIRST)
        bought = 1000 * _with_aid(0.1, state + suppliers - 800)
        for payer, before, after in (("state", 500, state), ("energy_suppliers", 300, suppliers)):
            found = _aid(run, "pump", _FIRST, payer)
            assert found["cost"] == pytest.approx(bought * after - 100 * before)
            assert found["windfall"] == pytest.approx(100 * max(after - before, 0))
            assert found["withdrawn"] == pytest.approx(100 * max(before - after, 0))
            assert ("cost_per_more" in found) == (after != before)  # only for a payer whose aid changes
        ((_, total),) = run._central[_FIRST, 0].added.items()
        assert total.cost["state"] == pytest.approx(bought * state - 100 * 500)


def test_the_range_of_the_cost_per_purchase_has_no_end_when_nobody_buys_more() -> None:
    nobody = {"name": "none", "label": "Nobody reacts", "source": "Made up", "set": {"reaction": 0}}
    run = _run([_purchase("pump", 10, variants=[nobody])], {"pump": {"aid": 1000}}, _FIRST)
    rows = run.entry["value"]["aid"]
    found = next(row for row in rows if row["decision"])
    more = 1000 * (_with_aid(0.1, 1000) - 0.1)
    each = (100 + more) * 1000 / more
    assert found["more"] == pytest.approx([more, 0, more])
    assert found["cost_per_more"][:2] == pytest.approx([each, each]) and found["cost_per_more"][2] is None


def test_what_households_already_have_is_not_followed_as_if_they_had_bought_it() -> None:
    homes = _HOMES.append_column("pump", pa.array(["yes"] + ["no"] * 9))
    decision = read_decision(_purchase("pump", 10))
    with pytest.raises(Refusal, match="Say in 'shown' which shares of households to follow"):
        InvestmentRun((decision,), homes, (), range(_FIRST, _FIRST + 1))


def test_who_receives_an_aid_and_from_whom() -> None:
    """The State helps the lower half, and one buyer in two has a right to it. Suppliers help everybody."""
    decision = _purchase("thermostat", 10, aid=[
        {"paid_by": "state", "amount": "aid", "share": "with_a_right"},
        {"paid_by": "energy_suppliers", "amount": "premium"},
    ])  # fmt: skip
    decision["values"] += [_value("premium", 100), _value("with_a_right", 50, "%", "owned")]
    run = _run([decision], {"thermostat": {"aid": [1000] * 5 + [0] * 5}}, last=_FIRST)
    received = {name: values.tolist() for name, values in run.aid_received().items()}
    # Nobody knows who has the right: each buyer of the lower half counts on 500 EUR more
    bought = [_with_aid(0.1, 500)] * 5 + [0.1] * 5
    assert received["aided_state"] == pytest.approx([chance / 2 for chance in bought[:5]] + [0] * 5)
    assert received["aid_state"] == pytest.approx([500 * chance for chance in bought[:5]] + [0] * 5)
    assert received["aid_state_by_law"] == received["aided_state_by_law"] == [0] * 10
    assert received["aided_energy_suppliers"] == pytest.approx(bought)
    assert received["aid_energy_suppliers_by_law"] == pytest.approx([10] * 10)
    # 100 households in each tenth
    cost = 100 * sum(received["aid_state"])
    assert _aid(run, None, _FIRST)["cost"] == pytest.approx(cost)
