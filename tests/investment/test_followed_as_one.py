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


def _run(houses: pa.Table, *decisions: dict[str, Any], **changes: dict[str, Any]) -> InvestmentRun:
    tax = CarbonTaxParameters(dict.fromkeys(_YEARS, 100.0), covered_categories=("natural_gas",))
    return InvestmentRun(tuple(map(read_decision, decisions)), houses, (tax,), _YEARS, changes=changes)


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


def test_nor_does_a_limit_that_a_policy_sets_and_moves(houses: pa.Table) -> None:
    """An aid for those who burn little: up to 2,000 kWh the first year, then up to 1,000."""
    limit = {"value": {str(year): 2000 if year == _YEARS[0] else 1000 for year in _YEARS}, "by": "year"}
    aid = {"amount": 300, "who": {"energy_natural_gas": {"at_most": limit}}}
    received = _run(houses, _purchase("pump", 10), pump={"yes.aid": aid}).aid_received()["aid_state"]
    gas = houses["energy_natural_gas"].to_numpy()
    for of_year, most in zip(received.reshape(len(_YEARS), -1), (2000, 1000, 1000), strict=False):
        assert ((of_year > 0) == (gas <= most)).all()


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
