# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A weighted panel must give the same results as the panel with its rows repeated."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pyarrow as pa
import pytest

from reformlab.data.weights import (
    CONSUMPTION_UNITS,
    TAX_PARTS,
    WEIGHT_COLUMN,
    aggregate_field,
    household_tenths,
    household_weights,
    unit_of,
    weighted_deciles,
    weighted_median,
)
from reformlab.indicators import budget, statistics_by_group, winners_and_losers
from reformlab.orchestrator.steps import add_up
from reformlab.templates.carbon_tax import simulate_household_carbon_tax
from reformlab.templates.portfolios.portfolio import PolicyPortfolio
from reformlab.templates.portfolios.store import PolicySetStore
from reformlab.templates.schema import (
    CarbonTaxParameters,
    EnergyVoucherParameters,
    PolicyConfig,
    PolicyParameters,
)

_RNG = np.random.default_rng(7)
_COPIES = _RNG.integers(1, 6, size=60)


def _population(repeat: bool) -> pa.Table:
    """Sixty households, with integer weights or with each row repeated that often."""
    rng = np.random.default_rng(11)
    income = rng.permutation(np.linspace(9_000, 90_000, 60))
    emissions = rng.uniform(0.5, 8.0, size=60)
    region = np.array(["11", "24", "84"])[np.arange(60) % 3]
    index = np.repeat(np.arange(60), _COPIES) if repeat else np.arange(60)
    return pa.table(
        {
            "household_id": np.arange(len(index)),
            "income": income[index],
            "carbon_emissions": emissions[index],
            "region_code": region[index],
            WEIGHT_COLUMN: np.ones(len(index)) if repeat else _COPIES.astype(float),
        }
    )


def _panel(repeat: bool, rate: float, redistribution: str) -> pa.Table:
    population = _population(repeat)
    by_tenth = {f"decile_{d}": 2.0 - d / 10 for d in range(1, 11)}
    policy = CarbonTaxParameters(
        rate_schedule={2026: rate},
        covered_categories=("transport_fuel", "heating_fuel", "natural_gas"),
        thresholds=({"name": "progressive_rate_multipliers"} | by_tenth,),
        redistribution_type=redistribution,
        income_weights=by_tenth if redistribution == "progressive_dividend" else {},
    )
    households, _ = simulate_household_carbon_tax(population, policy, 2026)
    households = households.append_column("region_code", population.column("region_code"))
    return households.append_column("year", pa.array([2026] * households.num_rows))


@pytest.mark.parametrize("redistribution", ["", "lump_sum", "progressive_dividend"])
def test_weights_and_repeated_rows_agree(redistribution: str) -> None:
    """The panel with repeated rows has no weight at all."""
    weighted, repeated = (_panel(r, 100.0, redistribution) for r in (False, True))
    before, before_repeated = (_panel(r, 0.0, "") for r in (False, True))
    repeated, before_repeated = (p.drop_columns([WEIGHT_COLUMN]) for p in (repeated, before_repeated))

    for one, other in (
        (budget(weighted), budget(repeated)),
        (statistics_by_group(weighted), statistics_by_group(repeated)),
        (statistics_by_group(weighted, "region_code"), statistics_by_group(repeated, "region_code")),
        (
            winners_and_losers(before, weighted, "region_code", threshold=40.0),
            winners_and_losers(before_repeated, repeated, "region_code", threshold=40.0),
        ),
    ):
        assert one.table.drop_columns(["value"]).equals(other.table.drop_columns(["value"]))
        assert one.table["value"].to_pylist() == pytest.approx(
            other.table["value"].to_pylist(), rel=1e-9, abs=1e-6
        )
        assert WEIGHT_COLUMN not in one.table["field_name"].to_pylist()


@pytest.mark.parametrize(
    ("values", "weights", "expected"),
    [
        ([1, 2, 3, 4], [1, 1, 1, 1], 2.5),
        ([1, 2, 3], [1, 1, 5], 3.0),
        ([9, 1, 2], [0, 1, 1], 1.5),
        ([1, 2], [0, 0], None),
    ],
)
def test_weighted_median(values: list[float], weights: list[float], expected: float | None) -> None:
    assert weighted_median(np.array(values, float), np.array(weights, float)) == expected


def test_a_row_that_stands_for_nobody_is_ignored() -> None:
    table = pa.table({"g": [1, 1], "x": [1e9, 5.0], WEIGHT_COLUMN: [0.0, 2.0]})
    row = aggregate_field(table, ["g"], "x").to_pylist()[0]
    assert (row["x_max"], row["x_min"], row["x_mean"], row["x_count"]) == (5.0, 5.0, 5.0, 2)


def test_equal_weights_give_equal_tenths_and_equal_incomes_stay_together() -> None:
    assert weighted_deciles(np.arange(10.0), np.full(10, 2_947_840.0)).tolist() == list(range(1, 11))
    tied = weighted_deciles(np.array([1.0, 1.0, 1.0, 5.0]), np.ones(4))
    assert len(set(tied[:3].tolist())) == 1


def test_households_are_sorted_by_income_per_consumption_unit() -> None:
    """Per unit: 20,000, 10,000, 30,000 and 40,000 EUR."""
    table = pa.table({"income": [20_000.0, 25_000.0, 30_000.0, 40_000.0]})
    units = pa.array([1.0, 2.5, 1.0, 1.0])
    assert household_tenths(table).tolist() == [1, 3, 6, 8]
    assert household_tenths(table.append_column(CONSUMPTION_UNITS, units)).tolist() == [3, 1, 6, 8]
    # A tax household is sorted by income per part, and nothing else says what a row is
    assert household_tenths(table.append_column(TAX_PARTS, units)).tolist() == [3, 1, 6, 8]
    assert (unit_of([TAX_PARTS, "income"]), unit_of(["income"])) == ("tax_household", "household")


@pytest.mark.parametrize("divider", [CONSUMPTION_UNITS, TAX_PARTS])
@pytest.mark.parametrize("bad", [None, 0.0, -1.0, float("nan")])
def test_unusable_consumption_units_are_refused(bad: float | None, divider: str) -> None:
    table = pa.table({"income": [1.0, 2.0], divider: pa.array([1.0, bad], type=pa.float64())})
    with pytest.raises(ValueError, match=divider):
        household_tenths(table)


@pytest.mark.parametrize("bad", [None, -1.0, float("nan"), float("inf")])
def test_an_unusable_weight_is_refused(bad: float | None) -> None:
    table = pa.table({WEIGHT_COLUMN: pa.array([1.0, bad], type=pa.float64())})
    with pytest.raises(ValueError, match="household_weight"):
        household_weights(table)


def test_two_taxes_on_the_same_households_add_up() -> None:
    taxed = ("transport_fuel", "heating_fuel", "natural_gas")
    policy = CarbonTaxParameters({2026: 50.0}, covered_categories=taxed)
    population = _population(False)
    households, _ = simulate_household_carbon_tax(population, policy, 2026)

    together = add_up([households, households], ["carbon_tax", "carbon_tax"])

    assert together[WEIGHT_COLUMN].to_pylist() == population[WEIGHT_COLUMN].to_pylist()
    paid = 2 * np.asarray(households["carbon_tax"])
    assert np.asarray(together["disposable_income"]) == pytest.approx(np.asarray(population["income"]) - paid)


@pytest.mark.parametrize(
    "policy",
    [
        CarbonTaxParameters(
            {2026: 50.0}, redistribution_type="progressive_dividend", income_weights={"decile_1": 0.5}
        ),
        CarbonTaxParameters(
            rate_schedule={2026: 50.0},
            thresholds=({"name": "progressive_rate_multipliers", "decile_1": 0.5},),
        ),
        CarbonTaxParameters(rate_schedule={2026: 50.0}, redistribution_type="lump_sum"),
        EnergyVoucherParameters(rate_schedule={2026: 1.0}),
    ],
)
def test_a_saved_policy_is_read_back_unchanged(tmp_path: Path, policy: PolicyParameters) -> None:
    portfolio = PolicyPortfolio(name="one", policies=(PolicyConfig(policy=policy, name="a"),))
    store = PolicySetStore(tmp_path)
    store.save(portfolio, "one")
    assert store.get("one") == portfolio
