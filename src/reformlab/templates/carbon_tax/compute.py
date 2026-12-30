# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Carbon tax computation functions.

This module implements the core computation logic for carbon tax scenarios:
- Tax burden calculation per household based on energy consumption and emission factors
- Redistribution calculation (lump sum and progressive dividend)
- Income decile assignment for progressive redistribution
- Result aggregation by decile
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.emission_factors import (
    HOUSEHOLD_FUEL_FACTORS,
    HOUSEHOLD_FUEL_FACTORS_SOURCE,
    EmissionFactorIndex,
    household_fuel_emission_index,
)
from reformlab.data.schemas import fill_missing_energy_columns
from reformlab.data.weights import (
    WEIGHT_COLUMN,
    household_weights,
    weighted_deciles,
)
from reformlab.templates.schema import CarbonTaxParameters


@dataclass(frozen=True)
class CarbonTaxResult:
    """Result of carbon tax computation for a single scenario run.

    Contains per-household tax burden, redistribution, and net impact,
    along with summary statistics.
    """

    household_ids: pa.Array
    tax_burden: pa.Array
    redistribution: pa.Array
    net_impact: pa.Array
    income_decile: pa.Array
    total_revenue: float
    total_redistribution: float
    year: int
    template_name: str
    weights: np.ndarray | None = None  # households per row; None = one each


@dataclass(frozen=True)
class DecileResults:
    """Per-decile aggregated carbon tax results.

    Contains mean and total metrics for each income decile (1-10).
    """

    decile: tuple[int, ...]
    household_count: tuple[int, ...]
    mean_tax_burden: tuple[float, ...]
    mean_redistribution: tuple[float, ...]
    mean_net_impact: tuple[float, ...]
    total_tax_burden: tuple[float, ...]
    total_redistribution: tuple[float, ...]
    total_net_impact: tuple[float, ...]


# Mapping from energy column names to the categories a policy covers or exempts
_ENERGY_COLUMN_TO_CATEGORY = {
    "energy_transport_fuel": "transport_fuel",
    "energy_transport_diesel": "transport_fuel",
    "energy_heating_fuel": "heating_fuel",
    "energy_natural_gas": "natural_gas",
}
# Diesel is taxed as transport fuel, with its own emission factor.
ENERGY_COLUMN_TO_FACTOR = {
    **_ENERGY_COLUMN_TO_CATEGORY,
    "energy_transport_diesel": "transport_diesel",
}


# Total household emissions, in tonnes of CO2 per year.
EMISSIONS_COLUMN = "carbon_emissions"


def _has_only_total_emissions(population: pa.Table) -> bool:
    """True when emissions are known in total but not by fuel."""
    columns = set(population.column_names)
    return EMISSIONS_COLUMN in columns and columns.isdisjoint(_ENERGY_COLUMN_TO_CATEGORY)


def _as_array(values: pa.Array | pa.ChunkedArray) -> pa.Array:
    """Return a contiguous PyArrow array from array-like column values."""
    if isinstance(values, pa.ChunkedArray):
        return values.combine_chunks()
    return values


def _extract_progressive_rate_multipliers(
    policy: CarbonTaxParameters,
) -> dict[str, float]:
    """Extract decile-based tax-rate multipliers from template parameters.

    Supported encodings:
    - thresholds entry with name == "progressive_rate_multipliers"
    - legacy fallback: income_weights when redistribution_type == ""
    """
    for threshold in policy.thresholds:
        if not isinstance(threshold, dict):
            continue
        if str(threshold.get("name", "")) != "progressive_rate_multipliers":
            continue

        multipliers: dict[str, float] = {}
        for decile in range(1, 11):
            key = f"decile_{decile}"
            if key not in threshold:
                continue
            try:
                multipliers[key] = float(threshold[key])
            except (TypeError, ValueError):
                continue
        if multipliers:
            return multipliers

    # Backward-compatible encoding used by the progressive-no-redistribution template
    if policy.redistribution_type == "" and policy.income_weights:
        multipliers = {}
        for decile in range(1, 11):
            key = f"decile_{decile}"
            if key not in policy.income_weights:
                continue
            try:
                multipliers[key] = float(policy.income_weights[key])
            except (TypeError, ValueError):
                continue
        return multipliers

    return {}


def assign_income_deciles(
    incomes: pa.Array, weights: np.ndarray | None = None
) -> pa.Array:
    """Assign decile labels 1-10 based on income distribution.

    Each decile holds a tenth of the households, decile 1 the lowest incomes. Rows with
    the same income share a decile.

    Args:
        incomes: Array of household incomes.
        weights: Number of households each row stands for. Without it, every row
            counts for one.

    Returns:
        Array of decile assignments (1-10) as int64.
    """
    if len(incomes) == 0:
        return pa.array([], type=pa.int64())
    values = np.asarray(pc.cast(incomes, pa.float64()), dtype=float)
    if weights is None:
        weights = np.ones(len(values))
    return pa.array(weighted_deciles(values, weights), type=pa.int64())


def get_exemption_rate(
    category: str,
    exemptions: tuple[dict[str, Any], ...],
) -> float:
    """Get the exemption rate reduction for a given category.

    Args:
        category: The emission category (e.g., "transport_fuel").
        exemptions: Tuple of exemption dicts with "category" and "rate_reduction" keys.

    Returns:
        The rate reduction (0.0 to 1.0). Returns 0.0 if no exemption applies.
    """
    for exemption in exemptions:
        if exemption.get("category") == category:
            return float(exemption.get("rate_reduction", 0.0))
    return 0.0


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


def compute_tax_burden(
    population: pa.Table,
    policy: CarbonTaxParameters,
    emission_index: EmissionFactorIndex,
    year: int,
    *,
    income_deciles: pa.Array | None = None,
) -> pa.Array:
    """Compute carbon tax burden for each household.

    The tax burden formula is:
    tax_burden = Σ (energy_consumption[category] × emission_factor_kg / 1000 ×
                    rate_eur_per_tonne × (1 - exemption_rate))

    When the population has no energy column but has ``carbon_emissions``
    (tCO2 per year), the tax is emissions × rate.

    Args:
        population: Population table with household data and energy columns.
        policy: Carbon tax parameters including rate schedule and exemptions.
        emission_index: Index of emission factors by category and year.
        year: Year for which to compute tax (determines rate and emission factors).

    Returns:
        Array of tax burden amounts in EUR per household.

    Raises:
        ValueError: If the policy has no rate for the year, or if it treats fuels
            differently but the population only has total emissions.
    """
    # Get the carbon tax rate for this year
    rate_eur_per_tonne = rate_of_year(policy.rate_schedule, year)
    num_households = population.num_rows
    if num_households == 0:
        return pa.array([], type=pa.float64())

    tax_burdens = pa.array([0.0] * num_households, type=pa.float64())

    fuel_columns = _ENERGY_COLUMN_TO_CATEGORY
    if _has_only_total_emissions(population):
        # Emissions are already in tonnes, so there is no fuel to convert.
        all_categories = set(_ENERGY_COLUMN_TO_CATEGORY.values())
        if policy.exemptions or not all_categories <= set(policy.covered_categories):
            raise ValueError(
                "exemptions and partial coverage need emissions by fuel, but this "
                f"population only has total {EMISSIONS_COLUMN!r}"
            )
        emissions = pc.cast(
            _as_array(population.column(EMISSIONS_COLUMN)), pa.float64()
        )
        tax_burdens = pc.multiply(pc.fill_null(emissions, 0.0), rate_eur_per_tonne)
        fuel_columns = {}
    else:
        # Ensure energy columns exist (fill with 0.0 if missing)
        population = fill_missing_energy_columns(population)

    # Process each covered category
    for energy_col, category in fuel_columns.items():
        if category not in policy.covered_categories:
            continue
        if energy_col not in population.column_names:  # diesel is optional
            continue

        # Get exemption rate for this category
        exemption_rate = get_exemption_rate(category, policy.exemptions)
        effective_rate = rate_eur_per_tonne * (1.0 - exemption_rate)

        if effective_rate <= 0:
            continue

        # Get emission factor for this category and year
        try:
            factor_table = emission_index.by_category_and_year(
                ENERGY_COLUMN_TO_FACTOR[energy_col], year
            )
            if factor_table.num_rows == 0:
                continue
            emission_factor_kg = float(factor_table.column("factor_value")[0].as_py())
        except (ValueError, KeyError, TypeError):
            # No emission factor available for this category/year
            continue

        # Convert kg CO2 to tonnes CO2
        emission_factor_tonne = emission_factor_kg / 1000.0

        # Get energy consumption for this category
        energy_consumption = _as_array(population.column(energy_col))
        energy_consumption = pc.cast(energy_consumption, pa.float64())
        energy_consumption = pc.fill_null(energy_consumption, 0.0)

        # Vectorized category tax computation
        category_rate = emission_factor_tonne * effective_rate
        category_tax = pc.multiply(energy_consumption, category_rate)
        tax_burdens = pc.add(tax_burdens, category_tax)

    # Apply optional income-decile progressive rate multipliers
    multipliers = _extract_progressive_rate_multipliers(policy)
    if multipliers:
        if income_deciles is None:
            income_deciles = assign_income_deciles(
                _as_array(population.column("income"))
            )
        multiplier_values = [
            multipliers.get(f"decile_{decile}", 1.0)
            for decile in income_deciles.to_pylist()
        ]
        if any(value != 1.0 for value in multiplier_values):
            tax_burdens = pc.multiply(
                tax_burdens, pa.array(multiplier_values, type=pa.float64())
            )

    return _as_array(tax_burdens)


def compute_lump_sum_redistribution(
    total_revenue: float,
    num_households: int,
    weights: np.ndarray | None = None,
) -> pa.Array:
    """Compute lump sum redistribution (equal per-capita dividend).

    Args:
        total_revenue: Total tax revenue to redistribute.
        num_households: Number of rows to distribute to.
        weights: Number of households each row stands for.

    Returns:
        Array of redistribution amounts per household.
    """
    if num_households == 0:
        return pa.array([], type=pa.float64())

    recipients = num_households if weights is None else float(weights.sum())
    per_household = total_revenue / recipients
    return pa.array([per_household] * num_households, type=pa.float64())


def compute_progressive_redistribution(
    total_revenue: float,
    deciles: pa.Array,
    income_weights: dict[str, float],
    weights: np.ndarray | None = None,
) -> pa.Array:
    """Compute progressive redistribution based on income decile weights.

    Lower income deciles receive higher redistribution amounts based on
    the income_weights mapping.

    Formula:
    weighted_population = Σ (income_weight[decile] × count[decile])
    dividend_household = (income_weight[household_decile] × total_revenue) / weighted_population

    Args:
        total_revenue: Total tax revenue to redistribute.
        deciles: Array of decile assignments (1-10) for each household.
        income_weights: Mapping of decile names to weight multipliers.
        weights: Number of households each row stands for.

    Returns:
        Array of redistribution amounts per household.
    """
    n = len(deciles)
    if n == 0:
        return pa.array([], type=pa.float64())

    decile_list = deciles.to_pylist()

    # Calculate weighted population
    households = [1.0] * n if weights is None else weights.tolist()
    weighted_sum = 0.0
    for decile, count in zip(decile_list, households, strict=True):
        weighted_sum += income_weights.get(f"decile_{decile}", 1.0) * count

    if weighted_sum == 0:
        # Fallback to equal distribution
        return compute_lump_sum_redistribution(total_revenue, n, weights)

    # Calculate redistribution per household based on their decile
    redistributions = []
    for decile in decile_list:
        weight_key = f"decile_{decile}"
        weight = income_weights.get(weight_key, 1.0)
        household_share = (weight * total_revenue) / weighted_sum
        redistributions.append(household_share)

    return pa.array(redistributions, type=pa.float64())


def _population_total(amounts: pa.Array, weights: np.ndarray | None) -> float:
    """Sum amounts over households, scaled by the weights when there are some."""
    if weights is None:
        return float(pc.sum(amounts).as_py() or 0.0)
    return float(np.asarray(amounts, dtype=float) @ weights)


def compute_carbon_tax(
    population: pa.Table,
    policy: CarbonTaxParameters,
    emission_index: EmissionFactorIndex,
    year: int,
    template_name: str = "",
) -> CarbonTaxResult:
    """Compute complete carbon tax results for a population.

    This is the main entry point for carbon tax computation. It:
    1. Computes tax burden per household
    2. Assigns income deciles
    3. Computes redistribution based on policy
    4. Calculates net impact per household

    Args:
        population: Population table with household data and energy columns.
        policy: Carbon tax parameters.
        emission_index: Index of emission factors.
        year: Year for computation.
        template_name: Name of the template being executed.

    Returns:
        CarbonTaxResult with all per-household and aggregate metrics.
    """
    # Assign income deciles
    incomes = _as_array(population.column("income"))
    weights = (
        household_weights(population)
        if WEIGHT_COLUMN in population.column_names
        else None
    )
    income_deciles = assign_income_deciles(incomes, weights)

    # Get household IDs
    household_ids = _as_array(population.column("household_id"))

    # Compute tax burden
    tax_burden = compute_tax_burden(
        population,
        policy,
        emission_index,
        year,
        income_deciles=income_deciles,
    )
    total_revenue = _population_total(tax_burden, weights)

    # Compute redistribution based on type
    num_households = population.num_rows
    if policy.redistribution_type == "lump_sum":
        redistribution = compute_lump_sum_redistribution(
            total_revenue, num_households, weights
        )
    elif policy.redistribution_type == "progressive_dividend":
        redistribution = compute_progressive_redistribution(
            total_revenue, income_deciles, policy.income_weights, weights
        )
    else:
        # No redistribution
        redistribution = pa.array([0.0] * num_households, type=pa.float64())

    total_redistribution = _population_total(redistribution, weights)

    # Compute net impact (redistribution - tax_burden)
    net_impact = pc.subtract(redistribution, tax_burden)

    return CarbonTaxResult(
        household_ids=household_ids,
        tax_burden=tax_burden,
        redistribution=redistribution,
        net_impact=net_impact,
        income_decile=income_deciles,
        total_revenue=total_revenue,
        total_redistribution=total_redistribution,
        year=year,
        template_name=template_name,
        weights=weights,
    )


def missing_columns(columns: Collection[str]) -> list[str]:
    """Return the columns a population lacks to simulate a carbon tax on it."""
    missing = [name for name in ("household_id", "income") if name not in columns]
    if {EMISSIONS_COLUMN, *_ENERGY_COLUMN_TO_CATEGORY}.isdisjoint(columns):
        missing.append(EMISSIONS_COLUMN)
    return missing


def simulate_household_carbon_tax(
    population: pa.Table,
    policy: CarbonTaxParameters,
    year: int,
) -> tuple[pa.Table, dict[str, Any]]:
    """Apply a carbon tax to one row per household, without a tax-benefit model.

    ``income`` is the household's disposable income before the carbon tax, so the
    result is ``disposable_income = income - carbon_tax + redistribution``.

    Args:
        population: One row per household, with ``household_id``, ``income`` and
            either energy columns or ``carbon_emissions`` (tCO2 per year). An
            optional ``household_weight`` says how many households a row stands
            for; the revenue and the dividend then cover the whole population.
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
            f"year; any of {', '.join(_ENERGY_COLUMN_TO_CATEGORY)} can replace it"
        )
    used = columns & {
        "household_id",
        "income",
        WEIGHT_COLUMN,
        EMISSIONS_COLUMN,
        *_ENERGY_COLUMN_TO_CATEGORY,
    }
    with_nulls = sorted(c for c in used if population.column(c).null_count)
    if with_nulls:
        raise ValueError(f"population has missing values in {with_nulls}")
    if not policy.covered_categories:
        raise ValueError(
            "covered_categories is empty, so the carbon tax applies to nothing"
        )

    assumptions: dict[str, Any] = {
        "income_concept": "income = disposable income before the carbon tax",
        "behavioural_response": "none within the year",
        "household_weights": (
            f"{WEIGHT_COLUMN}: {household_weights(population).sum():.0f} households"
            if WEIGHT_COLUMN in columns
            else "none, every row counts for one household"
        ),
    }
    if _has_only_total_emissions(population):
        assumptions["taxed_emissions"] = (
            f"all of {EMISSIONS_COLUMN}, read as tCO2 per year"
        )
    else:
        assumptions["emission_factors"] = {
            category: f"{value} {unit} ({fuel})"
            for category, value, unit, fuel in HOUSEHOLD_FUEL_FACTORS
            if any(
                ENERGY_COLUMN_TO_FACTOR[column] == category
                for column in columns & set(ENERGY_COLUMN_TO_FACTOR)
            )
        }
        assumptions["emission_factors_source"] = HOUSEHOLD_FUEL_FACTORS_SOURCE

    result = compute_carbon_tax(
        population, policy, household_fuel_emission_index(year), year
    )
    income = pc.cast(_as_array(population.column("income")), pa.float64())
    households = pa.table(
        {
            "household_id": result.household_ids,
            "income": income,
            "carbon_tax": result.tax_burden,
            "redistribution": result.redistribution,
            "disposable_income": pc.add(income, result.net_impact),
        }
    )
    if WEIGHT_COLUMN in columns:
        households = households.append_column(
            WEIGHT_COLUMN, population.column(WEIGHT_COLUMN)
        )
    return households, assumptions


def aggregate_by_decile(result: CarbonTaxResult) -> DecileResults:
    """Aggregate carbon tax results by income decile.

    Args:
        result: Per-household carbon tax computation result.

    Returns:
        DecileResults with mean and total metrics per decile. Counts and totals
        cover the whole population when the result has household weights.
    """
    deciles = np.asarray(result.income_decile)
    weights = np.ones(len(deciles)) if result.weights is None else result.weights
    per_decile = [np.where(deciles == decile, weights, 0.0) for decile in range(1, 11)]
    households = [float(w.sum()) for w in per_decile]

    def totals(amounts: pa.Array) -> tuple[float, ...]:
        values = np.asarray(amounts, dtype=float)
        return tuple(float(values @ w) for w in per_decile)

    def means(amounts: tuple[float, ...]) -> tuple[float, ...]:
        return tuple(
            amount / count if count else 0.0
            for amount, count in zip(amounts, households, strict=True)
        )

    tax = totals(result.tax_burden)
    redistribution = totals(result.redistribution)
    net_impact = totals(result.net_impact)
    return DecileResults(
        decile=tuple(range(1, 11)),
        household_count=tuple(round(count) for count in households),
        mean_tax_burden=means(tax),
        mean_redistribution=means(redistribution),
        mean_net_impact=means(net_impact),
        total_tax_burden=tax,
        total_redistribution=redistribution,
        total_net_impact=net_impact,
    )
