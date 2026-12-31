# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Statistics by group of households, budget of the State, winners and losers, and comparison of runs.

Each indicator is a table with one figure per row: the columns that say which figure it is
(``field_name``, the group, ``year``, ``metric``) and its ``value``. Every figure counts the
households that rows stand for (see ``data/weights.py``).
"""

from __future__ import annotations

import heapq
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.weights import (
    CONSUMPTION_UNITS,
    WEIGHT_COLUMN,
    aggregate_field,
    household_tenths,
    household_weights,
    numbers,
    weighted_median,
)
from reformlab.indicators.groups import DECILE, amounts, put_together, years
from reformlab.orchestrator.panel import is_kind
from reformlab.templates.household_policies import POLICIES, columns_by_law, state_columns

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

_STATISTICS = ("count", "mean", "median", "sum", "min", "max")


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
        """Draw a column by tenth of households."""
        from reformlab.visualization.plotting import plot_deciles

        return plot_deciles(self.table, column, metric, **style)


def statistics_by_group(
    panel: pa.Table, group: str = DECILE, *, income_field: str = "income", by_year: bool = False
) -> IndicatorResult:
    """Count, mean, median, sum, lowest and highest value of each numeric column, by group.

    ``group`` is a column of the results, or ``decile`` for tenths of ``income_field`` per
    consumption unit, each with a tenth of the households of the year.
    """
    grouped, warnings = _grouped(panel, group, income_field)
    keys = [group, "year"] if by_year else [group]
    columns = [name for name in amounts(grouped.schema) if name != group]
    order = [(key, "ascending") for key in reversed(keys)]
    rows = [
        {"field_name": column, **{key: row[key] for key in keys}, "metric": metric}
        | {"value": row[f"{column}_{metric}"]}
        for column in columns
        for row in aggregate_field(grouped, keys, column).sort_by(order).to_pylist()
        for metric in _STATISTICS
    ]
    return IndicatorResult(_table(rows, grouped, keys), warnings)


def statistics_of_groups(groups: pa.Table, group: str = DECILE) -> IndicatorResult:
    """Count, mean and sum of each amount, by group, for a run that did not keep its households."""
    together, warnings = _with_a_value(put_together(groups, group), group)
    rows = [
        {"field_name": name, group: row[group], "metric": metric, "value": value}
        for name in amounts(together.schema)
        for row in together.to_pylist()
        for metric, value in (
            ("count", round(row["households"])),
            ("mean", row[name] / row["households"]),
            ("sum", row[name]),
        )
    ]
    return IndicatorResult(_table(rows, together, [group]), warnings)


def sums(rows: pa.Table) -> pa.Table:
    """Add up each amount over all the households of one year, in a table of one row."""
    weights = household_weights(rows)
    added = {name: [float(np.nansum(numbers(rows, name) * weights))] for name in amounts(rows.schema)}
    return pa.table({"year": rows["year"][:1], **added})


def budget(
    panel: pa.Table,
    revenue_fields: Sequence[str] = (),
    cost_fields: Sequence[str] = (),
    left_out: pa.Table | None = None,
) -> IndicatorResult:
    """Revenue, cost and balance of the State each year, and their totals since the first year.

    Without fields, they are the columns that the policies of ``household_policies.py`` collect and give. The
    table of groups gives the same amounts as the one of households. ``left_out`` has the ``sums`` of the
    years that the table does not have: they only count in the totals.
    """
    if not revenue_fields and not cost_fields:
        revenue_fields, cost_fields = (
            [name for names in columns.values() for name in names]
            for columns in state_columns(panel.column_names)
        )
    if missing := [name for name in (*revenue_fields, *cost_fields) if name not in panel.column_names]:
        raise ValueError(f"The results have no column {missing}. They have {panel.column_names}")

    figures: list[dict[str, Any]] = []
    so_far = {"revenue": 0.0, "cost": 0.0, "balance": 0.0}
    others = [] if left_out is None else [years(left_out)]
    only_in_totals = set() if left_out is None else {*left_out["year"].to_pylist()}
    for year, rows in heapq.merge(years(panel), *others, key=lambda of_year: of_year[0]):
        revenue, cost = _total(rows, revenue_fields), _total(rows, cost_fields)
        of_year = {"revenue": revenue, "cost": cost, "balance": revenue - cost}
        so_far = {name: so_far[name] + value for name, value in of_year.items()}
        metrics = of_year | {f"cumulative_{name}": value for name, value in so_far.items()}
        figures += [
            {"field_name": "fiscal_summary", "year": year, "metric": metric, "value": value}
            for metric, value in metrics.items()
            if year not in only_in_totals
        ]
    return IndicatorResult(_table(figures, panel, ["year"]))


def payments(table: pa.Table, asked: Collection[str] | None = None) -> pa.Table:
    """Return what each type of policy pays to households, in EUR: one line by year, one column by type.

    A tax that gives nothing back pays nobody: it has no column. Neither has a type that the user has not
    ``asked`` for: see ``state_budget``.
    """
    paid = state_columns(table.column_names)[1]
    paid = {type_: names for type_, names in paid.items() if asked is None or type_ in asked}
    of_years = [*years(table)]
    amounts = {type_: [_total(rows, names) for _, rows in of_years] for type_, names in paid.items()}
    pay = {type_: given for type_, given in amounts.items() if any(given) or not POLICIES[type_].collects}
    return pa.table({"year": [year for year, _ in of_years], **pay})


def _total(rows: pa.Table, names: Sequence[str]) -> float:
    return sum(float(np.nansum(numbers(rows, name) * household_weights(rows))) for name in names)


def state_budget(groups: pa.Table, asked: Collection[str] | None = None) -> pa.Table:
    """Return what the State gains with the policies each year, and what adds up to it, in EUR.

    Households pay what it ``received``. What each type of policy pays to them has its own column,
    ``paid_<type>``, below zero. So has what it replaces in the law that the run is compared with,
    ``replaced_<type>``: below zero for a tax already in force, above zero for an aid. The ``change`` of the
    budget is the sum of them all: all that households lose, less what the policies add to the aid for what
    they choose, which is not in their incomes.

    ``asked`` is the types of policy that the user asked for, None for all those of the run. When households
    choose, the law of another type can still take or give something else, though nothing replaces it: a tax
    on fuel takes less from those who leave gas. This difference is ``moved_<type>``, in place of the others.
    """
    table = put_together(groups, "year")
    income = numbers(table, "income")
    fiscal = budget(groups).table.to_pylist()
    received = np.array([row["value"] for row in fiscal if row["metric"] == "revenue"])
    paid = payments(groups)
    given = {type_: 0.0 - numbers(paid, type_) for type_ in paid.column_names[1:]}  # never -0
    replaced = {type_: numbers(table, name) for type_, name in columns_by_law(table.column_names).items()}
    moved = {}
    for type_ in [] if asked is None else [type_ for type_ in replaced if type_ not in asked]:
        moved[type_] = replaced.pop(type_) + given.pop(type_, 0.0)
        if POLICIES[type_].collects:  # a run has one type of tax
            moved[type_], received = moved[type_] + received, np.zeros(len(received))
    flows = {
        "received": received,
        **{f"paid_{type_}": amounts for type_, amounts in given.items()},
        **{f"replaced_{type_}": amounts for type_, amounts in replaced.items()},
        **{f"moved_{type_}": amounts for type_, amounts in moved.items()},
    }
    flows["change"] = np.sum([*flows.values()], axis=0)
    # Added up over a whole country, incomes lose their last digits: what is left of nothing is not an amount
    lost = 1e-12 * np.abs(income)
    flows = {name: np.where(np.abs(values) <= lost, 0.0, values) for name, values in flows.items()}
    return pa.table({"year": table["year"], **flows, "change": flows["change"].round(2) + 0.0})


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
    kept |= {WEIGHT_COLUMN, CONSUMPTION_UNITS} & set(before.column_names)
    new = after.select([*keys, welfare_field]).rename_columns([*keys, "_after"])
    both = before.select(sorted(kept)).join(new, keys=keys, join_type="inner", use_threads=False)
    warnings = []
    if alone := before.num_rows + after.num_rows - 2 * both.num_rows:
        warnings.append(f"{alone} rows are in only one of the two runs: they are left out")

    grouped, left_out = _grouped(both, group, income_field)
    change = numbers(grouped, "_after") - numbers(grouped, welfare_field)
    weights = household_weights(grouped)
    groups = np.asarray(grouped[group])
    year_of = np.asarray(grouped["year"])
    rows: list[dict[str, Any]] = []
    for year in np.unique(year_of).tolist() if by_year else [None]:
        for value in np.unique(groups).tolist():
            chosen = (groups == value) & ((year_of == year) | (year is None))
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
    """Add the tenths of households if they are the groups, and leave out households without a group."""
    kept, warnings = _with_a_value(panel, income_field if group == DECILE else group)
    # The other columns that describe households are not used, and each copy of them takes memory
    kept = kept.select([field.name for field in kept.schema if field.name == group or not is_kind(field)])
    if group == DECILE:
        of_years = [rows for _, rows in years(kept)]
        tenths = [household_tenths(rows, income_field) for rows in of_years]
        kept = pa.concat_tables(of_years).append_column(DECILE, pa.array(np.concatenate(tenths)))
    return kept, warnings


def _with_a_value(table: pa.Table, source: str) -> tuple[pa.Table, list[str]]:
    """Leave out the rows that have no value in a column, and say how many."""
    if source not in table.column_names:
        raise ValueError(f"The results have no column '{source}'. They have {table.column_names}")
    column = table[source]
    if pa.types.is_dictionary(column.type):
        column = column.cast(column.type.value_type)
        table = table.set_column(table.column_names.index(source), source, column)
    known = pc.is_valid(column)
    if pa.types.is_floating(column.type):
        known = pc.and_(known, pc.is_finite(column))
    elif pa.types.is_string(column.type):
        known = pc.and_(known, pc.not_equal(pc.utf8_trim_whitespace(column), ""))
    kept = table if pc.all(known).as_py() else table.filter(known)
    if not kept.num_rows:
        raise ValueError(f"No household has a value in the column '{source}'")
    warnings = []
    if left_out := table.num_rows - kept.num_rows:
        warnings.append(f"{left_out} rows have no value in the column '{source}': they are left out")
    return kept, warnings


def _table(rows: list[dict[str, Any]], panel: pa.Table, keys: Sequence[str]) -> pa.Table:
    """Make a table of figures, whose groups have the type they have in the results."""
    types = {"field_name": pa.string(), "metric": pa.string(), "value": pa.float64()}
    types |= {key: panel.schema.field(key).type for key in keys}
    return pa.Table.from_pylist(
        rows, schema=pa.schema([(name, types[name]) for name in ("field_name", *keys, "metric", "value")])
    )
