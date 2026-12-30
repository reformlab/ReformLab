# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Household weights: how many real households one row stands for.

A panel with a ``household_weight`` column is scaled to the whole population:
counts, sums, means, medians and deciles all use it. Without that column, every
row counts for one household. A row with a zero weight stands for nobody, so no
statistic uses it.
"""

from __future__ import annotations

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

WEIGHT_COLUMN = "household_weight"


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
        raise ValueError(f"{WEIGHT_COLUMN!r} must be a finite number, 0 or more, in every row")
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
        raise ValueError("Cannot compute deciles: no household has a positive weight")
    order = np.argsort(incomes, kind="stable")
    sorted_incomes = incomes[order]
    shares = np.cumsum(weights[order])
    shares /= shares[-1]
    positions = np.searchsorted(shares, np.arange(1, 10) / 10 - 1e-9, side="left")
    boundaries = sorted_incomes[np.minimum(positions, len(incomes) - 1)]
    return np.asarray(1 + np.searchsorted(boundaries, incomes, side="left"), dtype=np.int64)


def aggregate_field(table: pa.Table, group_keys: list[str], field: str) -> pa.Table:
    """Aggregate one numeric field by group, with household weights when there are some.

    Returns the group keys and ``{field}_count``, ``_sum``, ``_mean``,
    ``_approximate_median``, ``_min`` and ``_max``. With weights, the count is a
    number of households, not of rows.
    """
    if WEIGHT_COLUMN not in table.column_names:
        functions = ("count", "sum", "mean", "approximate_median", "min", "max")
        return table.group_by(group_keys).aggregate([(field, name) for name in functions])

    weight = pa.array(household_weights(table))
    counted = pc.and_(pc.is_valid(table.column(field)), pc.greater(weight, 0.0))
    rows = table.select(group_keys)
    rows = rows.append_column("_value", pc.cast(table.column(field), pa.float64()))
    rows = rows.append_column("_weight", weight)
    grouped = rows.filter(counted).group_by(group_keys).aggregate(
        [("_value", "list"), ("_weight", "list")]
    )

    stats: dict[str, list[float | None]] = {
        name: [] for name in ("count", "sum", "mean", "approximate_median", "min", "max")
    }
    for i in range(grouped.num_rows):
        values = np.asarray(grouped.column("_value_list")[i].as_py(), dtype=float)
        weights = np.asarray(grouped.column("_weight_list")[i].as_py(), dtype=float)
        households, total = float(weights.sum()), float(values @ weights)
        stats["count"].append(households)
        stats["sum"].append(total)
        stats["mean"].append(total / households)
        stats["approximate_median"].append(weighted_median(values, weights))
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
