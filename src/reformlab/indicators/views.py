# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What the charts of a run show: one flat table per view, that a chart draws without computing anything.

================  ==============================================================================
``means``         mean effect, share of income, winners and losers of each group
``spread``        what a tenth, a quarter, a half... of the households of each group stay below
``distribution``  households by amount that they gain or lose
``points``        one line per household, 2,000 at most: its standard of living and its effect
``budget``        what the State receives and gives back each year
================  ==============================================================================

Groups are the years, the tenths of households or the values of a column of the population. The effect
is the income with the policy minus the income without it, in EUR per year. Shares are in %.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.weights import (
    household_tenths,
    household_weights,
    numbers,
    sorted_by,
    weighted_quantile,
)
from reformlab.indicators.groups import (
    _ONE_CENT,
    DECILE,
    _income_without,
    group_columns,
    put_together,
    years,
)
from reformlab.indicators.tables import budget
from reformlab.interfaces.errors import GroupingRefused
from reformlab.templates.energy_voucher import ENTITLED
from reformlab.text import Text, listed

if TYPE_CHECKING:
    from reformlab.interfaces.result import SimulationResult

YEAR = "year"
MOST_POINTS = 2000
# The value that stands for all those that do not get their own colour
OTHERS = "other values"
# A chart with more colours cannot be read. Points of different groups touch each other: fewer
_MOST_COLOURS = 5
_MOST_COLOURS_OF_POINTS = 4
_QUANTILES = {"p10": 0.10, "p25": 0.25, "p50": 0.50, "p75": 0.75, "p90": 0.90}
_ABOUT_AS_MANY_BANDS = 12
_MOST_BANDS = 60


@dataclass(frozen=True)
class View:
    """The table of a chart, and what its reader must know: rows read, households left out of the frame."""

    table: pa.Table
    about: Mapping[str, Any] = field(default_factory=dict)


def view_of(
    result: SimulationResult,
    name: str,
    by: Sequence[str] = (),
    year: int | None = None,
    step: float | None = None,
) -> View:
    """Return a view of a run by at most two groups, for one year: the first one if none is given.

    By ``year``, or for the ``budget``, it has every year. The second group of ``means`` and
    ``spread``, and the only one of ``distribution`` and ``points``, gives the colours: the values
    that few households have are put together. ``step`` is the width of the bands of
    ``distribution``: two runs can only be compared with the same one. Default: a round one.

    Raises:
        GroupingRefused: If the view cannot be read by these groups.
        HouseholdsNotKept: If it needs every household and the run only kept its groups.
        ValueError: If the results have no income, or none for this year.
    """
    draw, most_groups, needs_households = _VIEWS[name]
    if name == "distribution":
        draw = partial(_distribution, step=step)
    if name == "budget":
        from reformlab.investment import STATE, recorded_aid  # it reads the groups of this package

        aid = recorded_aid(result.manifest.assumptions).get(STATE, {})
        draw = partial(_budget, aid={year: row["cost"][0] for year, row in aid.items()})
    by = tuple(by) or ((YEAR,) if name in ("means", "spread") else ())
    _check_groups(result, name, by, most_groups)
    if YEAR in by or name == "budget":
        year = None
    elif year is None:
        year = pc.min(_table_of(result)[YEAR]).as_py()
    if needs_households:
        return draw(_households(result.households(needs_households).table, by, year), by)
    return draw(_only(result.by_group(*(column for column in by if column != YEAR)), year), by)


def _check_groups(result: SimulationResult, name: str, by: Sequence[str], most: int) -> None:
    possible = [YEAR, DECILE] if name in ("means", "spread") else []
    possible += group_columns(_table_of(result).schema)
    if len(by) > most or len(set(by)) < len(by) or not set(by) <= set(possible):
        given = listed(by)
        names = listed(possible)
        raise GroupingRefused(
            Text(f"This view cannot be read by {given.en}", f"Cette vue ne peut pas se lire par {given.fr}"),
            Text(
                f"It takes at most {most} of these groups, each once: {names.en}"
                if most
                else "It has no groups",
                f"Elle accepte au plus {most} de ces groupes, chacun une fois : {names.fr}"
                if most
                else "Elle n'a pas de groupes",
            ),
            Text("Choose other groups", "Choisissez d'autres groupes"),
        )


def _table_of(result: SimulationResult) -> pa.Table:
    """Return the most detailed table that the run kept, or say that it has none."""
    return (
        result.groups
        if result.panel_output is None and result.groups is not None
        else result.households().table
    )


def _only(table: pa.Table, year: int | None) -> pa.Table:
    if year is None:
        return table
    kept = table.filter(pc.equal(table[YEAR], year))
    if not kept.num_rows:
        raise ValueError(Text(f"The run has no year {year}", f"La simulation n'a pas d'année {year}"))
    return kept


def _households(panel: pa.Table, by: Sequence[str], year: int | None) -> pa.Table:
    """Return the households that stand for someone: their groups, what sorts them and what they gain."""
    of_years = []
    for _, rows in years(_only(panel, year)):
        weights = household_weights(rows)
        effect = numbers(rows, "disposable_income") - numbers(rows, _income_without(rows))
        if not np.all(np.isfinite(effect[weights > 0])):
            raise ValueError(Text("Some households have no income", "Des ménages n'ont pas de revenu"))
        table = rows.select(["household_id", YEAR])
        for name in set(by) - {YEAR, DECILE}:
            table = table.append_column(name, _plain(rows[name]))
        if DECILE in by:
            table = table.append_column(DECILE, pa.array(household_tenths(rows)))
        amounts = {"sorted_by": sorted_by(rows), "effect": effect, "households": weights}
        for name, values in amounts.items():
            table = table.append_column(name, pa.array(values))
        of_years.append(table.filter(pa.array(weights > 0)))
    return pa.concat_tables(of_years)


def _means(groups: pa.Table, by: Sequence[str]) -> View:
    groups, about = _with_few_colours(groups, by[1:])
    table = put_together(groups, *by)
    households, before = numbers(table, "households"), numbers(table, _income_without(table))
    total = numbers(table, "disposable_income") - before
    winners, losers = (100 * numbers(table, name) / households for name in ("winners", "losers"))
    share = np.divide(100 * total, before, out=np.full(len(total), np.nan), where=before > 0)
    figures = {
        "rows": numbers(table, "rows").astype(np.int64),
        "households": households.round().astype(np.int64),
        "mean_income": before / households,
        "mean_effect": total / households,
        "share_of_income": pa.array(share, from_pandas=True),
        "losers": losers,
        "unchanged": (100 - winners - losers).round(9),
        "winners": winners,
    }
    if ENTITLED in table.column_names:
        figures["entitled"] = 100 * numbers(table, ENTITLED) / households
    return View(_table(table.select(list(by)), figures), about)


def _spread(households: pa.Table, by: Sequence[str]) -> View:
    rows_read = households.num_rows
    households, about = _with_few_colours(households, by[1:])
    effect, weights = numbers(households, "effect"), numbers(households, "households")
    keys, members = _groups(households, by)
    figures: dict[str, list[Any]] = {"rows": [], "households": [], **{name: [] for name in _QUANTILES}}
    for rows in members:
        figures["rows"].append(len(rows))
        figures["households"].append(round(weights[rows].sum()))
        amounts = _below(effect[rows], weights[rows], *_QUANTILES.values())
        for name, amount in zip(_QUANTILES, amounts, strict=True):
            figures[name].append(amount)
    return View(_table(keys, figures), about | {"rows": rows_read})


def _distribution(households: pa.Table, by: Sequence[str], step: float | None = None) -> View:
    """Count households by band of amounts. Those whose income does not change have their own band."""
    households, about = _with_few_colours(households, by)
    effect, weights = numbers(households, "effect"), numbers(households, "households")
    unchanged = np.abs(effect) <= _ONE_CENT
    edges = _edges(effect[~unchanged], weights[~unchanged], step)
    # The bands from the greatest loss to the greatest gain; the first and the last have no limit
    bands: list[tuple[float | None, float | None]] = [
        (low, high)
        for low, high in zip([None, *edges], [*edges, None], strict=True)
        if low is not None or high is not None
    ]
    of_band = np.searchsorted(edges, effect, side="right")
    if unchanged.any():
        middle = edges.index(0.0) + 1 if 0.0 in edges else 0
        of_band[of_band >= middle] += 1
        of_band[unchanged] = middle
        bands.insert(middle, (0.0, 0.0))
    keys, members = _groups(households, by) if by else (pa.table({}), [np.arange(len(effect))])
    total = weights.sum()
    counts = np.array([np.bincount(of_band[rows], weights[rows], len(bands)) for rows in members])
    lines = [(band, group) for band in range(len(bands)) for group in range(len(members))]
    figures = {
        "band": [band + 1 for band, _ in lines],
        "from": [bands[band][0] for band, _ in lines],
        "to": [bands[band][1] for band, _ in lines],
        "households": [round(counts[group, band]) for band, group in lines],
        "share": [100 * counts[group, band] / total for band, group in lines],
    }
    # A first or last band that nobody is in says nothing
    used = counts.sum(axis=0) > 0
    first, last = int(np.argmax(used)), len(used) - 1 - int(np.argmax(used[::-1]))
    kept = pa.array([first <= band <= last for band, _ in lines])
    groups = keys.take([group for _, group in lines]) if by else keys
    about |= {"rows": households.num_rows, "step": edges[1] - edges[0] if len(edges) > 1 else None}
    return View(_table(groups, figures).filter(kept), about)


def _edges(effect: np.ndarray, weights: np.ndarray, step: float | None) -> list[float]:
    """Return round amounts, zero among them, that cut nearly all the households.

    They are ``step`` apart. Default: what makes about 12 bands.
    """
    if not len(effect):
        return []
    low, high = _below(effect, weights, 0.01, 0.99)
    low, high = min(low, 0.0), max(high, 0.0)
    if step is None:
        rough = max(high - low, 1.0) / _ABOUT_AS_MANY_BANDS
        size = 10.0 ** math.floor(math.log10(rough))
        step = next(size * times for times in (1, 2, 5, 10) if size * times >= rough)
    elif high - low > _MOST_BANDS * step:
        raise ValueError(
            Text(
                f"Bands of {step:g} euros would be too many: {_MOST_BANDS} at most",
                f"Des tranches de {step:g} euros seraient trop nombreuses : {_MOST_BANDS} au plus",
            )
        )
    first, last = math.ceil(low / step - 1e-9), math.floor(high / step + 1e-9)
    return [step * i for i in range(min(first, 0), max(last, 0) + 1)]


def _points(households: pa.Table, by: Sequence[str]) -> View:
    """Return every household when there are few, else some of them, always the same.

    They are then met at regular steps along the households, sorted: each stands for as many of them.
    """
    households, about = _with_few_colours(households, by, _MOST_COLOURS_OF_POINTS)
    place, effect, weights = (numbers(households, name) for name in ("sorted_by", "effect", "households"))
    # The 1 % highest and lowest would push all the others in a corner of the chart
    (richest,), (least, most) = _below(place, weights, 0.99), _below(effect, weights, 0.005, 0.995)
    inside = (place <= richest) & (effect >= least) & (effect <= most)
    outside = 100 * float(weights[~inside].sum() / weights.sum())
    rows = np.flatnonzero(inside)
    stands_for = weights[rows]
    if len(rows) > MOST_POINTS:
        order = rows[np.lexsort((effect[rows], place[rows]))]
        along = np.cumsum(weights[order])
        steps = (np.arange(MOST_POINTS) + 0.5) * along[-1] / MOST_POINTS
        met = np.bincount(order[np.searchsorted(along, steps)])
        rows = np.flatnonzero(met)
        stands_for = met[rows] * along[-1] / MOST_POINTS
        about["drawn"] = len(rows)
    drawn = households.take(rows)
    figures = {"sorted_by": place[rows], "effect": effect[rows], "households": stands_for}
    about |= {"rows": households.num_rows, "outside": outside}
    return View(_table(drawn.select(["household_id", YEAR, *by]), figures), about)


def _budget(groups: pa.Table, by: Sequence[str], aid: Mapping[int, float] = {}) -> View:  # noqa: B006
    """Return what households pay and get back each year, and what the State gains with the policy.

    ``aid`` is what the policies add each year to the aid for what households choose. It is not in their
    incomes.
    """
    figures: dict[str, dict[int, float]] = {"revenue": {}, "cost": {}}
    for row in budget(groups).table.to_pylist():
        if row["metric"] in figures:
            figures[row["metric"]][row[YEAR]] = row["value"]
    table = put_together(groups, YEAR)
    of_years = table[YEAR].to_pylist()
    # What households gain is what the State loses, and the other way round
    change = numbers(table, _income_without(table)) - numbers(table, "disposable_income")
    paid: dict[str, Any] = {
        "received": [figures["revenue"].get(year) for year in of_years],
        "given_back": [figures["cost"].get(year) for year in of_years],
        "change": change,
    }
    if any(aid.values()):
        paid["aid"] = np.array([aid[year] for year in of_years])
        paid["change"] = change - paid["aid"]
    return View(_table(table.select([YEAR]), paid))


# How each view is made, how many groups it takes, and what it is called if it needs every household
_VIEWS: dict[str, tuple[Callable[[pa.Table, Sequence[str]], View], int, Text | None]] = {
    "means": (_means, 2, None),
    "spread": (_spread, 2, Text("The spread within a group", "La dispersion dans un groupe")),
    "distribution": (_distribution, 1, Text("The number by amount", "La répartition des montants")),
    "points": (_points, 1, Text("One point per row", "Un point par ligne")),
    "budget": (_budget, 0, None),
}


def _below(values: np.ndarray, weights: np.ndarray, *shares: float) -> list[float]:
    """Return the values that these shares of the households stay below."""
    return [weighted_quantile(values, weights, share) or 0.0 for share in shares]


def _table(keys: pa.Table, figures: Mapping[str, Any]) -> pa.Table:
    for name, values in figures.items():
        values = values if isinstance(values, pa.Array) else pa.array(values)
        keys = keys.append_column(name, values) if keys.num_columns else pa.table({name: values})
    return keys


def _groups(table: pa.Table, by: Sequence[str]) -> tuple[pa.Table, list[np.ndarray]]:
    """Return the groups of a table, in order, and the rows of each."""
    numbered = table.select(list(by)).append_column("_row", pa.array(np.arange(table.num_rows)))
    # One thread: the rows of a group stay in order
    grouped = numbered.group_by(list(by), use_threads=False).aggregate([("_row", "list")])
    grouped = grouped.sort_by([(name, "ascending") for name in by])
    rows = grouped["_row_list"].combine_chunks()
    limits = rows.offsets.to_numpy()
    values = rows.values.to_numpy()
    return grouped.select(list(by)), [values[a:b] for a, b in zip(limits, limits[1:], strict=False)]


def _plain(column: pa.ChunkedArray) -> pa.ChunkedArray:
    return column.cast(column.type.value_type) if pa.types.is_dictionary(column.type) else column


def _with_few_colours(
    table: pa.Table, by: Sequence[str], most: int = _MOST_COLOURS
) -> tuple[pa.Table, dict[str, Any]]:
    """Put together the values of the column that gives the colours, when it has too many of them.

    Years and tenths are not added up: the first, the middle and the last one stay.
    """
    for name in by:
        column = table[name]
        counted = pa.table({name: column, "n": table["households"]}).group_by(name).aggregate([("n", "sum")])
        values = counted.sort_by([("n_sum", "descending"), (name, "ascending")])[name].to_pylist()
        if len(values) <= most:
            continue
        if name in (YEAR, DECILE):
            ordered = sorted(values)
            shown = [ordered[0], ordered[(len(ordered) - 1) // 2], ordered[-1]]
            return table.filter(pc.is_in(column, value_set=pa.array(shown))), {"shown": shown}
        kept = pc.is_in(column, value_set=pa.array(values[: most - 1], column.type))
        colours = pc.if_else(kept, column.cast(pa.string()), OTHERS)
        table = table.set_column(table.column_names.index(name), name, colours)
        return table, {"put_together": len(values) - most + 1}
    return table, {}
