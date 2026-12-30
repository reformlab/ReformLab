# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Carbon tax on a flat household table, checked against hand-computed amounts."""

from __future__ import annotations

from typing import Any

import pyarrow as pa
import pytest

from reformlab.templates.carbon_tax import simulate_household_carbon_tax
from reformlab.templates.schema import CarbonTaxParameters

_ALL = ("transport_fuel", "heating_fuel", "natural_gas")


def _policy(**overrides: Any) -> CarbonTaxParameters:
    params: dict[str, Any] = {"rate_schedule": {2026: 100.0}, "covered_categories": _ALL}
    return CarbonTaxParameters(**(params | overrides))


def _emissions(*tonnes: float | None) -> pa.Table:
    n = len(tonnes)
    return pa.table(
        {
            "household_id": list(range(n)),
            "income": [20_000.0 + 10_000.0 * i for i in range(n)],
            "carbon_emissions": pa.array(tonnes, type=pa.float64()),
        }
    )


def _fuels() -> pa.Table:
    return pa.table(
        {
            "household_id": [0],
            "income": [30_000.0],
            "energy_transport_fuel": [1_000.0],
            "energy_heating_fuel": [500.0],
            "energy_natural_gas": [800.0],
        }
    )


def test_emissions_are_read_in_tonnes() -> None:
    """2 t at 100 EUR/t cost 200 EUR."""
    result, assumptions = simulate_household_carbon_tax(_emissions(2.0, 5.0), _policy(), 2026)

    assert result["carbon_tax"].to_pylist() == [200.0, 500.0]
    assert result["disposable_income"].to_pylist() == [19_800.0, 29_500.0]
    assert "tCO2" in assumptions["taxed_emissions"].en


def test_fuel_use_is_converted_with_combustion_factors() -> None:
    """1000 L petrol, 500 L heating oil and 800 m3 gas emit 5.3138 t."""
    result, assumptions = simulate_household_carbon_tax(_fuels(), _policy(), 2026)

    tonnes = (1_000 * 2.32 + 500 * 2.65 + 800 * 2.086) / 1_000
    assert result["carbon_tax"].to_pylist() == pytest.approx([100 * tonnes])
    assert set(assumptions["emission_factors"]) == set(_ALL)
    assert "OFEV" in assumptions["emission_factors_source"].en


def test_only_covered_fuels_are_taxed() -> None:
    policy = _policy(covered_categories=("transport_fuel",))
    result, _ = simulate_household_carbon_tax(_fuels(), policy, 2026)
    assert result["carbon_tax"].to_pylist() == pytest.approx([232.0])


def test_lump_sum_dividend_returns_all_revenue() -> None:
    policy = _policy(redistribution_type="lump_sum")
    result, _ = simulate_household_carbon_tax(_emissions(2.0, 5.0), policy, 2026)

    assert result["redistribution"].to_pylist() == [350.0, 350.0]
    assert result["disposable_income"].to_pylist() == [20_150.0, 29_850.0]


def test_a_weight_counts_a_row_for_several_households() -> None:
    """2 t for 3 households and 5 t for 1: 1100 EUR shared between 4."""
    population = _emissions(2.0, 5.0).append_column("household_weight", pa.array([3.0, 1.0]))
    result, _ = simulate_household_carbon_tax(population, _policy(redistribution_type="lump_sum"), 2026)

    assert result["redistribution"].to_pylist() == [275.0, 275.0]
    assert result["household_weight"].to_pylist() == [3.0, 1.0]


def test_a_progressive_dividend_gives_more_to_the_tenths_with_a_higher_share() -> None:
    """The richer half starts at tenth 6; a tenth without a share has 1."""
    shares = {"decile_1": 1.5, "decile_6": 0.5}
    policy = _policy(redistribution_type="progressive_dividend", income_weights=shares)
    result, _ = simulate_household_carbon_tax(_emissions(2.0, 5.0), policy, 2026)

    assert result["redistribution"].to_pylist() == pytest.approx([700 * 0.75, 700 * 0.25])
    assert result["carbon_tax"].to_pylist() == [200.0, 500.0]


@pytest.mark.parametrize(
    "dividend",
    [{}, {"redistribution_type": "progressive_dividend", "income_weights": {"decile_1": 9.0}}],
)
def test_the_rate_can_depend_on_the_tenth_whatever_is_paid_back(dividend: dict[str, Any]) -> None:
    multipliers = {"name": "progressive_rate_multipliers", "decile_1": 0.5, "decile_6": 1.5}
    policy = _policy(thresholds=(multipliers,), **dividend)
    result, _ = simulate_household_carbon_tax(_emissions(2.0, 5.0), policy, 2026)
    assert result["carbon_tax"].to_pylist() == [100.0, 750.0]


def test_an_exemption_lowers_the_rate_of_one_fuel() -> None:
    policy = _policy(
        exemptions=(
            {"category": "heating_fuel", "rate_reduction": 1.0},
            {"category": "transport_fuel", "rate_reduction": 0.25},
        )
    )
    result, _ = simulate_household_carbon_tax(_fuels(), policy, 2026)
    assert result["carbon_tax"].to_pylist() == pytest.approx([232.0 * 0.75 + 0.8 * 208.6])


def test_a_table_without_households_pays_nothing() -> None:
    policy = _policy(redistribution_type="lump_sum")
    result, _ = simulate_household_carbon_tax(_emissions(1.0).slice(0, 0), policy, 2026)
    assert result.num_rows == 0


@pytest.mark.parametrize(
    ("population", "policy", "message"),
    [
        (_emissions(2.0).drop_columns(["income"]), _policy(), "has no income"),
        (_emissions(2.0).drop_columns(["carbon_emissions"]), _policy(), "carbon_emissions"),
        (_emissions(2.0, None), _policy(), "missing values"),
        (_emissions(2.0), _policy(rate_schedule={2025: 1.0, 2027: 1.0}), "only for 2025 and 2027"),
        (_emissions(2.0), _policy(rate_schedule={2026: -1.0}), "negative rate for 2026"),
        (_emissions(2.0), _policy(redistribution_type="by_region"), "'by_region' is not a way to pay"),
        (
            _emissions(2.0),
            _policy(redistribution_type="progressive_dividend", income_weights={"decile_1": 0.0}),
            "nobody would get anything back",
        ),
        (_emissions(2.0), _policy(income_weights={"decile_1": 0.5}), "or give no income_weights"),
        (_emissions(2.0), _policy(covered_categories=("coal",)), "'coal' does not exist. Use transport_fuel"),
        (_emissions(2.0), _policy(covered_categories=()), "applies to no fuel"),
        (_emissions(2.0), _policy(covered_categories=("natural_gas",)), "on some fuels only"),
        (
            _emissions(2.0),
            _policy(exemptions=({"category": "natural_gas", "rate_reduction": 0.5},)),
            "with an exemption",
        ),
    ],
)
def test_refuses_what_it_cannot_compute(
    population: pa.Table, policy: CarbonTaxParameters, message: str
) -> None:
    """A wrong or silent zero tax is worse than an error."""
    with pytest.raises(ValueError, match=message):
        simulate_household_carbon_tax(population, policy, 2026)


@pytest.mark.parametrize(
    ("wrong", "message"),
    [
        ({"income_weights": {"1": 3, "2": 2}}, "'1' does not exist. Use decile_1 to decile_10"),
        ({"income_weights": {"decile_11": 2}}, "'decile_11' does not exist"),
        ({"income_weights": {"decile_1": -2}}, "decile_1 is -2. Give a number, 0 or more"),
        ({"thresholds": ({"name": "multipliers"},)}, "'multipliers' does not exist"),
        ({"thresholds": ({"name": "progressive_rate_multipliers", "1": 0.5},)}, "'1' does not exist"),
        ({"exemptions": ({"category": "coal", "rate_reduction": 1},)}, "'coal' does not exist"),
        ({"exemptions": ({"category": "heating_fuel", "reduction": 1},)}, "Use rate_reduction"),
        ({"exemptions": ({"category": "heating_fuel"},)}, "rate_reduction is None"),
        ({"exemptions": ({"category": "heating_fuel", "rate_reduction": 1},) * 2}, "is given twice"),
        ({"exemptions": ({"category": "heating_fuel", "rate_reduction": 100},)}, "from 0 to 1"),
    ],
)
def test_no_name_and_no_number_is_left_out_without_a_word(wrong: dict[str, Any], message: str) -> None:
    """With the keys "1" and "2", the first tenth got 210 euros instead of 594."""
    policy = _policy(redistribution_type="progressive_dividend", **wrong)
    with pytest.raises(ValueError, match=message):
        simulate_household_carbon_tax(_fuels(), policy, 2026)
