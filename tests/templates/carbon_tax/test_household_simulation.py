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
    assert "tCO2" in assumptions["taxed_emissions"]


def test_fuel_use_is_converted_with_combustion_factors() -> None:
    """1000 L petrol, 500 L heating oil and 800 m3 gas emit 5.3138 t."""
    result, assumptions = simulate_household_carbon_tax(_fuels(), _policy(), 2026)

    tonnes = (1_000 * 2.32 + 500 * 2.65 + 800 * 2.086) / 1_000
    assert result["carbon_tax"].to_pylist() == pytest.approx([100 * tonnes])
    assert set(assumptions["emission_factors"]) == set(_ALL)
    assert "OFEV" in assumptions["emission_factors_source"]


def test_only_covered_fuels_are_taxed() -> None:
    policy = _policy(covered_categories=("transport_fuel",))
    result, _ = simulate_household_carbon_tax(_fuels(), policy, 2026)
    assert result["carbon_tax"].to_pylist() == pytest.approx([232.0])


def test_lump_sum_dividend_returns_all_revenue() -> None:
    policy = _policy(redistribution_type="lump_sum")
    result, _ = simulate_household_carbon_tax(_emissions(2.0, 5.0), policy, 2026)

    assert result["redistribution"].to_pylist() == [350.0, 350.0]
    assert result["disposable_income"].to_pylist() == [20_150.0, 29_850.0]


@pytest.mark.parametrize(
    ("population", "policy", "message"),
    [
        (_emissions(2.0).drop_columns(["income"]), _policy(), "missing column"),
        (_emissions(2.0).drop_columns(["carbon_emissions"]), _policy(), "carbon_emissions"),
        (_emissions(2.0, None), _policy(), "missing values"),
        (_emissions(2.0), _policy(covered_categories=()), "covered_categories is empty"),
        (_emissions(2.0), _policy(covered_categories=("natural_gas",)), "partial coverage"),
        (
            _emissions(2.0),
            _policy(exemptions=({"category": "natural_gas", "rate_reduction": 0.5},)),
            "exemptions",
        ),
    ],
)
def test_refuses_what_it_cannot_compute(
    population: pa.Table, policy: CarbonTaxParameters, message: str
) -> None:
    """A wrong or silent zero tax is worse than an error."""
    with pytest.raises(ValueError, match=message):
        simulate_household_carbon_tax(population, policy, 2026)
