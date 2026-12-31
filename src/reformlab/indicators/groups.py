# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The results of a run by group of households: one row per year, tenth and combination of columns.

A row holds sums and numbers of households, never means: rows can be put together without error.
What the policy changes, by tenth or by a column, and the budget of the State are read from it, whether
the run kept its households or not.

====================  ==========================================================================
``year``, ``decile``  and the columns chosen: which households the row is about
``rows``              rows of the population that the group has
``households``        households that these rows stand for
``winners``           households whose income is higher than without the policy
``losers``            households whose income is lower
``gains``, ``losses`` what the winners gain, and what the losers lose, in EUR per year
others                sum over these households of each amount of the results, in EUR per year
====================  ==========================================================================
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.weights import WEIGHT_COLUMN, household_tenths, household_weights, numbers
from reformlab.interfaces.errors import GroupingRefused
from reformlab.orchestrator.panel import (
    MAX_VALUES,
    is_kind,
    kind_field,
    kinds_of_household,
    why_not_a_kind,
)
from reformlab.templates.current_law import CURRENT_LAW_INCOME, UNCHANGED_INCOME
from reformlab.templates.energy_voucher import ENTITLED
from reformlab.templates.household_policies import name_counts
from reformlab.templates.transfer import not_all_claimed
from reformlab.text import Text, listed

# The group of households that is computed from their income, instead of read from a column.
DECILE = "decile"
MAX_COLUMNS = 3

# The columns that are neither an amount of the results nor a kind of household.
_IDENTIFIERS = {"household_id", "year", DECILE, WEIGHT_COLUMN}
_COUNTS = {"rows", "households", "winners", "losers", "gains", "losses"}
# A change of less than one cent a year, of a household or on average, comes from the rounding of the
# computer.
ONE_CENT = 0.01


def group_columns(schema: pa.Schema) -> list[str]:
    """Return the columns by which results can be grouped, besides the tenth."""
    return [field.name for field in schema if field.name not in _IDENTIFIERS and is_kind(field)]


def amounts(schema: pa.Schema) -> list[str]:
    """Return the columns that hold amounts, of each household or added up, in alphabetical order."""
    others = _IDENTIFIERS | _COUNTS
    return sorted(field.name for field in schema if field.name not in others and not is_kind(field))


def years(table: pa.Table) -> Iterator[tuple[int, pa.Table]]:
    """Give the rows of each year, in order."""
    for year in sorted(pc.unique(table["year"]).to_pylist()):
        yield year, table.filter(pc.equal(table["year"], year))


def check_group_by(population: pa.Table | None, columns: Sequence[str]) -> None:
    """Refuse columns that cannot group the results of a run, before it starts.

    Raises:
        GroupingRefused: If one is not in the population or has too many different values, or if
            there are more than three.
    """
    if not columns:
        return
    if len(columns) > MAX_COLUMNS or len(set(columns)) < len(columns):
        raise GroupingRefused(
            _not_by(columns),
            Text(
                f"It takes at most {MAX_COLUMNS} columns, each given once",
                f"Un regroupement accepte au plus {MAX_COLUMNS} colonnes, chacune une seule fois",
            ),
            Text(
                f"Give {MAX_COLUMNS} columns or fewer: the tenth is always there",
                f"Donnez {MAX_COLUMNS} colonnes ou moins : le dixième est toujours là",
            ),
        )
    population = pa.table({}) if population is None else population
    possible = list(kinds_of_household(population))
    for column in columns:
        if column not in possible:
            raise GroupingRefused(
                _not_by([column]),
                why_not_a_kind(population, column),
                Text(
                    f"Choose among {', '.join(possible)}, or give none to group by tenth only",
                    f"Choisissez parmi {', '.join(possible)}, ou aucune pour regrouper par dixième seulement",
                )
                if possible
                else Text(
                    "Give no column: the results are then grouped by tenth only",
                    "Ne donnez aucune colonne : les résultats sont alors regroupés par dixième seulement",
                ),
            )


def _not_by(columns: Sequence[str]) -> Text:
    names = listed(columns)
    return Text(
        f"The results cannot be grouped by {names.en}",
        f"Les résultats ne peuvent pas être regroupés par {names.fr}",
    )


def group_households(panel: pa.Table, columns: Sequence[str] = ()) -> pa.Table:
    """Return the table of groups of a run, by year, tenth and combination of the columns.

    Raises:
        ValueError: If the results have no income before and after the policy, or if a column
            does not make groups.
    """
    if missing := sorted({"year", "income", "disposable_income"} - set(panel.column_names)):
        names = listed(missing)
        raise ValueError(
            Text(f"The results have no {names.en}", f"Les résultats n'ont pas de colonne {names.fr}")
        )
    possible = group_columns(panel.schema)
    for column in columns:
        if column not in possible:
            no, kept = _not_by([column]), listed([DECILE, *possible])
            raise ValueError(Text(f"{no.en}, only by {kept.en}", f"{no.fr}, seulement par {kept.fr}"))
        if len(pc.unique(panel[column])) > MAX_VALUES:
            raise ValueError(
                Text(
                    f"'{column}' has more than {MAX_VALUES} different values",
                    f"« {column} » a plus de {MAX_VALUES} valeurs différentes",
                )
            )
    keys = ["year", DECILE, *columns]
    of_years = []
    for _, rows in years(panel):
        weights = household_weights(rows)
        incomes = {"income", income_without(rows), "disposable_income"}
        if not all(np.all(np.isfinite(numbers(rows, name))) for name in incomes):
            raise ValueError(Text("Some rows have no income", "Des lignes n'ont pas de revenu"))
        figures = {"rows": np.ones(rows.num_rows, dtype=np.int64), "households": weights}
        figures |= {name: np.zeros(rows.num_rows) for name in ("winners", "losers", "gains", "losses")}
        for change, chance in outcomes(rows):
            households = weights * chance
            figures["winners"] += np.where(change > ONE_CENT, households, 0.0)
            figures["losers"] += np.where(change < -ONE_CENT, households, 0.0)
            figures["gains"] += np.where(change > ONE_CENT, change * households, 0.0)
            figures["losses"] += np.where(change < -ONE_CENT, -change * households, 0.0)
        for name in amounts(panel.schema):
            values = numbers(rows, name)
            figures[name] = np.where(np.isnan(values), 0.0, values) * weights
        table = rows.select(["year", *columns]).append_column(DECILE, pa.array(household_tenths(rows)))
        for name, values in figures.items():
            table = table.append_column(name, pa.array(values))
        of_years.append(_sum(table, keys))
    groups = pa.concat_tables(of_years)
    return groups.filter(pc.greater(groups["households"], 0))


def outcomes(rows: pa.Table) -> list[tuple[np.ndarray, np.ndarray]]:
    """Return what can happen to each household: how its income changes, and how likely this is.

    There is one outcome, unless some households do not claim an aid: ``disposable_income`` then holds what
    each can expect. With several such aids, those who claim one are supposed to claim the more common ones
    too, see ``SAME_HOUSEHOLDS``: with two aids claimed by 80 % and 50 %, 50 % have both, 30 % the first one
    and 20 % none.
    """
    change = numbers(rows, "disposable_income") - numbers(rows, income_without(rows))
    aids = not_all_claimed(rows)
    if not aids:
        return [(change, np.ones(rows.num_rows))]
    amounts, chances = (np.stack(both) for both in zip(*aids, strict=True))
    whole = np.divide(amounts, chances, out=np.zeros_like(amounts), where=chances > 0)
    limits = np.sort(np.vstack([np.zeros(rows.num_rows), chances, np.ones(rows.num_rows)]), axis=0)
    return [
        (change - amounts.sum(axis=0) + np.where(chances >= high, whole, 0.0).sum(axis=0), high - low)
        for low, high in zip(limits, limits[1:], strict=False)
    ]


def _sum(table: pa.Table, keys: Sequence[str]) -> pa.Table:
    """Add up the rows that have the same keys, and sort them. The other columns are all numbers."""
    names = [name for name in table.column_names if name not in keys]
    # One thread: the order of the rows decides the last digit of a sum
    summed = table.group_by(keys, use_threads=False).aggregate([(name, "sum") for name in names])
    columns = [summed[key] for key in keys]
    columns = [c.cast(c.type.value_type) if pa.types.is_dictionary(c.type) else c for c in columns]
    fields = [
        pa.field(key, column.type) if key in ("year", DECILE) else kind_field(key, column.type)
        for key, column in zip(keys, columns, strict=True)
    ]
    columns += [summed[f"{name}_sum"] for name in names]
    fields += [pa.field(name, column.type) for name, column in zip(names, columns[len(keys) :], strict=True)]
    return pa.table(columns, schema=pa.schema(fields)).sort_by([(key, "ascending") for key in keys])


def put_together(groups: pa.Table, *keys: str) -> pa.Table:
    """Return the groups by some of their columns only, such as ``year`` and ``decile``."""
    others = [name for name in ("year", DECILE, *group_columns(groups.schema)) if name not in keys]
    return _sum(groups.drop_columns(others), keys)


def changes(groups: pa.Table, *keys: str) -> pa.Table:
    """Return what the policy changes for each group that these columns make, in EUR per year.

    Income without the policy is the income under current law when the run computed it, else the income
    without any of its policies. The mean gain of nobody has no value. With an energy voucher, ``entitled``
    counts the households that have a right to it. The columns of ``name_counts`` keep their names.

    When households decide what they buy, ``mean_effect`` is the sum of ``mean_effect_unchanged``, if they
    decided as under current law, and ``mean_reaction``, what their new decisions change.
    """
    table = put_together(groups, *keys)
    households, before = numbers(table, "households"), numbers(table, income_without(table))
    total = numbers(table, "disposable_income") - before
    total[np.abs(total) <= ONE_CENT * households] = 0.0
    figures = {
        "rows": numbers(table, "rows").astype(np.int64),
        "households": households,
        "mean_income": before / households,
        "mean_effect": total / households,
        "winners": numbers(table, "winners"),
        "losers": numbers(table, "losers"),
        "mean_gain": _mean(table, "gains", "winners"),
        "mean_loss": _mean(table, "losses", "losers"),
    }
    if UNCHANGED_INCOME in table.column_names:
        figures["mean_effect_unchanged"] = (numbers(table, UNCHANGED_INCOME) - before) / households
        figures["mean_reaction"] = figures["mean_effect"] - figures["mean_effect_unchanged"]
    if ENTITLED in table.column_names:
        figures["entitled"] = numbers(table, ENTITLED)
    figures |= {name: numbers(table, name) for name in name_counts(table.column_names)}
    answer = table.select(list(keys))
    for name, values in figures.items():
        answer = answer.append_column(name, pa.array(values, from_pandas=True))  # nan: no value
    return answer


def effects(groups: pa.Table, *columns: str) -> pa.Table:
    """Return what the policy changes for households, in EUR per year, by year and group.

    Without ``columns``, groups are tenths. With several, they are all their combinations.
    Tenths do not depend on the policy: households are sorted before any policy. Tenth 0 stands for all
    households. A tenth without households has no row.
    """
    columns = columns or (DECILE,)
    table = changes(groups, "year", *columns)
    if columns == (DECILE,):
        everyone = changes(groups, "year")
        everyone = everyone.add_column(1, DECILE, pa.array([0] * everyone.num_rows))
        table = pa.concat_tables([everyone, table]).sort_by([("year", "ascending"), (DECILE, "ascending")])
    counts = {"households", "winners", "losers", "entitled", *name_counts(table.column_names)}
    for name in counts & {*table.column_names}:
        whole = pa.array(numbers(table, name).round().astype(np.int64))
        table = table.set_column(table.column_names.index(name), name, whole)
    return table.drop_columns(["rows"])


def _mean(table: pa.Table, amount: str, among: str) -> np.ndarray:
    """Return the mean amount of those counted in ``among``, or nan where there is nobody."""
    count = numbers(table, among)
    mean: np.ndarray = np.full(len(count), np.nan)
    np.divide(numbers(table, amount), count, out=mean, where=count > 0)
    return mean


def income_without(table: pa.Table) -> str:
    """Return the column of the income that households would have without the policy."""
    return CURRENT_LAW_INCOME if CURRENT_LAW_INCOME in table.column_names else "income"
