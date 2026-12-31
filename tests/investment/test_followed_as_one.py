# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Households that decisions cannot tell apart are followed as one: what this must never change."""

from __future__ import annotations

from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pytest

from reformlab.investment import InvestmentRun, read_decision
from reformlab.templates.schema import CarbonTaxParameters
from tests.investment.test_aid import _purchase, _value, _with_aid

_YEARS = range(2026, 2031)
_LIMIT = 2000.0


@pytest.fixture(scope="module")
def houses() -> pa.Table:
    """1,000 houses, with an amount of gas of their own. Many are just under or just over the limit."""
    drawn = np.random.default_rng(1)
    gas = np.concatenate([drawn.uniform(1900, 2100, 500), drawn.uniform(500, 9000, 500)])
    return pa.table(
        {
            "household_id": np.arange(1000),
            "income": drawn.permutation(np.linspace(10_000, 90_000, 1000)),
            "household_weight": drawn.uniform(50, 150, 1000),
            "energy_natural_gas": gas,
            "insulated": np.tile([0.0, 1.0], 500),
        }
    )


def _run(
    houses: pa.Table, *decisions: dict[str, Any], years: range = _YEARS, **changes: dict[str, Any]
) -> InvestmentRun:
    rates = {year: 100.0 + 10 * (year - years[0]) for year in range(years[0], years[-1] + 1)}
    tax = CarbonTaxParameters(rates, covered_categories=("natural_gas",))
    return InvestmentRun(tuple(map(read_decision, decisions)), houses, (tax,), years, changes=changes)


def test_a_limit_on_an_energy_never_cuts_households_followed_as_one(houses: pa.Table) -> None:
    """1,960 and 2,040 kWh both round to 2,000: one is under the limit, the other is not."""
    under = houses["energy_natural_gas"].to_numpy() <= _LIMIT
    pump = _purchase("pump", 10)
    values = [*pump["values"], _value("limit", _LIMIT, "kWh", "barrier")]
    asked = pump | {"values": values, "who": pump["who"] | {"energy_natural_gas": {"at_most": "limit"}}}
    run = _run(houses, asked)
    rows = run.choices().filter((pc.field("option") == "yes") & (pc.field("year") == _YEARS[0]))
    ours = [row["before"] * row["weight"] for row in rows.to_pylist() if row["group"]]
    weight = houses["household_weight"].to_numpy()
    assert ours == pytest.approx(0.1 * np.bincount(run._tenths, weight * under, 11)[1:])


def test_what_each_household_can_expect_to_own_year_after_year(houses: pa.Table) -> None:
    """One house in ten without a pump buys one each year, more with an aid. Others are not insulated."""
    pump = _purchase("pump", 10)
    pump["who"] |= {"insulated": [1]}
    owned = _run(houses, pump, pump={"aid": 300}).owned()
    assert [*owned] == ["own_pump_yes", "own_pump_yes_by_law"]
    insulated = houses["insulated"].to_numpy() == 1
    for column, rate in zip(owned.values(), (_with_aid(0.1, 300), 0.1), strict=True):
        for year, of_all in enumerate(column.reshape(len(_YEARS), -1)):  # bought in a year, owned the next
            assert of_all[insulated] == pytest.approx(1 - (1 - rate) ** year)
            assert not of_all[~insulated].any()


def test_the_results_of_one_year_in_five_are_those_of_a_run_with_every_year(houses: pa.Table) -> None:
    """Households choose every year, with the tax of that year, even when the results leave this year out."""
    pump = _purchase("pump", 10)
    all_years = range(2026, 2037)
    every, some = (_run(houses, pump, years=all_years[::step], pump={"aid": 300}) for step in (1, 5))
    kept = [year for year in every.years if year in some.years]
    assert kept == [2026, 2031, 2036]
    for name, column in every.owned().items():
        by_year = column.reshape(len(every.years), -1)[::5]
        assert some.owned()[name].reshape(3, -1) == pytest.approx(by_year, rel=1e-12)
    chosen = every.choices()
    assert some.choices().equals(chosen.filter(pc.is_in(chosen["year"], pa.array(kept))))
    ours, theirs = some.entry["value"], every.entry["value"]
    assert ours["equipment"] == {year: theirs["equipment"][year] for year in ("2026", "2031", "2036")}
    # What the aid cost and brought since the first year counts the years left out
    assert ours["aid"] == [row for row in theirs["aid"] if row["year"] in kept]
    last = ours["aid"][-1]
    each_year = [row["more"][0] for row in theirs["aid"] if row["decision"] == last["decision"]]
    assert len(each_year) == 11 and last["more_so_far"][0] == pytest.approx(sum(each_year))


def test_a_household_that_stands_for_nobody_changes_nothing(houses: pa.Table) -> None:
    """Only Python code can give a weight of 0. The choice counts a bill, so the gas of each household."""
    weight = houses["household_weight"].to_numpy() * (np.arange(1000) % 7 > 0)
    houses = houses.set_column(houses.column_names.index("household_weight"), "household_weight", [weight])
    bill = {"prices": {"energy_natural_gas": "gas_price"}, "interest": "interest", "years": "life"}
    pump = _purchase("pump", 10, **bill)
    pump["values"] += [_value("gas_price", 1), _value("gas_left", 0, "kWh")]
    pump["values"] += [_value("interest", 5, "%"), _value("life", 15, "years")]
    pump["options"][1]["energy"] = {"energy_natural_gas": "gas_left"}
    tables = houses, houses.filter(pa.array(weight > 0))
    with_them, without = (_run(table, pump, pump={"aid": 300}).entry["value"]["aid"] for table in tables)
    assert with_them[0]["cost"][0] > 0
    for ours, theirs in zip(with_them, without, strict=True):
        assert ours["cost"] == pytest.approx(theirs["cost"], rel=1e-9)


def test_decisions_that_do_not_touch_each_other_give_the_same_together_and_alone(houses: pa.Table) -> None:
    varied = {"variants": [{"name": "keen", "label": "Keener", "source": "Made up", "set": {"reaction": -4}}]}
    pump, roof = _purchase("pump", 10, **varied), _purchase("roof", 20, **varied)
    aids: dict[str, dict[str, Any]] = {"pump": {"aid": 200}, "roof": {"aid": 500}}
    both = _run(houses, pump, roof, **aids)
    assert len(both._apart) == 2
    entry = both.entry["value"]
    for one in (pump, roof):
        name = one["id"]
        alone = _run(houses, one, **{name: aids[name]})
        assert both.choices().filter(pc.field("decision") == name).equals(alone.choices())
        expected = alone.entry["value"]
        for year in map(str, _YEARS):
            owned = expected["equipment"][year]
            assert owned and entry["equipment"][year].items() >= owned.items()
        ours, theirs = ([row for row in of["aid"] if row["decision"] == name] for of in (entry, expected))
        assert ours == theirs


def test_a_decision_is_followed_with_the_one_that_changes_what_it_reads(houses: pa.Table) -> None:
    """Only those who have a new roof can buy a pump: apart, nobody would have one."""
    roof, pump = _purchase("roof", 20), _purchase("pump", 10)
    run = _run(houses, roof, pump | {"who": pump["who"] | {"roof": ["yes"]}})
    assert len(run._apart) == 1


def test_an_option_can_write_in_a_column_of_numbers(houses: pa.Table) -> None:
    """1 is what the population says of an insulated house. Half of them are at first."""
    insulate = _purchase("work", 10) | {"who": {"insulated": [0]}, "start": {}}
    insulate["options"][1]["sets"] = {"insulated": "1"}
    insulate["shown"] = {"insulated": {"name": "Insulated", "who": {"insulated": [1]}}}
    equipment = _run(houses, insulate).entry["value"]["equipment"]
    weight = houses["household_weight"].to_numpy()
    at_first = float(np.average(houses["insulated"].to_numpy(), weights=weight))
    found = [equipment[str(year)]["insulated"]["current_law"] for year in _YEARS]
    assert found == pytest.approx([1 - (1 - at_first) * 0.9**n for n in range(5)])
