# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Household weights: how many real households one row stands for, and the tenths they make.

A panel with a ``household_weight`` column is scaled to the whole population:
counts, sums, means, medians and deciles all use it. Without that column, every
row counts for one household. A row with a zero weight stands for nobody, so no
statistic uses it.

Tenths sort households by standard of living, as published studies do: their income
divided by their consumption units. Without a ``consumption_units`` column, by income.

A row can also be a tax household, the persons on one tax declaration: two partners who are not
married are two of them. The column ``tax_parts`` says so, and tenths then sort by income per part.
Or it is a family with children, where the column ``born_1`` gives the year of birth of the first one:
such a table leaves out the homes without children, so it says nothing of all households. Its tenths are
those of these families, sorted by the income that their benefits depend on, divided by consumption units.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Literal

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.text import Text

WEIGHT_COLUMN = "household_weight"
CONSUMPTION_UNITS = "consumption_units"

TAX_PARTS = "tax_parts"
FIRST_CHILD = "born_1"
# In the results, families have no children: the benefits that they had by law say what they are
BENEFITS_BY_LAW = "current_law_family_benefits"
# What the parents of a family declared two years before, that the family benefits of 2019 depend on
DECLARED_INCOME = "income_2017"
# What says how many a row stands for, and its tenth
SORTING = {WEIGHT_COLUMN, CONSUMPTION_UNITS, TAX_PARTS, BENEFITS_BY_LAW, DECLARED_INCOME}

TenthsBy = Literal["standard_of_living", "income_per_part", "declared_income", "income"]
Unit = Literal["household", "tax_household", "family"]

# What a row stands for: one, several. Tax households and families are never called households
ROW_STANDS_FOR: dict[Unit, tuple[Text, Text]] = {
    "household": (Text("household", "ménage"), Text("households", "ménages")),
    "tax_household": (Text("tax household", "foyer fiscal"), Text("tax households", "foyers fiscaux")),
    "family": (Text("family", "famille"), Text("families with children", "familles avec enfants")),
}

# What the income is divided by before sorting, and what this gives
_DIVIDED_BY: dict[str, TenthsBy] = {TAX_PARTS: "income_per_part", CONSUMPTION_UNITS: "standard_of_living"}


def numbers(table: pa.Table, name: str) -> np.ndarray:
    """Return a column as numbers, NaN where it is empty."""
    try:
        return np.asarray(pc.cast(table[name], pa.float64()).to_numpy(), dtype=float)
    except pa.ArrowInvalid as exc:
        raise ValueError(
            Text(
                f"The column '{name}' does not hold numbers",
                f"La colonne « {name} » ne contient pas de nombres",
            )
        ) from exc


def household_weights(table: pa.Table) -> np.ndarray:
    """Return one weight per row, 1.0 everywhere when the table has none.

    Raises:
        ValueError: If a weight is missing, negative or not finite.
    """
    if WEIGHT_COLUMN not in table.column_names:
        return np.ones(table.num_rows)
    column = pc.cast(table.column(WEIGHT_COLUMN), pa.float64())
    weights = np.asarray(column.to_numpy(), dtype=float)
    if column.null_count or not np.all(np.isfinite(weights)) or np.any(weights < 0):
        raise ValueError(
            Text(
                f"{WEIGHT_COLUMN} must be a number, 0 or more, in every row",
                f"{WEIGHT_COLUMN} doit être un nombre, 0 ou plus, à chaque ligne",
            )
        )
    return weights


def weighted_median(values: np.ndarray, weights: np.ndarray) -> float | None:
    """Return the weighted median, or None when nothing has a positive weight."""
    return weighted_quantile(values, weights, 0.5)


def weighted_quantile(values: np.ndarray, weights: np.ndarray, share: float) -> float | None:
    """Return the value that a share of the households is below, or None without households."""
    kept = weights > 0
    values, weights = values[kept], weights[kept]
    if not len(values):
        return None
    order = np.argsort(values, kind="stable")
    values, cumulative = values[order], np.cumsum(weights[order])
    position = cumulative[-1] * share
    # Same as the usual median: the mean of both middle values when it falls between two rows.
    low = int(np.searchsorted(cumulative, position * (1 - 1e-12), side="left"))
    high = int(np.searchsorted(cumulative, position * (1 + 1e-12), side="right"))
    return float((values[low] + values[min(high, len(values) - 1)]) / 2)


def weighted_deciles(incomes: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Return the decile (1-10) of each row, each decile holding a tenth of the households.

    Rows with the same income always share a decile. A row that stands for more than a
    tenth of the households leaves some deciles empty. On a handful of rows the result
    can differ from the unweighted deciles, which interpolate between incomes.
    """
    if not len(incomes) or weights.sum() <= 0:
        raise ValueError(
            Text(
                "Tenths cannot be made: no row has a weight above 0",
                "Les dixièmes ne peuvent pas être formés : aucune ligne n'a un poids supérieur à 0",
            )
        )
    order = np.argsort(incomes, kind="stable")
    sorted_incomes = incomes[order]
    shares = np.cumsum(weights[order])
    shares /= shares[-1]
    positions = np.searchsorted(shares, np.arange(1, 10) / 10 - 1e-9, side="left")
    boundaries = sorted_incomes[np.minimum(positions, len(incomes) - 1)]
    return np.asarray(1 + np.searchsorted(boundaries, incomes, side="left"), dtype=np.int64)


def unit_of(columns: Collection[str]) -> Unit:
    """Say what a row of a table with these columns is. Nothing else in ReformLab decides it."""
    if TAX_PARTS in columns:
        return "tax_household"
    return "family" if FIRST_CHILD in columns or BENEFITS_BY_LAW in columns else "household"


def tenths_by(columns: Collection[str]) -> TenthsBy:
    """Say what sorts the households of a table with these columns, from the first tenth to the last."""
    if unit_of(columns) == "family":
        return "declared_income"
    return next((order for name, order in _DIVIDED_BY.items() if name in columns), "income")


def sorted_by(table: pa.Table, income: str = "income") -> np.ndarray:
    """Return what sorts households into tenths: their income by consumption unit or by part, or alone.

    For families, the column "income" gives way to what their benefits depend on.

    Raises:
        ValueError: If the consumption units, or the parts, are not above 0 in every row.
    """
    if income == "income" and unit_of(table.column_names) == "family":
        income = DECLARED_INCOME
    incomes = numbers(table, income)
    divider = next((name for name in _DIVIDED_BY if name in table.column_names), None)
    if divider is None:
        return incomes
    units = numbers(table, divider)
    if not np.all(np.isfinite(units)) or units.min(initial=1) <= 0:
        raise ValueError(
            Text(
                f"{divider} must be a number above 0 in every row",
                f"{divider} doit être un nombre supérieur à 0 à chaque ligne",
            )
        )
    return np.asarray(incomes / units)


def household_tenths(table: pa.Table, income: str = "income") -> np.ndarray:
    """Return the tenth (1-10) of each household, 1 for the lowest standard of living.

    Raises:
        ValueError: If the consumption units, or the parts, are not above 0 in every row.
    """
    if not table.num_rows:
        return np.array([], dtype=np.int64)
    return weighted_deciles(sorted_by(table, income), household_weights(table))


def aggregate_field(table: pa.Table, group_keys: list[str], field: str) -> pa.Table:
    """Aggregate one numeric field by group, each row counting for its households.

    Returns the group keys and ``{field}_count``, ``_sum``, ``_mean``, ``_median``,
    ``_min`` and ``_max``. The count is a number of households.
    """
    weight = pa.array(household_weights(table))
    counted = pc.and_(pc.is_valid(table.column(field)), pc.greater(weight, 0.0))
    rows = table.select(group_keys)
    rows = rows.append_column("_value", pc.cast(table.column(field), pa.float64()))
    rows = rows.append_column("_weight", weight)
    # One thread: the order of the rows decides the last digit of a sum
    grouped = rows.filter(counted).group_by(group_keys, use_threads=False).aggregate(
        [("_value", "list"), ("_weight", "list")]
    )

    stats: dict[str, list[float | None]] = {
        name: [] for name in ("count", "sum", "mean", "median", "min", "max")
    }
    for i in range(grouped.num_rows):
        values = grouped.column("_value_list")[i].values.to_numpy()
        weights = grouped.column("_weight_list")[i].values.to_numpy()
        households, total = float(weights.sum()), float(values @ weights)
        stats["count"].append(households)
        stats["sum"].append(total)
        stats["mean"].append(total / households)
        stats["median"].append(weighted_median(values, weights))
        stats["min"].append(float(values.min()))
        stats["max"].append(float(values.max()))

    result = grouped.select(group_keys)
    for name, numbers in stats.items():
        if name == "count":
            column = pa.array([round(n or 0) for n in numbers], type=pa.int64())
        else:
            column = pa.array(numbers, type=pa.float64())
        result = result.append_column(f"{field}_{name}", column)
    return result
