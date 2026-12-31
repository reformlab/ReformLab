# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What the charts of a run show: one flat table per view, that a chart draws without computing anything.

================  ==============================================================================
``means``         mean effect, share of income, winners, losers and those entitled to a voucher, by group
``spread``        what a tenth, a quarter, a half... of the households of each group stay below
``distribution``  households by amount that they gain or lose
``points``        one line per household, 2,000 at most: its standard of living and its effect
``aid``           who receives the aid for what households choose: one line for each group and payer
``owned``         what households own, such as electric cars: one line for each group and thing
``budget``        what the State gains each year, and the amounts that add up to it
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
    DECILE,
    ONE_CENT,
    changes,
    group_columns,
    group_households,
    outcomes,
    put_together,
    years,
)
from reformlab.indicators.tables import payments, state_budget
from reformlab.interfaces.errors import GroupingRefused
from reformlab.orchestrator.panel import own_columns, things_owned
from reformlab.templates.household_policies import (
    as_columns,
    name_counts,
    name_laws,
    name_payments,
    types_asked,
)
from reformlab.templates.purchase_aid import AID_RECEIVED, BUYERS
from reformlab.text import Text, listed

if TYPE_CHECKING:
    from reformlab.interfaces.result import SimulationResult

YEAR = "year"
MOST_POINTS = 2000
# The value that stands for all those that do not get their own colour
OTHERS = "other values"
# A chart with more colours cannot be read
_MOST_COLOURS = 5
# A group of fewer rows says little. Eurostat does not publish the figures of its survey on income that rest
# on fewer than 20 observations: https://ec.europa.eu/eurostat/cache/metadata/EN/ilc_sieusilc.htm, 7.2
FEW_ROWS = 20
# A column says more than the tenths when its groups explain so much more of the variance of the effect
_CLEARLY = 0.05
_QUANTILES = {"p10": 0.10, "p25": 0.25, "p50": 0.50, "p75": 0.75, "p90": 0.90}
_ABOUT_AS_MANY_BANDS = 12
_MOST_BANDS = 60
Bands = tuple[float, float, float]  # the lowest limit, the highest one, and what separates two of them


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
    bands: Bands | None = None,
    policies: Sequence[Mapping[str, Any]] | None = None,
) -> View:
    """Return a view of a run by at most two groups, for one year: the first one if none is given.

    By ``year``, or for the ``budget``, it has every year. The second group of ``means`` and
    ``spread``, and the only one of ``distribution`` and ``points``, gives the colours: the values
    that few households have are put together. ``bands`` gives the amounts of ``distribution``: two runs
    can only be compared with the same ones. Default: round ones. ``policies`` are those that the user
    asked for, with their ``name``, ``policy_type`` and ``parameters``: see ``state_budget``.

    Raises:
        GroupingRefused: If the view cannot be read by these groups.
        HouseholdsNotKept: If it needs every household and the run only kept its groups.
        ValueError: If the results have no income, or none for this year.
    """
    draw, most_groups, needs_households = _VIEWS[name]
    if name == "distribution":
        draw = partial(_distribution, bands=bands)
    if name == "budget":
        draw = partial(_budget, policies=policies)
    if name == "means":
        draw = partial(_means, policies=policies or ())
    by = tuple(by) or ((YEAR,) if name in _BY_YEAR else ())
    _check_groups(result, name, by, most_groups)
    whole = _table_of(result)
    if YEAR in by or name == "budget":
        year = None
    elif year is None:
        year = pc.min(whole[YEAR]).as_py()
    about: dict[str, Any] = {}
    if needs_households:
        table = _households(result.households(needs_households).table, by, year)
        about["rows"] = round(numbers(table, "rows").sum())
    else:
        table = _only(result.by_group(*(column for column in by if column != YEAR)), year)
    if 0 < len(by) == most_groups and name not in ("aid", "owned"):  # there, colours are payers and things
        table, colours = _with_few_colours(table, by[-1], whole)
        about |= colours
    if name == "means" and by == (DECILE,) and result.panel_output is not None:
        about |= _depends_more_on(whole, year)
    view = draw(table, by)
    return View(view.table, {**about, **view.about})


def _check_groups(result: SimulationResult, name: str, by: Sequence[str], most: int) -> None:
    possible = [YEAR, DECILE] if name in _BY_YEAR else []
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
    """Return the households that stand for someone: their groups, what sorts them and what they gain.

    One that may not claim an aid has a line for each of its ``outcomes``, whose ``rows`` add up to 1.
    """
    of_years = []
    for _, rows in years(_only(panel, year)):
        weights, possible = household_weights(rows), outcomes(rows)
        if not all(np.all(np.isfinite(effect[weights > 0])) for effect, _ in possible):
            raise ValueError(Text("Some households have no income", "Des ménages n'ont pas de revenu"))
        table = rows.select(["household_id", YEAR])
        for name in set(by) - {YEAR, DECILE}:
            table = table.append_column(name, _plain(rows[name]))
        if DECILE in by:
            table = table.append_column(DECILE, pa.array(household_tenths(rows)))
        place = sorted_by(rows)
        for effect, chance in possible:
            of_whom = weights * chance
            figures = {"sorted_by": place, "effect": effect, "households": of_whom, "rows": chance}
            of_years.append(_table(table, figures).filter(pa.array(of_whom > 0)))
    return pa.concat_tables(of_years)


def _means(groups: pa.Table, by: Sequence[str], policies: Sequence[Mapping[str, Any]]) -> View:
    table = changes(groups, *by)
    households, effect = numbers(table, "households"), numbers(table, "mean_effect")
    winners, losers = (100 * numbers(table, name) / households for name in ("winners", "losers"))
    before = numbers(table, "mean_income")
    figures = {
        "households": households.round().astype(np.int64),
        "mean_income": before,
        "mean_effect": effect,
        "share_of_income": _over(100 * effect, before),
        "households_losing": numbers(table, "losers").round().astype(np.int64),
        "losers": losers,
        "unchanged": (100 - winners - losers).round(9) + 0.0,  # never -0
        "winners": winners,
    }
    if "entitled" in table.column_names:
        figures["entitled"] = 100 * numbers(table, "entitled") / households
    counts = name_counts(table.column_names, policies)
    figures |= {name: 100 * numbers(table, name) / households for name in counts}
    about = {"few_rows": FEW_ROWS, "counts": as_columns(counts)}
    return View(_table(table.select([*by, "rows"]), figures), about)


def _depends_more_on(panel: pa.Table, year: int | None) -> dict[str, Any]:
    """Say which column of the population tells the effect better than the tenths do, if one clearly does.

    Its groups explain more of the differences between households: at least ``_CLEARLY`` of their variance
    on top of what the tenths explain. The gap between the highest and the lowest group would not do: it
    grows with the number of groups, even made at random.
    """
    columns = [DECILE, *group_columns(panel.schema)]
    households = _households(panel, columns, year)
    tenths, _ = _explained(households, DECILE, few_rows=1)
    shares = {name: _explained(households, name, FEW_ROWS) for name in columns[1:]}
    sure = {name: share - luck for name, (share, luck) in shares.items()}
    best = max(sure, key=lambda name: sure[name], default=DECILE)
    if sure.get(best, 0.0) < max(tenths, 0.0) + _CLEARLY:
        return {}
    groups = changes(group_households(_only(panel, year), [best]), best)
    means = numbers(groups.filter(pc.greater_equal(groups["rows"], FEW_ROWS)), "mean_effect")
    return {"depends_more_on": {"column": best, "lowest": float(means.min()), "highest": float(means.max())}}


def _explained(households: pa.Table, name: str, few_rows: int) -> tuple[float, float]:
    """Return the share of the variance of the effect that lies between groups, and how much luck can add.

    The share is corrected for their number: it is zero on average for groups made at random. Luck is three
    standard deviations of what such groups give. Those of fewer rows than ``few_rows`` count as unexplained.
    """
    effect, weights = numbers(households, "effect"), numbers(households, "households")
    group = np.asarray(households[name].combine_chunks().dictionary_encode("encode").indices)
    known = np.bincount(group, numbers(households, "rows")).round() >= few_rows
    away = effect - np.average(effect, weights=weights)
    whole, held = weights @ away**2, np.bincount(group, weights)[known]
    between = (np.bincount(group, weights * away)[known] ** 2 / held).sum()
    # What one group adds by chance, as a number of households: 1 with equal weights, more without
    chance = np.bincount(group, weights**2)[known] / held
    left = weights.sum() - chance.sum()
    if known.sum() < 2 or whole <= 0 or left <= 0:
        return 0.0, 0.0
    within = (whole - between) / left
    expected = within * (chance.sum() - weights @ weights / weights.sum())
    return (between - expected) / whole, 3 * within * math.sqrt(2 * (chance**2).sum()) / whole


def _spread(households: pa.Table, by: Sequence[str]) -> View:
    effect, weights = numbers(households, "effect"), numbers(households, "households")
    keys, members = _groups(households, by)
    figures: dict[str, list[Any]] = {"rows": [], "households": [], **{name: [] for name in _QUANTILES}}
    for rows in members:
        figures["rows"].append(round(numbers(households, "rows")[rows].sum()))
        figures["households"].append(round(weights[rows].sum()))
        amounts = _below(effect[rows], weights[rows], *_QUANTILES.values())
        for name, amount in zip(_QUANTILES, amounts, strict=True):
            figures[name].append(amount)
    return View(_table(keys, figures), {"few_rows": FEW_ROWS})


def _distribution(households: pa.Table, by: Sequence[str], bands: Bands | None = None) -> View:
    """Count households by band of amounts, from the greatest loss to the greatest gain.

    A band holds its amount that is nearest to zero, not the other one: 50 to less than 100 EUR, gained
    or lost. The first and the last have no limit. Those whose income does not change have their own.
    """
    effect, weights = numbers(households, "effect"), numbers(households, "households")
    unchanged = np.abs(effect) <= ONE_CENT
    edges = _edges(effect[~unchanged], weights[~unchanged], bands)
    zero = edges.index(0.0) + 1 if edges else 0
    limits = [*zip([None, *edges], [*edges, None], strict=True)] if edges else []
    limits.insert(zero, (0.0, 0.0))
    cents = effect.round(2)
    of_band = np.where(
        effect < 0,
        np.searchsorted(edges, cents, side="left"),
        np.searchsorted(edges, cents, side="right") + 1,
    )
    of_band[unchanged] = zero
    keys, members = _groups(households, by) if by else (pa.table({}), [np.arange(len(effect))])
    total = weights.sum()
    counts = np.array([np.bincount(of_band[rows], weights[rows], len(limits)) for rows in members])
    lines = [(band, group) for band in range(len(limits)) for group in range(len(members))]
    figures = {
        "band": [band + 1 for band, _ in lines],
        "from": [limits[band][0] for band, _ in lines],
        "to": [limits[band][1] for band, _ in lines],
        "households": [round(counts[group, band]) for band, group in lines],
        "share": [100 * counts[group, band] / total for band, group in lines],
    }
    groups = keys.take([group for _, group in lines]) if by else keys
    used = (edges[0], edges[-1], edges[1] - edges[0]) if len(edges) > 1 else None
    return View(_table(groups, figures), {"bands": used})


def _edges(effect: np.ndarray, weights: np.ndarray, bands: Bands | None) -> list[float]:
    """Return round amounts, zero among them. Default: they make about 12 bands of nearly all households."""
    if bands is not None:
        low, high, step = bands
        if high - low > _MOST_BANDS * step:
            raise ValueError(
                Text(
                    f"Bands of {step:g} euros would be too many: {_MOST_BANDS} at most",
                    f"Des tranches de {step:g} euros seraient trop nombreuses : {_MOST_BANDS} au plus",
                )
            )
    elif len(effect):
        low, high = _below(effect, weights, 0.01, 0.99)
        rough = max(max(high, 0.0) - min(low, 0.0), 1.0) / _ABOUT_AS_MANY_BANDS
        size = 10.0 ** math.floor(math.log10(rough))
        step = next(size * times for times in (1, 2, 5, 10) if size * times >= rough)
    else:
        return []
    first, last = math.ceil(low / step - 1e-9), math.floor(high / step + 1e-9)
    # 0.3, not 0.30000000000000004: an amount of 0.30 is then in the right band
    return [round(step * i, 9) for i in range(min(first, 0), max(last, 0) + 1)]


def _points(households: pa.Table, by: Sequence[str]) -> View:
    """Return every household when there are few, else some of them, always the same.

    They are then met at regular steps along the households, sorted: each stands for as many of them.
    """
    place, effect, weights = (numbers(households, name) for name in ("sorted_by", "effect", "households"))
    # The 1 % highest and lowest would push all the others in a corner of the chart
    (richest,), (least, most) = _below(place, weights, 0.99), _below(effect, weights, 0.005, 0.995)
    inside = (place <= richest) & (effect >= least) & (effect <= most)
    outside = 100 * float(weights[~inside].sum() / weights.sum())
    rows = np.flatnonzero(inside)
    stands_for = weights[rows]
    about: dict[str, Any] = {"outside": outside}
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
    return View(_table(drawn.select(["household_id", YEAR, *by]), figures), about)


def _aid(groups: pa.Table, by: Sequence[str]) -> View:
    """Say what each group receives from each payer, in EUR, and how many of its households do.

    With the policies, under today's law, and the change. ``share``: the part of the aid of the year that
    goes to the group, in %. It is apart from the effect on incomes: see ``AID_RECEIVED``. The tax on what
    they choose is there too, ``paid_by`` the buyers and below 0.
    """
    table = put_together(groups, *by)
    paid = {payer: names for payer, names in AID_RECEIVED.items() if names[0] in table.column_names}
    if not paid:
        raise ValueError(
            Text(
                "In this run, households receive no aid and pay no tax for what they choose",
                "Dans cette simulation, les ménages ne reçoivent aucune aide et ne paient aucune taxe pour "
                "ce qu'ils choisissent",
            )
        )
    lines = []
    for payer, names in paid.items():
        aid, by_law, aided, aided_by_law = (numbers(table, name) for name in names)
        if payer == BUYERS:
            aid = 0.0 - aid
        figures = {
            "paid_by": [payer] * table.num_rows,
            "households": numbers(table, "households").round().astype(np.int64),
            "aid": aid,
            "aid_by_law": by_law,
            "aid_change": aid - by_law,
            "aided": aided,
            "aided_by_law": aided_by_law,
            "aided_change": aided - aided_by_law,
            "mean_aid": _over(aid, aided),
        }
        if YEAR not in by:
            figures["share"] = _over(100 * aid, np.full(len(aid), aid.sum()))
        lines.append(_table(table.select([*by, "rows"]), figures))
    no_range = Text(
        "These are central values: the range is only known for the whole aid.",
        "Ce sont des valeurs centrales : la fourchette n'est connue que pour l'ensemble de l'aide.",
    )
    return View(pa.concat_tables(lines), {"few_rows": FEW_ROWS, "no_range": no_range})


def _owned(groups: pa.Table, by: Sequence[str]) -> View:
    """Say how many of each thing the households of each group own on 1 January, out of how many.

    With the policies, under today's law, and the change. Shares are in %, their change in points. A car is
    counted among cars, a heat pump among homes: see ``own_columns``.
    """
    table = put_together(groups, *by)
    lines = []
    for thing in things_owned(table.column_names):
        of_policies, of_law, out_of = own_columns(thing)
        own, by_law = numbers(table, of_policies), numbers(table, of_law)
        all_ = numbers(table, out_of if out_of in table.column_names else "households")
        figures = {
            "thing": [thing] * table.num_rows,
            "households": numbers(table, "households").round().astype(np.int64),
            "own": own,
            "own_by_law": by_law,
            "own_change": own - by_law,
            "out_of": all_,
            "share": _over(100 * own, all_),
            "share_by_law": _over(100 * by_law, all_),
            "share_change": _over(100 * (own - by_law), all_),
        }
        lines.append(_table(table.select([*by, "rows"]), figures))
    if not lines:
        raise ValueError(
            Text(
                "In this run, households do not decide what they own",
                "Dans cette simulation, les ménages ne décident pas de ce qu'ils possèdent",
            )
        )
    no_range = Text(
        "These are central values: the range is only known for all households.",
        "Ce sont des valeurs centrales : la fourchette n'est connue que pour l'ensemble des ménages.",
    )
    return View(pa.concat_tables(lines), {"few_rows": FEW_ROWS, "no_range": no_range})


def _over(amounts: np.ndarray, counts: np.ndarray) -> pa.Array:
    """Divide, without a value where nobody is counted."""
    none = np.full(len(amounts), np.nan)
    return pa.array(np.divide(amounts, counts, out=none, where=counts > 0), from_pandas=True)


def _budget(groups: pa.Table, by: Sequence[str], policies: Sequence[Mapping[str, Any]] | None) -> View:
    asked = None if policies is None else types_asked(policies)
    table = state_budget(groups, asked)
    names = name_payments(groups.column_names, policies or ())
    paid = {key: names[key] for key in payments(groups, asked).column_names[1:]}
    return View(table, {"payments": as_columns(paid, "paid_"), "law": name_laws(table.to_pydict())})


# How each view is made, how many groups it takes, and what it is called if it needs every household
_VIEWS: dict[str, tuple[Callable[..., View], int, Text | None]] = {
    "means": (_means, 2, None),
    "spread": (_spread, 2, Text("The spread within a group", "La dispersion dans un groupe")),
    "distribution": (_distribution, 1, Text("The number by amount", "La répartition des montants")),
    "points": (_points, 1, Text("One point per row", "Un point par ligne")),
    "aid": (_aid, 1, None),
    "owned": (_owned, 1, None),
    "budget": (_budget, 0, None),
}


# Those that can be read by year or by tenth
_BY_YEAR = ("means", "spread", "aid", "owned")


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


def _with_few_colours(table: pa.Table, name: str, whole: pa.Table) -> tuple[pa.Table, dict[str, Any]]:
    """Leave at most five values, or so many less one and the others put together, in the column of colours.

    They are those that most households of the run have, all years together: ``colours`` says which, the
    same in every view. Years and tenths are not added up: the first, the middle and the last one stay.
    """
    if name in (YEAR, DECILE):
        values = sorted(pc.unique(table[name]).to_pylist())
        if len(values) <= _MOST_COLOURS:
            return table, {"colours": values}
        shown = [values[0], values[(len(values) - 1) // 2], values[-1]]
        table = table.filter(pc.is_in(table[name], value_set=pa.array(shown)))
        return table, {"colours": shown, "shown": shown}
    held = whole["households"] if "households" in whole.column_names else pa.array(household_weights(whole))
    counted = pa.table({name: _plain(whole[name]), "n": held}).group_by(name).aggregate([("n", "sum")])
    counted = counted.filter(pc.greater(counted["n_sum"], 0))
    values = counted.sort_by([("n_sum", "descending"), (name, "ascending")])[name].to_pylist()
    if len(values) <= _MOST_COLOURS:
        return table, {"colours": values}
    first = values[: _MOST_COLOURS - 1]
    column = table[name]
    kept = pc.is_in(column, value_set=pa.array(first, column.type))
    colours = pc.if_else(kept, column.cast(pa.string()), OTHERS)
    table = table.set_column(table.column_names.index(name), name, colours)
    return table, {"colours": first, "put_together": len(values) - len(first)}
