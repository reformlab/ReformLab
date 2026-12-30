# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The carbon tax paid by each household, and what is paid back to it.

For each row, summed over the fuels that the policy covers::

    tax = quantity x kg of CO2 per unit / 1000 x rate x (1 - exemption) x multiplier of the tenth

``disposable_income = income - tax + redistribution``: ``income`` is the disposable income
before the tax, so no tax-benefit model is needed.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.emission_factors import (
    HOUSEHOLD_FUEL_FACTORS,
    HOUSEHOLD_FUEL_FACTORS_SOURCE,
    KG_CO2_PER_UNIT,
)
from reformlab.data.weights import WEIGHT_COLUMN, household_weights, weighted_deciles
from reformlab.templates.schema import CarbonTaxParameters

# Total household emissions, in tonnes of CO2 per year.
EMISSIONS_COLUMN = "carbon_emissions"

# The fuel that a policy covers or exempts, for each energy column
_COLUMN_TO_CATEGORY = {
    "energy_transport_fuel": "transport_fuel",
    "energy_transport_diesel": "transport_fuel",
    "energy_heating_fuel": "heating_fuel",
    "energy_natural_gas": "natural_gas",
}
# Diesel is taxed as transport fuel, with its own emission factor.
ENERGY_COLUMN_TO_FACTOR = {**_COLUMN_TO_CATEGORY, "energy_transport_diesel": "transport_diesel"}

_TENTHS = range(1, 11)


def assign_income_deciles(incomes: pa.Array | pa.ChunkedArray, weights: np.ndarray) -> np.ndarray:
    """Return the tenth of each row (1-10), 1 for the lowest incomes; equal incomes share a tenth."""
    if not len(incomes):
        return np.array([], dtype=np.int64)
    return weighted_deciles(_numbers(incomes), weights)


def rate_of_year(rate_schedule: Mapping[int, float], year: int) -> float:
    """Return the rate of one year, in EUR per tonne of CO2.

    A year without a rate is refused. Reading it as a rate of zero would show a tax that
    has not started yet as the end of the one in force.

    Raises:
        ValueError: If the schedule has no rate for the year, or a negative one.
    """
    if year not in rate_schedule:
        known = ", ".join(str(known_year) for known_year in sorted(rate_schedule))
        raise ValueError(
            f"the carbon tax has no rate for {year}{f', only for {known}' if known else ''}. "
            f"Give a rate for {year} (0 for no tax), or simulate other years"
        )
    rate = float(rate_schedule[year])
    if rate < 0:
        raise ValueError(f"the carbon tax has a negative rate for {year}: {rate:g}. Give 0 or more")
    return rate


def tax_by_row(
    population: pa.Table, policy: CarbonTaxParameters, year: int, deciles: np.ndarray
) -> np.ndarray:
    """Return the carbon tax of each row, in EUR per year.

    Raises:
        ValueError: If the policy has no rate for the year, or if it treats fuels
            differently but the population only has total emissions.
    """
    rate = rate_of_year(policy.rate_schedule, year)
    if _has_only_total_emissions(population):
        if policy.exemptions or not {*_COLUMN_TO_CATEGORY.values()} <= {*policy.covered_categories}:
            raise ValueError(
                "exemptions and partial coverage need emissions by fuel, but this "
                f"population only has total {EMISSIONS_COLUMN!r}"
            )
        tax = _numbers(population.column(EMISSIONS_COLUMN)) * rate
    else:
        tax = np.zeros(population.num_rows)
        for column, category in _COLUMN_TO_CATEGORY.items():
            if column in population.column_names and category in policy.covered_categories:
                tonnes = KG_CO2_PER_UNIT[ENERGY_COLUMN_TO_FACTOR[column]] / 1000
                fuel_rate = max(0.0, rate * (1 - _exemption(policy, category)))
                tax = tax + _numbers(population.column(column)) * (tonnes * fuel_rate)
    return np.asarray(tax * _by_tenth(_rate_multipliers(policy), deciles))


def missing_columns(columns: Collection[str]) -> list[str]:
    """Return the columns a population lacks to simulate a carbon tax on it."""
    missing = [name for name in ("household_id", "income") if name not in columns]
    if {EMISSIONS_COLUMN, *_COLUMN_TO_CATEGORY}.isdisjoint(columns):
        missing.append(EMISSIONS_COLUMN)
    return missing


def simulate_household_carbon_tax(
    population: pa.Table, policy: CarbonTaxParameters, year: int
) -> tuple[pa.Table, dict[str, Any]]:
    """Apply a carbon tax to a table with one row per household.

    Args:
        population: ``household_id``, ``income`` and either energy columns or
            ``carbon_emissions`` (tCO2 per year). An optional ``household_weight`` says how
            many households a row stands for; the revenue and the dividend then cover the
            whole population.
        policy: Carbon tax parameters.
        year: Simulated year.

    Returns:
        The household results, and the assumptions behind them.

    Raises:
        ValueError: If the population or the policy cannot give a correct tax.
    """
    columns = set(population.column_names)
    if missing := missing_columns(columns):
        raise ValueError(
            f"population is missing column(s) {', '.join(missing)}. {EMISSIONS_COLUMN} is in tCO2 per "
            f"year; any of {', '.join(_COLUMN_TO_CATEGORY)} can replace it"
        )
    used = columns & {"household_id", "income", WEIGHT_COLUMN, EMISSIONS_COLUMN, *_COLUMN_TO_CATEGORY}
    if with_nulls := sorted(name for name in used if population.column(name).null_count):
        raise ValueError(f"population has missing values in {with_nulls}")
    if not policy.covered_categories:
        raise ValueError("covered_categories is empty, so the carbon tax applies to nothing")

    weights = household_weights(population)
    income = _numbers(population.column("income"))
    deciles = assign_income_deciles(population.column("income"), weights)
    tax = tax_by_row(population, policy, year, deciles)
    redistribution = _redistribution(policy, float(tax @ weights), deciles, weights)

    households = pa.table(
        {
            "household_id": population.column("household_id"),
            "income": income,
            "carbon_tax": tax,
            "redistribution": redistribution,
            "disposable_income": income + (redistribution - tax),
        }
    )
    if WEIGHT_COLUMN in columns:
        households = households.append_column(WEIGHT_COLUMN, population.column(WEIGHT_COLUMN))
    return households, _assumptions(population, weights)


def _numbers(column: pa.Array | pa.ChunkedArray) -> np.ndarray:
    return np.asarray(pc.cast(column, pa.float64()).to_numpy(zero_copy_only=False), dtype=float)


def _has_only_total_emissions(population: pa.Table) -> bool:
    columns = set(population.column_names)
    return EMISSIONS_COLUMN in columns and columns.isdisjoint(_COLUMN_TO_CATEGORY)


def _exemption(policy: CarbonTaxParameters, category: str) -> float:
    """Return the share of the rate that a fuel does not pay, 0 without exemption."""
    for exemption in policy.exemptions:
        if exemption.get("category") == category:
            return float(exemption.get("rate_reduction", 0.0))
    return 0.0


def _rate_multipliers(policy: CarbonTaxParameters) -> Mapping[str, Any]:
    """Return the multipliers of the rate, ``decile_1`` to ``decile_10``.

    They are in a threshold of that name. A policy that pays nothing back can also give
    them as ``income_weights``, which are otherwise the shares of the dividend.
    """
    for threshold in policy.thresholds:
        if threshold.get("name") == "progressive_rate_multipliers":
            return threshold
    return {} if policy.redistribution_type else policy.income_weights


def _by_tenth(values: Mapping[str, Any], deciles: np.ndarray) -> np.ndarray:
    """Return the value of each row's tenth, 1 for a tenth without a value."""
    of_tenth = np.array([float(values.get(f"decile_{tenth}", 1.0)) for tenth in _TENTHS])
    return np.asarray(of_tenth[deciles - 1])


def _redistribution(
    policy: CarbonTaxParameters, revenue: float, deciles: np.ndarray, weights: np.ndarray
) -> np.ndarray:
    """Return what each row gets back: the same for all, or more in some tenths."""
    if policy.redistribution_type == "":
        return np.zeros(len(deciles))
    if policy.redistribution_type == "lump_sum":
        shares = np.ones(len(deciles))
    elif policy.redistribution_type == "progressive_dividend":
        shares = _by_tenth(policy.income_weights, deciles)
    else:
        raise ValueError(
            f"unknown redistribution {policy.redistribution_type!r}: use 'lump_sum', "
            "'progressive_dividend', or nothing to keep the revenue"
        )
    recipients = float(shares @ weights)
    if len(deciles) and recipients <= 0:
        raise ValueError("income_weights are 0 for every household, so nobody would get the dividend")
    return shares * revenue / recipients


def _assumptions(population: pa.Table, weights: np.ndarray) -> dict[str, Any]:
    columns = set(population.column_names)
    assumptions: dict[str, Any] = {
        "income_concept": "income = disposable income before the carbon tax",
        "behavioural_response": "none within the year",
        "household_weights": (
            f"{WEIGHT_COLUMN}: {weights.sum():.0f} households"
            if WEIGHT_COLUMN in columns
            else "none, every row counts for one household"
        ),
    }
    if _has_only_total_emissions(population):
        return {**assumptions, "taxed_emissions": f"all of {EMISSIONS_COLUMN}, read as tCO2 per year"}
    used = {factor for column, factor in ENERGY_COLUMN_TO_FACTOR.items() if column in columns}
    return {
        **assumptions,
        "emission_factors": {
            category: f"{value} {unit} ({fuel})"
            for category, value, unit, fuel in HOUSEHOLD_FUEL_FACTORS
            if category in used
        },
        "emission_factors_source": HOUSEHOLD_FUEL_FACTORS_SOURCE,
    }
