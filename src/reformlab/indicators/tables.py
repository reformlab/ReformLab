# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Statistics by group of households, budget of the State, winners and losers, and comparison of runs.

Each indicator is a table with one figure per row: the columns that say which figure it is
(``field_name``, the group, ``year``, ``metric``) and its ``value``. Every figure counts the
households that rows stand for (see ``data/weights.py``).
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.weights import (
    WEIGHT_COLUMN,
    aggregate_field,
    household_weights,
    weighted_deciles,
    weighted_median,
)

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

# The group of households that is computed from their income, instead of read from a column.
DECILE = "decile"

_STATISTICS = ("count", "mean", "median", "sum", "min", "max")
_REVENUE_ENDINGS = ("_revenue", "_tax", "_levy", "_duty")
_COST_ENDINGS = ("redistribution",)  # what the State gives back to households


@dataclass(frozen=True)
class IndicatorResult:
    """A table of figures, and what a reader should know about the households left out."""

    table: pa.Table
    warnings: list[str] = field(default_factory=list)

    def export_csv(self, path: str | Path) -> Path:
        """Write the table to a CSV file."""
        import pyarrow.csv as pa_csv

        pa_csv.write_csv(self.table, path)
        return Path(path)

    def export_parquet(self, path: str | Path) -> Path:
        """Write the table to a Parquet file."""
        import pyarrow.parquet as pq

        pq.write_table(self.table, path)
        return Path(path)

    def plot_deciles(self, column: str, metric: str = "mean", **style: Any) -> tuple[Figure, Axes]:
        """Draw a column by tenth of income."""
        from reformlab.visualization.plotting import plot_deciles

        return plot_deciles(self.table, column, metric, **style)


def statistics_by_group(
    panel: pa.Table, group: str = DECILE, *, income_field: str = "income", by_year: bool = False
) -> IndicatorResult:
    """Count, mean, median, sum, lowest and highest value of each numeric column, by group.

    ``group`` is a column of the results, or ``decile`` for tenths of
    ``income_field``, each with a tenth of the households of the year.
    """
    grouped, warnings = _grouped(panel, group, income_field)
    keys = [group, "year"] if by_year else [group]
    identifiers = {"household_id", "year", group, WEIGHT_COLUMN}
    columns = sorted(
        column.name
        for column in grouped.schema
        if column.name not in identifiers
        and (pa.types.is_floating(column.type) or pa.types.is_integer(column.type))
    )
    order = [(key, "ascending") for key in reversed(keys)]
    rows = [
        {"field_name": column, **{key: row[key] for key in keys}, "metric": metric}
        | {"value": row[f"{column}_{metric}"]}
        for column in columns
        for row in aggregate_field(grouped, keys, column).sort_by(order).to_pylist()
        for metric in _STATISTICS
    ]
    return IndicatorResult(_table(rows, grouped, keys), warnings)


def budget(
    panel: pa.Table, revenue_fields: Sequence[str] = (), cost_fields: Sequence[str] = ()
) -> IndicatorResult:
    """Revenue, cost and balance of the State each year, and their totals since the first year.

    Without fields, taxes are revenue and what is given back to households is a cost.
    """
    if not revenue_fields and not cost_fields:
        revenue_fields = [name for name in panel.column_names if name.endswith(_REVENUE_ENDINGS)]
        cost_fields = [name for name in panel.column_names if name.endswith(_COST_ENDINGS)]
    if missing := [name for name in (*revenue_fields, *cost_fields) if name not in panel.column_names]:
        raise ValueError(f"The results have no column {missing}. They have {panel.column_names}")

    def total(rows: pa.Table, names: Sequence[str]) -> float:
        return sum(float(np.nansum(_numbers(rows, name) * household_weights(rows))) for name in names)

    figures: list[dict[str, Any]] = []
    so_far = {"revenue": 0.0, "cost": 0.0, "balance": 0.0}
    for year, rows in _years(panel):
        revenue, cost = total(rows, revenue_fields), total(rows, cost_fields)
        of_year = {"revenue": revenue, "cost": cost, "balance": revenue - cost}
        so_far = {name: so_far[name] + value for name, value in of_year.items()}
        metrics = of_year | {f"cumulative_{name}": value for name, value in so_far.items()}
        figures += [
            {"field_name": "fiscal_summary", "year": year, "metric": metric, "value": value}
            for metric, value in metrics.items()
        ]
    return IndicatorResult(_table(figures, panel, ["year"]))


def winners_and_losers(
    before: pa.Table,
    after: pa.Table,
    group: str = DECILE,
    *,
    welfare_field: str = "disposable_income",
    income_field: str = "income",
    threshold: float = 0.0,
    by_year: bool = False,
) -> IndicatorResult:
    """Households that gain or lose with the second run, by group, and how much.

    A household wins when ``welfare_field`` grows by more than ``threshold``, and loses when it
    falls by more. Groups, incomes and weights are those of the first run.
    """
    keys = ["household_id", "year"]
    kept = {*keys, welfare_field, income_field if group == DECILE else group}
    for name, panel in (("first", before), ("second", after)):
        needed = kept if name == "first" else {*keys, welfare_field}
        if missing := sorted(needed - set(panel.column_names)):
            raise ValueError(f"The {name} run has no column {missing}")
        if panel.select(keys).group_by(keys).aggregate([]).num_rows < panel.num_rows:
            raise ValueError(f"The {name} run has the same household_id several times in a year")
    if WEIGHT_COLUMN in before.column_names:
        kept.add(WEIGHT_COLUMN)
    new = after.select([*keys, welfare_field]).rename_columns([*keys, "_after"])
    both = before.select(sorted(kept)).join(new, keys=keys, join_type="inner", use_threads=False)
    warnings = []
    if alone := before.num_rows + after.num_rows - 2 * both.num_rows:
        warnings.append(f"{alone} rows are in only one of the two runs: they are left out")

    grouped, left_out = _grouped(both, group, income_field)
    change = _numbers(grouped, "_after") - _numbers(grouped, welfare_field)
    weights = household_weights(grouped)
    groups = np.asarray(grouped[group].to_pylist())
    years = np.asarray(grouped["year"])
    rows: list[dict[str, Any]] = []
    for year in np.unique(years).tolist() if by_year else [None]:
        for value in np.unique(groups).tolist():
            chosen = (groups == value) & ((years == year) | (year is None))
            if not chosen.any():
                continue
            chosen &= np.isfinite(change)
            which = {group: value} | ({"year": year} if by_year else {})
            rows += [
                {"field_name": welfare_field, **which, "metric": metric, "value": figure}
                for metric, figure in _changes(change[chosen], weights[chosen], threshold).items()
            ]
    keys = [group, "year"] if by_year else [group]
    return IndicatorResult(_table(rows, grouped, keys), warnings + left_out)


def _changes(change: np.ndarray, weights: np.ndarray, threshold: float) -> dict[str, float | None]:
    """Count winners and losers in one group, and sum up their gains and losses."""

    def households(chosen: np.ndarray) -> float:
        return float(weights[chosen].sum())

    winners, losers = change > threshold, change < -threshold
    gains, losses = change > 0, change < 0
    gained, lost = float(change[gains] @ weights[gains]), float(-change[losses] @ weights[losses])
    return {
        "winner_count": round(households(winners)),
        "loser_count": round(households(losers)),
        "neutral_count": round(households(~(winners | losers))),
        "mean_gain": gained / households(gains) if households(gains) else 0.0,
        "mean_loss": lost / households(losses) if households(losses) else 0.0,
        "median_change": weighted_median(change, weights),
        "total_gain": gained,
        "total_loss": lost,
        "net_change": gained - lost,
    }


def side_by_side(tables: Mapping[str, pa.Table], baseline: str | None = None) -> pa.Table:
    """Put the same indicator of several runs in one table, with one column of values per run.

    With a ``baseline``, each other run also has a column ``delta_...``: its value minus the one
    of the baseline. A figure that a run does not have is null.
    """
    keys = [name for name in next(iter(tables.values())).column_names if name != "value"]
    if taken := sorted(label for label in tables if label in keys or label.startswith("delta_")):
        raise ValueError(f"These names cannot be compared, the table has columns with them: {taken}")
    found: dict[tuple[Any, ...], dict[str, float | None]] = {}
    for label, table in tables.items():
        for row in table.to_pylist():
            found.setdefault(tuple(row[key] for key in keys), {})[label] = row["value"]
    columns: dict[str, list[Any]] = {key: [which[i] for which in found] for i, key in enumerate(keys)}
    columns |= {label: [values.get(label) for values in found.values()] for label in tables}
    if baseline is not None:
        for label in tables:
            if label != baseline:
                pairs = zip(columns[label], columns[baseline], strict=True)
                columns[f"delta_{label}"] = [None if None in pair else pair[0] - pair[1] for pair in pairs]
    return pa.table(columns)


def _grouped(panel: pa.Table, group: str, income_field: str) -> tuple[pa.Table, list[str]]:
    """Add the tenths of income if they are the groups, and leave out households without a group."""
    source = income_field if group == DECILE else group
    if source not in panel.column_names:
        raise ValueError(f"The results have no column '{source}'. They have {panel.column_names}")
    column = panel[source]
    known = pc.is_valid(column)
    if group == DECILE or pa.types.is_floating(column.type):
        known = pc.and_(known, pc.is_finite(pc.cast(column, pa.float64())))
    elif pa.types.is_string(column.type):
        known = pc.and_(known, pc.not_equal(pc.utf8_trim_whitespace(column), ""))
    kept = panel.filter(known)
    if not kept.num_rows:
        raise ValueError(f"No household has a value in the column '{source}'")
    warnings = []
    if left_out := panel.num_rows - kept.num_rows:
        warnings.append(f"{left_out} rows have no value in the column '{source}': they are left out")
    if group == DECILE:
        years = [rows for _, rows in _years(kept)]
        tenths = [weighted_deciles(_numbers(rows, source), household_weights(rows)) for rows in years]
        kept = pa.concat_tables(years).append_column(DECILE, pa.array(np.concatenate(tenths)))
    return kept, warnings


def _years(panel: pa.Table) -> Iterator[tuple[int, pa.Table]]:
    """Give the rows of each year, in order."""
    for year in sorted(pc.unique(panel["year"]).to_pylist()):
        yield year, panel.filter(pc.equal(panel["year"], year))


def _numbers(table: pa.Table, name: str) -> np.ndarray:
    """Return a column as numbers, NaN where it is empty."""
    try:
        return np.asarray(pc.cast(table[name], pa.float64()).to_numpy(), dtype=float)
    except pa.ArrowInvalid as exc:
        raise ValueError(f"The column '{name}' does not hold numbers") from exc


def _table(rows: list[dict[str, Any]], panel: pa.Table, keys: Sequence[str]) -> pa.Table:
    """Make a table of figures, whose groups have the type they have in the results."""
    types = {"field_name": pa.string(), "metric": pa.string(), "value": pa.float64()}
    types |= {key: panel.schema.field(key).type for key in keys}
    return pa.Table.from_pylist(
        rows, schema=pa.schema([(name, types[name]) for name in ("field_name", *keys, "metric", "value")])
    )
