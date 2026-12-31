# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Households that decisions cannot tell apart are followed as one: what this must never change."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pytest

from reformlab.interfaces.api import load_population
from reformlab.investment import InvestmentRun, load_decisions, read_decision
from reformlab.investment.situations import about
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
    weight = houses["household_weight"].to_numpy()
    assert _pumps(run) == pytest.approx(0.1 * np.bincount(run._tenths, weight * under, 11)[1:])


def _pumps(run: InvestmentRun) -> list[float]:
    """How many buy a pump in the first year under the law, by tenth."""
    asked = (pc.field("decision") == "pump") & (pc.field("option") == "yes") & (pc.field("year") == _YEARS[0])
    rows = run.choices().filter(asked).to_pylist()
    return [row["before"] * row["weight"] for row in rows if row["group"]]


def test_nor_does_a_limit_that_an_earlier_choice_moves(houses: pa.Table) -> None:
    """Half have a new roof after the first choice: the limit is then 2,000 kWh instead of 1,000."""
    roof, pump = _purchase("roof", 50), _purchase("pump", 10)
    pump["who"] |= {"energy_natural_gas": {"at_most": "limit"}}
    by_roof = {"value": {"no": 1000, "yes": 2000}, "by": "roof"}
    pump["values"].append(_value("limit", 0, "kWh", "barrier") | by_roof)
    run = _run(houses, roof, pump)
    gas, weight = houses["energy_natural_gas"].to_numpy(), houses["household_weight"].to_numpy()
    chance = 0.1 * (0.5 * (gas <= 1000) + 0.5 * (gas <= _LIMIT))
    assert _pumps(run) == pytest.approx(np.bincount(run._tenths, weight * chance, 11)[1:])


def _saves_gas(work: dict[str, Any], kept: float, into: str = "energy_natural_gas") -> dict[str, Any]:
    """The same work, after which a house burns a part of its gas, or as much of another energy."""
    work["values"] += [_value("kept", kept, "times"), _value("interest", 0, "%"), _value("life", 1, "years")]
    work["options"][1]["energy"] = {into: {"column": "energy_natural_gas", "times": "kept"}}
    return work | {"interest": "interest", "years": "life"}


@pytest.mark.parametrize("energy", ["energy_natural_gas", "energy_electricity"])
def test_nor_does_a_limit_on_an_energy_that_an_earlier_choice_changes(houses: pa.Table, energy: str) -> None:
    """A new roof divides the gas of 6,000 houses by two, or adds as much electricity: some are then under
    1,000 kWh. 1,960 and 2,040 kWh of gas are again on each side."""
    roof, pump = _saves_gas(_purchase("roof", 50), 0.5, energy), _purchase("pump", 10)
    houses = houses.append_column("energy_electricity", pa.array(np.full(1000, 5000.0)))
    pump["who"] |= {energy: {"at_most": "limit"}}
    pump["values"].append(_value("limit", 1000, "kWh", "barrier"))
    run = _run(houses, roof, pump)
    gas, weight = houses["energy_natural_gas"].to_numpy(), houses["household_weight"].to_numpy()
    before = gas if energy == "energy_natural_gas" else np.full(1000, 5000.0)
    chance = 0.1 * (0.5 * (before <= 1000) + 0.5 * (gas / 2 <= 1000))
    assert _pumps(run) == pytest.approx(np.bincount(run._tenths, weight * chance, 11)[1:])


def test_nor_does_a_limit_cut_what_one_household_may_burn(houses: pa.Table) -> None:
    """One in five saves 30 % of its gas, and can again the next year: the mean of all it may burn is not
    what one burns. 100 houses burn 2,000 kWh, so exactly the limit after a first saving."""
    save, pump = _saves_gas(_purchase("save", 20), 0.7), _purchase("pump", 10)
    del save["start"], save["options"][1]["sets"]
    pump["who"] |= {"energy_natural_gas": {"at_most": "limit"}}
    pump["values"].append(_value("limit", 1400, "kWh", "barrier"))
    gas = np.where(np.arange(1000) < 100, _LIMIT, houses["energy_natural_gas"].to_numpy())
    houses = houses.set_column(houses.column_names.index("energy_natural_gas"), "energy_natural_gas", [gas])
    run = _run(houses, save | {"who": {}}, pump)
    without = np.zeros((len(_YEARS), 1000))  # chance to have no pump, by number of savings made
    without[0] = 1
    for _ in _YEARS[1:]:
        without = 0.8 * without + 0.2 * np.vstack([np.zeros(1000), without[:-1]])
        without *= 1 - 0.1 * (gas * 0.7 ** np.arange(len(without))[:, None] <= 1400)
    owned = run.owned()["own_pump_yes_by_law"].reshape(len(_YEARS), -1)
    assert owned[-1] == pytest.approx(1 - without.sum(axis=0), rel=1e-9)


def test_each_one_counts_the_bill_of_what_it_burns_not_of_a_mean(houses: pa.Table) -> None:
    """One house in five saves 30 % of its gas, and can again the next year. A pump then stops a bill of
    0.50 EUR for each kWh: 1,000 EUR for those who saved nothing, 700 after a first saving."""
    save, pump = _saves_gas(_purchase("save", 20), 0.7), _saves_gas(_purchase("pump", 10), 0)
    del save["start"], save["options"][1]["sets"]
    pump["values"].append(_value("unit", 0.5))
    gas = np.full(1000, 2000.0)
    houses = houses.set_column(houses.column_names.index("energy_natural_gas"), "energy_natural_gas", [gas])
    run = _run(houses, save | {"who": {}}, pump | {"prices": {"energy_natural_gas": "unit"}})

    odds = np.exp(2 * 1000 * 0.7 ** np.arange(len(_YEARS)) / 1000)  # 2 more in logs for 1,000 EUR less
    without, constant = np.eye(len(_YEARS))[0], 0.0  # chance to have no pump, by number of savings made
    for year in _YEARS[:-1]:  # what they own is counted on 1 January
        without = 0.8 * without + 0.2 * np.array([0, *without[:-1]])
        if year == _YEARS[0]:  # one house in ten buys a pump the first year
            low, high = 0.0, 1.0
            for _ in range(60):
                constant = (low + high) / 2
                many = without @ (constant * odds / (1 + constant * odds)) > 0.1
                low, high = (low, constant) if many else (constant, high)
        without /= 1 + constant * odds
    owned = run.owned()["own_pump_yes_by_law"].reshape(len(_YEARS), -1)
    assert owned[-1] == pytest.approx(1 - without.sum(), rel=1e-9)


def test_what_a_roof_saves_is_still_saved_after_the_next_boiler() -> None:
    """Average homes that change their heating over the years. All have a new roof after the first one."""
    folder = Path(__file__).parents[2] / "data" / "populations" / "fr-deciles-2017"
    homes = load_population(folder / "data.csv").tables["default"]
    (heating,) = (dict(one.written) for one in load_decisions(folder) if one.id == "heating")
    roof, years = _saves_gas(_purchase("roof", 100), 0.7), range(2026, 2041)
    alone, both = (_run(homes, *decisions, years=years) for decisions in ([heating], [heating, roof]))
    without, with_it = (
        np.array([run._scale(run._central, "law", year)["energy_natural_gas"] for year in years])
        for run in (alone, both)
    )
    assert without[-1].max() < 0.8 and with_it[0] == pytest.approx(without[0])
    assert with_it[1:] == pytest.approx(0.7 * without[1:])


def test_a_home_that_saves_down_to_a_limit_is_not_over_it() -> None:
    limits = np.arange(1, 100_000) / 10
    for times, of in ((0.7, 0.7), (0.9, 0.9), (0.1, 0.3)):
        burnt = limits / times * of
        assert (burnt / of * times != limits).any()
        np.testing.assert_array_equal(about(burnt / of * times, 12), limits)


@pytest.mark.parametrize("seed", range(12))
def test_limits_are_those_of_each_household_followed_alone(
    houses: pa.Table, seed: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Up to three purchases at random. Each can save gas; a limit can hold for those who buy, for an option
    or for those who ignore the aid; it can depend on an earlier purchase, and a policy can move it."""
    drawn = np.random.default_rng(seed)
    decisions, changes = [], {}
    for i, name in enumerate(["roof", "pump", "windows"][: drawn.integers(2, 4)]):
        one = _purchase(name, int(drawn.choice([10, 30])))
        if drawn.random() < 0.6 or not i:
            one = _saves_gas(one, float(drawn.choice([0.45, 0.7, 0.9])))
        first, other = (float(limit) for limit in drawn.choice([900, 1400, 2000, 2800], 2, replace=False))
        limit = _value("limit", first, "kWh", "barrier")
        if i and drawn.random() < 0.5:
            limit |= {"value": {"no": first, "yes": other}, "by": decisions[-1]["id"]}
        one["values"].append(limit)
        under = {"energy_natural_gas": {"at_most": "limit"}}
        where = drawn.choice(["who", "option", "barrier"])
        if where == "who":
            one["who"] |= under
        elif where == "option":
            more = {"id": "more", "name": "more", "only_if": under, "share": "few"}
            one["options"].append(one["options"][1] | more)
            one["values"].append(_value("few", 1, "%", "chosen"))
        else:
            one["barriers"] = [{"name": "Not informed", "who": under, "share": "unaware", "ignores": "aid"}]
            one["values"].append(_value("unaware", 40, "%", "barrier"))
        decisions.append(one)
        changes[name] = {"aid": 300} | ({} if drawn.random() < 0.5 else {"limit": other})
    run = _run(houses, *decisions, **changes)
    ours, owned = run.choices(), run.owned()

    monkeypatch.setattr("reformlab.investment.run._about", lambda burnt: burnt)
    alone = _run(houses, *decisions, **changes)
    theirs = alone.choices()
    for name in ("before", "after", "more", "weight"):
        assert ours[name].to_numpy() == pytest.approx(theirs[name].to_numpy(), rel=1e-9, abs=1e-9)
    for name, of_all in alone.owned().items():
        assert owned[name] == pytest.approx(of_all, rel=1e-9, abs=1e-9)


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
