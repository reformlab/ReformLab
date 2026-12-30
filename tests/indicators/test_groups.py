# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Results by group: sums that can be put together, and the effects read from them."""

from __future__ import annotations

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pytest

from reformlab.data.weights import household_tenths
from reformlab.indicators import budget, effects, group_columns, group_households
from reformlab.indicators.groups import put_together
from reformlab.orchestrator.panel import describe_households

_COUNT = 400


def _population() -> pa.Table:
    rng = np.random.default_rng(3)
    return pa.table(
        {
            "household_id": np.arange(_COUNT),
            "household_weight": rng.uniform(0.5, 9.0, _COUNT),
            "income": rng.lognormal(10, 0.5, _COUNT),
            "consumption_units": rng.choice([1.0, 1.5, 1.8, 2.1], _COUNT),
            "tenure": pa.array(rng.choice(["owner", "tenant", ""], _COUNT)),
            "cars": pa.array([None if i % 50 == 0 else i % 3 for i in range(_COUNT)]),
            "persons": rng.integers(1, 6, _COUNT),
        }
    )


def _panel(population: pa.Table) -> pa.Table:
    """Two years of a tax of 1% of the income of the first year, then 3%, given back equally."""
    tables = []
    for year, rate in ((2026, 0.01), (2027, 0.03)):
        income, weights = (np.asarray(population[name]) for name in ("income", "household_weight"))
        tax = rate * income
        back = np.full(_COUNT, float(tax @ weights / weights.sum()))
        tables.append(
            pa.table(
                {
                    "household_id": population["household_id"],
                    "income": income,
                    "carbon_tax": tax,
                    "redistribution": back,
                    "disposable_income": income - tax + back,
                    "year": [year] * _COUNT,
                }
            )
        )
    return describe_households(pa.concat_tables(tables), population)[0]


_POPULATION = _population()
_PANEL = _panel(_POPULATION)


def _equal(first: pa.Table, second: pa.Table) -> None:
    assert first.column_names == second.column_names
    for name in first.column_names:
        assert second[name].to_pylist() == pytest.approx(first[name].to_pylist(), abs=1e-6), name


def test_groups_put_together_are_those_computed_at_once() -> None:
    fine = group_households(_PANEL, ["tenure", "cars", "persons"])
    assert fine.num_rows > 400
    _equal(group_households(_PANEL, ["cars"]), put_together(fine, "year", "decile", "cars"))
    _equal(effects(group_households(_PANEL)), effects(fine))
    _equal(effects(group_households(_PANEL, ["tenure"]), "tenure"), effects(fine, "tenure"))
    _equal(budget(_PANEL).table, budget(fine).table)


def test_effects_are_those_of_a_direct_calculation() -> None:
    by_tenth = effects(group_households(_PANEL)).to_pylist()
    rows = _PANEL.filter(pc.equal(_PANEL["year"], 2027))
    weights, before, after = (
        np.asarray(rows[name]) for name in ("household_weight", "income", "disposable_income")
    )
    tenths = household_tenths(rows)
    for tenth in range(11):
        chosen = np.where((tenths == tenth) | (tenth == 0), weights, 0.0)
        found = next(row for row in by_tenth if (row["year"], row["decile"]) == (2027, tenth))
        assert found["mean_income"] == pytest.approx(before @ chosen / chosen.sum())
        assert found["mean_effect"] == pytest.approx(
            (after - before) @ chosen / chosen.sum(), abs=1e-6
        )
        assert found["households"] == round(chosen.sum())
        assert found["winners"] == round(chosen[after > before].sum())
        assert found["losers"] == round(chosen[after < before].sum())
        for who, mean in ((after > before, "mean_gain"), (after < before, "mean_loss")):
            count = chosen[who].sum()
            expected = abs(after - before)[who] @ chosen[who] / count if count else None
            assert found[mean] == (expected and pytest.approx(expected))


def test_households_without_a_value_make_their_own_group() -> None:
    by_cars = effects(group_households(_PANEL, ["cars"]), "cars")
    assert by_cars["cars"].to_pylist() == [0, 1, 2, None] * 2
    assert sum(by_cars["households"].to_pylist()[:4]) == pytest.approx(
        pc.sum(_POPULATION["household_weight"]).as_py(), abs=2
    )


def test_a_household_that_stands_for_nobody_is_left_out() -> None:
    weights = np.asarray(_POPULATION["household_weight"]).copy()
    weights[np.asarray(_POPULATION["persons"]) == 5] = 0.0
    population = _POPULATION.set_column(1, "household_weight", pa.array(weights))
    groups = group_households(_panel(population), ["persons"])
    assert set(groups["persons"].to_pylist()) == {1, 2, 3, 4}


def test_less_than_a_cent_is_neither_a_gain_nor_a_loss() -> None:
    panel = pa.table(
        {
            "year": [2026] * 3,
            "income": [10_000.0, 20_000.0, 30_000.0],
            "disposable_income": [10_000.000001, 19_999.0, 30_001.0],
        }
    )
    groups = group_households(panel)
    assert [pc.sum(groups[name]).as_py() for name in ("households", "winners", "losers")] == [3, 1, 1]


def test_only_what_describes_households_makes_groups() -> None:
    assert group_columns(_PANEL.schema) == ["tenure", "cars", "persons"]
    with pytest.raises(ValueError, match="cannot be grouped by carbon_tax"):
        group_households(_PANEL, ["carbon_tax"])
    street = pa.array([f"street {i % 51}" for i in range(_PANEL.num_rows)])
    with pytest.raises(ValueError, match="more than 50"):
        group_households(_PANEL.append_column("street", street), ["street"])


def test_without_an_income_there_is_no_effect() -> None:
    with pytest.raises(ValueError, match="no disposable_income"):
        group_households(_PANEL.drop_columns(["disposable_income"]))
    some = pc.if_else(pc.equal(_PANEL["persons"], 1), None, _PANEL["income"])
    with pytest.raises(ValueError, match="no income"):
        group_households(_PANEL.set_column(1, "income", some))
