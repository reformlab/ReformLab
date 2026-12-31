# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A table of a source, given to make a population: what it holds, and why it can be refused.

It is a CSV file with one line per case. Its columns have the names of those of the households. There are
four kinds:

- ``tenure,cars,count``: how many households, or persons, are in each case. So also how large each group is.
- ``tenure,cars,share``: how each group is split. The shares of a group add up to 1, or to 100. When some are
  left out on purpose, such as those who did not answer, the column is named ``proportion``.
- ``tenure,from,to,share``, or the two other words: how many have an amount between two limits, such as the
  deciles of incomes. An empty ``from`` is 0, an empty ``to`` has no limit.
- ``heating,mean``: the mean amount of a group.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from difflib import get_close_matches
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.population.pipeline.fitting import number_alike
from reformlab.population.table import IN_A_CSV, NOTHING_BELOW, PopulationError, read_cells
from reformlab.text import Text, listed

Columns = dict[str, np.ndarray]  # each one holds whole numbers, decimal numbers or words
LOW, HIGH, MEAN = "from", "to", "mean"
COUNT, SHARE = "count", "share"
_COUNTS = (COUNT, SHARE, "proportion")
_TOTALS = ("total", "all", "ensemble", "tous", "toutes", "todos", "totale", "insgesamt", "gesamt", "totaal")
_CASES_SHOWN = 3
_NOTHING = np.empty(0)
ADD_THE_FILE = Text("Correct the name, or add the file", "Corrigez le nom, ou ajoutez le fichier")
CHECK_THE_TABLES = Text(
    "Check that they are about the same households, in the same year and unit, with the same words. If the "
    "sources do differ, keep the best one only",
    "Vérifiez qu'ils parlent des mêmes ménages, la même année, dans la même unité et avec les mêmes mots. Si "
    "les sources diffèrent vraiment, gardez seulement la meilleure",
)


@dataclass(frozen=True)
class PublishedTable:
    """One table. ``keys`` are the columns that say which households a line is about."""

    name: str
    keys: Columns
    numbers: np.ndarray  # the count, the share or the mean of each line
    cases: np.ndarray  # value of the new characteristic. Empty when the table gives limits, or means
    low: np.ndarray  # limits of the amount. Empty when the table gives no limits
    high: np.ndarray
    counts: bool = False  # the numbers also compare the groups with each other

    def __len__(self) -> int:
        return len(self.numbers)

    @property
    def has_limits(self) -> bool:
        """Whether it is about an amount, between limits."""
        return len(self.low) > 0

    def only(self, column: str, value: Any) -> PublishedTable:
        """Return the lines about one value of a column, without this column."""
        values, wanted = _comparable(self.keys[column], np.array([value]))
        kept = values == wanted
        if not kept.any():
            raise self.refusal(
                Text(
                    f"It has no line for {column} = {value}", f"Il n'a aucune ligne pour {column} = {value}"
                ),
                Text("Add these lines", "Ajoutez ces lignes"),
            )
        return PublishedTable(
            self.name,
            {name: values[kept] for name, values in self.keys.items() if name != column},
            self.numbers[kept],
            self.cases[kept] if len(self.cases) else self.cases,
            self.low[kept] if len(self.low) else self.low,
            self.high[kept] if len(self.high) else self.high,
            self.counts,
        )

    def closed_at(self, highest: float) -> PublishedTable:
        """Return the table with this limit where the source leaves the last interval open."""
        high = np.where(np.isinf(self.high), highest, self.high)
        if (high <= self.low).any():
            raise self.refusal(
                Text(
                    f"Its last interval starts at {self.low.max():g}, and 'highest' is {highest:g}",
                    f"Son dernier intervalle commence à {self.low.max():g}, et « highest » vaut {highest:g}",
                ),
                Text("Give a higher limit", "Donnez une limite plus haute"),
            )
        return replace(self, high=high)

    def groups(self, households: Columns, size: int) -> tuple[np.ndarray, np.ndarray]:
        """Number the groups of the table. Return the one of each household, or -1, and of each line."""
        columns = [np.concatenate(_comparable(households[key], values)) for key, values in self.keys.items()]
        alike = number_alike(columns, size + len(self))
        groups, of_line = np.unique(alike[size:], return_inverse=True)
        place = np.minimum(np.searchsorted(groups, alike[:size]), len(groups) - 1)
        return np.where(groups[place] == alike[:size], place, -1), of_line

    def lines_of(self, households: Columns, name: str) -> np.ndarray:
        """Return the line that each household is in, by its value of ``name`` and by the keys, or -1."""
        size = len(households[name])
        if not self.has_limits:
            every = replace(self, keys={**self.keys, name: self.cases})
            place, of_line = every.groups(households, size)
            return np.where(place < 0, -1, np.argsort(of_line)[place])
        group, of_line = self.groups(households, size)
        lines, amounts = np.full(size, -1), households[name]
        for line, (low, high) in enumerate(zip(self.low, self.high, strict=True)):
            lines[(group == of_line[line]) & (amounts >= low) & (amounts < high)] = line
        return lines

    def refusal(self, why: Text, fix: Text) -> PopulationError:
        """Return the refusal of this table."""
        return _refusal(self.name, why, fix)


def _comparable(one: np.ndarray, other: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return both columns as text when one of them holds words."""
    if "U" in (one.dtype.kind, other.dtype.kind):
        return one.astype(str), other.astype(str)
    return one, other


def in_words(case: Mapping[str, Any]) -> str:
    """Write a case: ``tenure = owner, cars = 2``."""
    return ", ".join(
        f"{name} = {value:.6g}" if isinstance(value, float) else f"{name} = {value}"
        for name, value in case.items()
    )


def cases_shown(columns: Columns, concerned: np.ndarray) -> Text:
    """Write the first different cases among the rows concerned, and say how many more there are."""
    rows = np.flatnonzero(concerned)
    cases = list(dict.fromkeys(in_words({name: columns[name][row] for name in columns}) for row in rows))
    more, shown = len(cases) - _CASES_SHOWN, "; ".join(cases[:_CASES_SHOWN])
    if more <= 0:
        return Text.same(shown or "-")
    return Text(f"{shown}; {more} more", f"{shown}; {more} autres")


def meant(name: str, known: Collection[str]) -> Text:
    """Return the question that helps with a name that is not known, or nothing."""
    close = get_close_matches(name, known, n=1)
    return Text(f". Did you mean '{close[0]}'?", f". Est-ce « {close[0]} » ?") if close else Text.same("")


def read_published(
    path: Path, adds: str, known: Collection[str], *, mean: bool = False, later: Collection[str] = ()
) -> PublishedTable:
    """Read a table that gives ``adds`` to households whose columns are ``known``.

    Args:
        path: The CSV file.
        adds: Name of the characteristic or amount that the table is read for.
        known: Columns that the households have so far.
        mean: Whether the table gives means, and not how many households are in each case.
        later: What later steps give with this same table. If it counts, it is first read as a whole: homes by
            income and by type gives the types alone, then the incomes of each type.

    Raises:
        PopulationError: If the table cannot be used. It says what to correct.
    """
    cells = _read(path)
    later = later if COUNT in cells.column_names else ()
    alone = adds in cells.column_names and any(name not in cells.column_names for name in later)
    left_out = {*later, *((LOW, HIGH) if alone else ())} & {*cells.column_names}
    names = [name for name in cells.column_names if name not in left_out]
    number = _check_names(path.name, names, adds, known, mean)
    _check_cells(path.name, cells, number)
    if left_out:
        kept = [name for name in names if name != number]
        summed = cells.group_by(kept, use_threads=False).aggregate([(number, "sum")])
        cells = summed.rename_columns([*kept, number])
    columns = {name: as_array(cells[name]) for name in cells.column_names}
    _check_words(path.name, columns)
    keys = {name: values for name, values in columns.items() if name not in (adds, number, LOW, HIGH)}
    numbers = columns[number].astype(float)
    if LOW in columns:
        low, high = columns[LOW].astype(float), columns[HIGH].astype(float)
        low, high = np.where(np.isnan(low), 0.0, low), np.where(np.isnan(high), np.inf, high)
        table = PublishedTable(path.name, keys, numbers, _NOTHING, low, high, number == COUNT)
        _check_limits(table)
    else:
        cases = _NOTHING if mean else columns[adds]
        table = PublishedTable(path.name, keys, numbers, cases, _NOTHING, _NOTHING, number == COUNT)
        _check_written_once(table, keys if mean else {**keys, adds: cases})
    if number == SHARE:
        _check_shares(table)
    return table


def name_it_or_add_it(column: str) -> Text:
    """Say what to do when the households do not have a column yet."""
    return Text(
        f"Correct the name, or add '{column}' in a step before this one",
        f"Corrigez le nom, ou ajoutez « {column} » dans une étape précédente",
    )


def _read(path: Path) -> pa.Table:
    if not path.is_file():
        raise _refusal(
            path.name,
            Text(
                "There is no such file next to the description",
                "Ce fichier n'est pas à côté de la description",
            ),
            ADD_THE_FILE,
        )
    try:
        cells = read_cells(path)
    except PopulationError as exc:
        why = Text(f"{exc.what.en}. {exc.why.en}", f"{exc.what.fr}. {exc.why.fr}")
        raise _refusal(path.name, why, exc.fix) from exc
    if not cells.num_rows:
        raise _refusal(
            path.name,
            NOTHING_BELOW,
            Text("Add one line per case", "Ajoutez une ligne par cas"),
        )
    return cells


def _check_names(name: str, names: list[str], adds: str, known: Collection[str], mean: bool) -> str:
    """Refuse a table with a column missing or unknown. Return the name of its column of numbers."""
    numbers = [column for column in ((MEAN,) if mean else _COUNTS) if column in names]
    limits = [] if mean else [column for column in (LOW, HIGH) if column in names]
    expected = [f"{MEAN}" if mean else "count"]
    if not mean:
        expected += ["from", "to"] if limits else [adds]
    if len(numbers) != 1 or len(limits) == 1 or len(set(names)) < len(names) or (
        not mean and (adds in names) == bool(limits)
    ):  # fmt: skip
        raise _refusal(
            name,
            Text(f"Its columns are {listed(names).en}", f"Ses colonnes sont {listed(names).fr}"),
            Text(
                f"To add '{adds}', name its columns {listed(expected).en}, and those that say which "
                "households each line is about. Write each name once",
                f"Pour ajouter « {adds} », nommez ses colonnes {listed(expected).fr}, puis celles qui disent "
                "de quels ménages parle chaque ligne. Écrivez chaque nom une seule fois",
            ),
        )
    unknown = [column for column in names if column not in (*known, *numbers, *limits, *expected)]
    if unknown:
        column, have, guess = unknown[0], listed(sorted(known)), meant(unknown[0], known)
        raise _refusal(
            name,
            Text(
                f"The households have no column '{column}' when '{adds}' is added. They have "
                f"{have.en}{guess.en}"
                if known
                else f"The households have no column yet when '{adds}' is added. The table has '{column}'",
                f"Les ménages n'ont pas de colonne « {column} » quand « {adds} » est ajouté. Ils ont "
                f"{have.fr}{guess.fr}"
                if known
                else f"Les ménages n'ont encore aucune colonne quand « {adds} » est ajouté, et le tableau a "
                f"« {column} »",
            ),
            name_it_or_add_it(column),
        )
    return numbers[0]


def _check_cells(name: str, cells: pa.Table, number: str) -> None:
    """Refuse an empty cell, except for a limit, and a number or a limit that is not 0 or more."""
    for column in cells.column_names:
        values, is_limit = cells[column], column in (LOW, HIGH)
        empty = pc.is_null(values, nan_is_null=True).to_numpy()
        wrong = np.zeros(len(values), dtype=bool) if is_limit else empty
        if is_limit or column == number:
            if pa.types.is_integer(values.type) or pa.types.is_floating(values.type):
                wrong = wrong | pc.fill_null(pc.less(values, 0), False).to_numpy()
            else:
                wrong = wrong | ~empty  # words
            held = Text("numbers, 0 or more", "des nombres, 0 ou plus")
        else:
            held = Text("a value on every line", "une valeur à chaque ligne")
        if wrong.any():
            where = IN_A_CSV.named(wrong)
            raise _refusal(
                name,
                Text(
                    f"The column '{column}' must hold {held.en}, and does not on {where.en}",
                    f"La colonne « {column} » doit contenir {held.fr}, ce qui n'est pas le cas : {where.fr}",
                ),
                Text(
                    "Correct these cells, or remove the lines", "Corrigez ces cellules, ou retirez les lignes"
                ),
            )


def _check_words(name: str, columns: Columns) -> None:
    """Refuse a line of totals, and a word written in two ways: they would count as one more case."""
    for column, values in columns.items():
        if values.dtype.kind != "U":
            continue
        plain = np.array([" ".join(value.split()).casefold() for value in values])
        if (total := np.isin(plain, _TOTALS)).any():
            where, word = IN_A_CSV.named(total), values[np.argmax(total)]
            raise _refusal(
                name,
                Text(
                    f"'{word}' in the column '{column}' is a total, and not one more case ({where.en})",
                    f"« {word} » dans la colonne « {column} » est un total, pas un cas de plus ({where.fr})",
                ),
                Text("Remove these lines", "Retirez ces lignes"),
            )
        for one in dict.fromkeys(plain):
            if len(ways := np.unique(values[plain == one])) > 1:
                both, where = listed([f"'{way}'" for way in ways]), IN_A_CSV.named(plain == one)
                raise _refusal(
                    name,
                    Text(
                        f"{both.en} in the column '{column}' would be different cases ({where.en})",
                        f"{both.fr} dans la colonne « {column} » seraient des cas différents ({where.fr})",
                    ),
                    Text("Write this value in one way only", "Écrivez cette valeur d'une seule façon"),
                )


def _check_shares(table: PublishedTable) -> None:
    """Refuse a group whose shares do not add up to 1, or to 100: one of them is wrong, or missing."""
    group = number_alike(list(table.keys.values()), len(table))
    total = np.bincount(group, table.numbers)
    wrong = ~np.isclose(total, 1, rtol=0, atol=0.01) & ~np.isclose(total, 100, rtol=0, atol=1)
    if wrong.any():
        lines = group == np.argmax(wrong)
        found, about = f"{total[np.argmax(wrong)]:.4g}", cases_shown(table.keys, lines)
        # One share in % among fractions explains the total: name this line alone
        in_percent = lines & np.isclose(total[group] - 0.99 * table.numbers, 1, rtol=0, atol=0.01)
        where = IN_A_CSV.named(in_percent if in_percent.any() else lines)
        why = Text(
            f"Its shares add up to {found}, not to 1 or 100",
            f"La somme de ses parts est {found}, et non 1 ou 100",
        )
        if table.keys:
            why = Text(f"{why.en}, for {about.en}", f"{why.fr}, pour {about.fr}")
        if in_percent.any():
            why = Text(
                f"{why.en}: one is in %, among fractions", f"{why.fr} : une est en %, parmi des fractions"
            )
        raise table.refusal(
            Text(f"{why.en} ({where.en})", f"{why.fr} ({where.fr})"),
            Text(
                "Correct the wrong line, or add the one that is missing. If a case is left out on purpose, "
                "such as 'unknown', name the column 'proportion'. If they are numbers of households, or "
                "parts of all the households, name it 'count'",
                "Corrigez la ligne fausse, ou ajoutez celle qui manque. Si un cas est laissé de côté exprès, "
                "comme « inconnu », nommez la colonne « proportion ». Si ce sont des nombres de ménages, "
                "ou des parts de tous les ménages, nommez-la « count »",
            ),
        )


def _check_written_once(table: PublishedTable, described: Columns) -> None:
    alike = number_alike(list(described.values()), len(table))
    twice = np.bincount(alike)[alike] > 1
    if twice.any():
        same = alike == alike[np.argmax(twice)]
        case, where = cases_shown(described, same), IN_A_CSV.named(same)
        raise table.refusal(
            Text(
                f"The same case is on several lines: {case.en} ({where.en})",
                f"Le même cas est sur plusieurs lignes : {case.fr} ({where.fr})",
            ),
            Text(
                "Keep one line per case, or add the column that tells these lines apart",
                "Gardez une ligne par cas, ou ajoutez la colonne qui distingue ces lignes",
            ),
        )


def _check_limits(table: PublishedTable) -> None:
    """Refuse intervals that leave a hole or overlap: each one starts where the one before stops."""
    group = number_alike(list(table.keys.values()), len(table))
    order = np.lexsort([table.low, group])
    follows = group[order][1:] == group[order][:-1]
    wrong = table.low >= table.high
    wrong[order[1:]] |= follows & (table.low[order][1:] != table.high[order][:-1])
    if wrong.any():
        where = IN_A_CSV.named(wrong)
        raise table.refusal(
            Text(
                f"The limits leave a hole or overlap on {where.en}",
                f"Les limites laissent un trou ou se chevauchent : {where.fr}",
            ),
            Text(
                "In each group of households, start each interval where the one before stops",
                "Dans chaque groupe de ménages, faites commencer chaque intervalle où le précédent s'arrête",
            ),
        )


def as_array(column: pa.ChunkedArray) -> np.ndarray:
    """Return numbers as they are, words as text, and an empty column as missing numbers."""
    if column.null_count == len(column):
        return np.full(len(column), np.nan)
    if pa.types.is_dictionary(column.type):
        column = column.cast(column.type.value_type)
    values = np.asarray(column.to_numpy())
    return values.astype(str) if values.dtype == object else values


def _refusal(name: str, why: Text, fix: Text) -> PopulationError:
    what = Text(f"The table {name} cannot be used", f"Le tableau {name} ne peut pas être utilisé")
    return PopulationError(what, why, fix)
