# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What an aid costs, for whom, and what it brings. Expected values are found by hand, for 1,000 houses."""

from __future__ import annotations

from math import exp
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pytest

from reformlab.investment import InvestmentRun, read_decision
from reformlab.templates.current_law import current_law
from reformlab.text import Refusal

_HOMES = pa.table({"income": [10_000.0 * i for i in range(1, 11)], "household_weight": [100.0] * 10})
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


def _run(decisions: list[dict[str, Any]], changes: dict[str, Any], last: int = _LAST) -> InvestmentRun:
    years = range(_FIRST, last + 1)
    read = tuple(read_decision(decision) for decision in decisions)
    return InvestmentRun(read, _HOMES, (current_law(years, 44.6),), years, changes=changes)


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
        assert _aid(run, None, year) == pytest.approx({key: found[key] for key in ("cost", "windfall")})
    # In the last year, those who would buy without the aid are more than those who still buy with it
    assert found["more"] < 0 < found["more_so_far"] and found["windfall"] == pytest.approx(found["cost"])


def test_an_aid_that_goes_down_is_taken_from_those_who_still_buy() -> None:
    run = _run([_purchase("pump", 10, given=400)], {"pump": {"aid": 100}}, _FIRST)
    fewer = _with_aid(0.1, -300)
    found = _aid(run, "pump", _FIRST)
    assert found["cost"] == pytest.approx(1000 * (fewer * 100 - 0.1 * 400))
    assert found["windfall"] == pytest.approx(1000 * fewer * -300)
    assert found["more"] == pytest.approx(1000 * (fewer - 0.1))
    assert found["cost_per_more"] == pytest.approx(found["cost"] / found["more"])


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
        assert of_pumps == pytest.approx({"cost": 500 * pumps, "windfall": 0})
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
            assert found["windfall"] == pytest.approx(100 * (after - before))
        assert run._central.cost(_FIRST) == pytest.approx(bought * state - 100 * 500)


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
