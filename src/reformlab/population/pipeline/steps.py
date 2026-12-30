# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The other steps of a population: its first households, then columns copied or computed.

There is one class for each word of a description, and its attributes are the words that the step accepts.
``run`` does the step on all the households and returns the sentence and the figures for the recipe.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from reformlab.population.pipeline.conditions import EVERYONE, Condition
from reformlab.population.pipeline.fitting import Target, even_places, number_alike, rake
from reformlab.population.pipeline.households import IDENTIFIER, MOST_MISPLACED, Households
from reformlab.population.pipeline.published import Columns, as_array, cases_shown
from reformlab.population.synthesis import Figure, Step, scale_to_total
from reformlab.text import Text, Written, in_both, listed, number

# A group of a survey with fewer households is not used: rule of the French model Prometheus (CGDD, 2025)
FEWEST_DONORS = 5


class Word(Protocol):
    """A step of a description."""

    def run(self, homes: Households) -> Step:
        """Do it, and return the sentence and the figures for the recipe."""
        ...


# --- Households from a survey or a census ---------------------------------------------------------------


@dataclass(frozen=True)
class Start:
    """The first households: identical ones, or rows of a survey or a census.

    Attributes:
        rows: How many rows the population has.
        households: Name of the number of real households. For identical households.
        file: Parquet file of homes, with their ``weight``. The rows are taken at even distance once the homes
            are ``sorted_by`` these columns, so each group keeps its share.
    """

    rows: int
    households: str | None = None
    file: str | None = None
    weight: str = "weight"
    sorted_by: tuple[str, ...] = ()

    def run(self, homes: Households) -> Step:
        if (self.households is None) == (self.file is None) or self.rows < 1:
            homes.refuse(
                Text(
                    "It needs a number of rows, and either 'households' or 'file'",
                    "Il lui faut un nombre de lignes, et soit « households », soit « file »",
                ),
                Text("Give one of them", "Donnez l'un des deux"),
            )
        rows = number(self.rows)
        homes.columns = {IDENTIFIER: np.arange(1, self.rows + 1)}
        if self.file:
            self._take_from(homes, self.file)
            by = listed([homes.called(name) for name in self.sorted_by])
            said = Text(
                f"Take {rows.en} homes at even distance in {self.file}, sorted by {by.en}.",
                f"Prendre {rows.fr} logements à intervalle régulier dans {self.file}, triés par {by.fr}.",
            )
        else:
            homes.weight = homes.number(self.households or "") / self.rows
            said = Text(
                f"Start with {rows.en} households that have nothing yet. The next steps tell them apart.",
                f"Partir de {rows.fr} ménages qui n'ont encore rien. Les étapes suivantes les distinguent.",
            )
        said = Text(
            f"{said.en} Nothing is drawn at random. Values and amounts are given by an even sequence over "
            "the households sorted by their other characteristics, so an amount between two limits is never "
            "put at the middle.",
            f"{said.fr} Rien n'est tiré au hasard. Les valeurs et les montants sont donnés par une suite "
            "régulière sur les ménages triés selon leurs autres caractéristiques : un montant entre deux "
            "limites n'est donc jamais mis au milieu.",
        )
        each = Text("real households for each row", "ménages réels par ligne")
        return Step(
            Text("The first households", "Les premiers ménages"),
            said,
            [Figure(Text("rows", "lignes"), self.rows), Figure(each, round(homes.weight, 4))],
        )

    def _take_from(self, homes: Households, file: str) -> None:
        table = _read(homes, file, [self.weight, *self.sorted_by])
        order = np.lexsort([_ranks(table[name]) for name in reversed(self.sorted_by)])
        reached = np.cumsum(table[self.weight].to_numpy()[order])
        homes.weight = float(reached[-1]) / self.rows
        middles = (np.arange(self.rows) + 0.5) * homes.weight
        taken = table.drop_columns([self.weight]).take(order[np.searchsorted(reached, middles)])
        homes.columns |= {name: as_array(taken[name]) for name in taken.column_names}
        homes.show_together(taken.column_names)
        homes.given += taken.column_names


def _ranks(column: pa.ChunkedArray) -> np.ndarray:
    """Return numbers that sort like the column. A census has millions of words, and few different ones."""
    if pa.types.is_integer(column.type) or pa.types.is_floating(column.type):
        return np.asarray(column.to_numpy())
    codes = column if pa.types.is_dictionary(column.type) else column.dictionary_encode()
    codes = codes.unify_dictionaries().combine_chunks()
    rank_of_word = np.argsort(np.argsort(codes.dictionary.to_numpy(zero_copy_only=False).astype(str)))
    return np.asarray(rank_of_word[codes.indices.to_numpy()])


@dataclass(frozen=True)
class Match:
    """Copy columns from a household of a survey that is alike.

    Attributes:
        name: Parquet file of the survey, next to the description.
        keys: What makes two households alike, the most important first. The last one is dropped while fewer
            than ``at_least`` households of the survey are alike.
        copy: Columns to copy, all from the same household.
        weight: Column of the survey that says how many households each row stands for.
    """

    name: str
    keys: tuple[str, ...]
    copy: tuple[str, ...]
    when: Condition = EVERYONE
    weight: str = "weight"
    at_least: int = FEWEST_DONORS

    def run(self, homes: Households) -> Step:
        homes.need(self.keys)
        concerned = homes.concerned(self.when)
        mine = {name: values[concerned] for name, values in homes.columns.items()}
        donors = self._donors(homes)
        donor, alike_by = self._find(mine, donors, [name for name in homes.characteristics])
        for name in self.copy:
            homes.write(name, concerned, donors[name][donor])
        homes.show_together([*self.keys, *self.copy])
        homes.given += self.copy
        copied, keys = (listed([homes.called(name) for name in some]) for some in (self.copy, self.keys))
        figures = [
            Figure(
                Text(f"households alike by {kept} of these", f"ménages semblables par {kept} critères"), count
            )
            for kept, count in alike_by.items()
            if count
        ]
        return Step(
            Text(f"Copy from {self.name}", f"Copier de {self.name}"),
            Text(
                f"Give each household {copied.en} of a household of {self.name} with the same {keys.en}. "
                f"The last of these is dropped while fewer than {self.at_least} are alike.",
                f"Donner à chaque ménage {copied.fr} d'un ménage de {self.name} qui lui ressemble par : "
                f"{keys.fr}. Le dernier de ces critères tombe tant que moins de {self.at_least} se "
                "ressemblent.",
            ),
            [*figures, Figure(Text("households copied", "ménages copiés"), len(np.unique(donor)))],
        )

    def _donors(self, homes: Households) -> Columns:
        """Read the households of the survey that meet the condition of the step."""
        needed = list(dict.fromkeys([*self.keys, *self.copy, self.weight, *self.when.columns]))
        table = _read(homes, self.name, needed)
        donors = {name: as_array(table[name]) for name in needed}
        met = self.when.met(donors, table.num_rows)
        if not met.any():
            homes.refuse(
                Text(
                    f"No household of {self.name} meets 'when'",
                    f"Aucun ménage de {self.name} ne remplit « when »",
                ),
                Text("Correct the condition", "Corrigez la condition"),
            )
        return {name: values[met] for name, values in donors.items()}

    def _find(
        self, mine: Columns, donors: Columns, others: Sequence[str]
    ) -> tuple[np.ndarray, dict[int, int]]:
        """Return the donor of each household, and how many households are alike by 0, 1, 2... keys."""
        weights = donors[self.weight].astype(float)
        donor, alike_by = np.full(len(mine[self.keys[0]]), -1), {}
        for kept in range(len(self.keys), -1, -1):
            left = np.flatnonzero(donor < 0)
            both = [np.concatenate([mine[key][left], donors[key]]) for key in self.keys[:kept]]
            alike = number_alike(both, len(left) + len(weights))
            group, group_of_donor = alike[: len(left)], alike[len(left) :]
            enough = np.bincount(group_of_donor, minlength=alike.max() + 1) >= (self.at_least if kept else 1)
            places = even_places(group, [mine[name][left] for name in others])
            ready = enough[group]
            donor[left[ready]] = _at(group[ready] + places[ready], group_of_donor, weights)
            alike_by[kept] = int(ready.sum())
        return donor, alike_by


def _at(places: np.ndarray, group_of_donor: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Return the donor at each place of one long line: group 0 from 0 to 1, group 1 from 1 to 2, and so on.

    A donor takes as much room in its group as its weight.
    """
    order = np.argsort(group_of_donor, kind="stable")
    group, reached = group_of_donor[order], np.cumsum(weights[order])
    before_group = np.append(0.0, reached)[np.searchsorted(group, group)]
    line = group + (reached - before_group) / np.bincount(group, weights[order])[group]
    return np.asarray(order[np.minimum(np.searchsorted(line, places), len(order) - 1)])


def _read(homes: Households, file: str, needed: Sequence[str]) -> pa.Table:
    """Read a Parquet file next to the description, with these columns and no empty cell."""
    path = homes.folder / file
    if not path.is_file():
        homes.refuse(
            Text(
                f"There is no file {file} next to the description",
                f"Il n'y a pas {file} à côté de la description",
            ),
            Text("Correct the name, or add the file", "Corrigez le nom, ou ajoutez le fichier"),
        )
    table = pq.read_table(path)
    if absent := [name for name in needed if name not in table.column_names]:
        homes.refuse(
            Text(
                f"{file} has no column {listed(absent).en}", f"{file} n'a pas de colonne {listed(absent).fr}"
            ),
            Text("Correct the names", "Corrigez les noms"),
        )
    if empty := [name for name in table.column_names if table[name].null_count]:
        homes.refuse(
            Text(
                f"{file} has empty cells in {listed(empty).en}",
                f"{file} a des cases vides : {listed(empty).fr}",
            ),
            Text("Give them a value, or remove these columns", "Donnez une valeur, ou retirez ces colonnes"),
        )
    return table


# --- Columns computed from those already there ----------------------------------------------------------


@dataclass(frozen=True)
class Amount:
    """Give each household an amount in proportion to other columns.

    Attributes:
        multiply: Columns multiplied together. None: the same amount for all, before ``means``.
        by: Name of a number that multiplies them: litres for each kilometre.
        total: Name of the national total. One factor for all gives it.
        means: Tables of means by group of the households concerned. The last one is given exactly.
        tolerated: Part of the amount, in %, that a table can place in another group than the others do.
    """

    name: str
    multiply: tuple[str, ...] = ()
    by: str | None = None
    total: str | None = None
    means: tuple[str, ...] = ()
    when: Condition = EVERYONE
    tolerated: float = MOST_MISPLACED
    why: Written | None = None

    def run(self, homes: Households) -> Step:
        homes.new(self.name)
        homes.accept(self.tolerated, self.why)
        concerned = homes.concerned(self.when)
        factors = [homes.column(column)[concerned] for column in self.multiply]
        by = homes.number(self.by) if self.by else 1.0
        amounts = np.prod([np.ones(int(concerned.sum())), *factors], axis=0) * by
        terms = [homes.called(name) for name in (*self.multiply, *([self.by] if self.by else ()))]
        name, figures = homes.called(self.name), []
        english = [f"{name.en} = {' x '.join(term.en for term in terms) or 'the same for all'}."]
        french = [f"{name.fr} = {' x '.join(term.fr for term in terms) or 'le même pour tous'}."]
        if self.total:
            weights, total = np.full(len(amounts), homes.weight), homes.called(self.total)
            amounts, factor = scale_to_total(amounts, weights, homes.number(self.total))
            english.append(f"One factor for all then gives {total.en}.")
            french.append(f"Un seul coefficient pour tous donne ensuite {total.fr}.")
            figures.append(Figure(Text("factor", "coefficient"), float(f"{factor:.6g}")))
        if self.means:
            amounts, gaps = self._to_means(homes, concerned, amounts)
            english.append(f"Each group is then brought to its mean in {listed(self.means).en}.")
            french.append(f"Chaque groupe est ensuite ramené à sa moyenne dans {listed(self.means).fr}.")
            figures += gaps
        homes.write(self.name, concerned, amounts)
        figures.append(Figure(Text("mean", "moyenne"), float(f"{amounts.mean():.6g}")))
        return Step(
            Text(f"Compute {name.en}", f"Calculer {name.fr}"),
            Text(" ".join(english), " ".join(french)),
            figures,
        )

    def _to_means(
        self, homes: Households, concerned: np.ndarray, amounts: np.ndarray
    ) -> tuple[np.ndarray, list[Figure]]:
        """Bring the amounts to the means of the tables, and say what each table misses."""
        mine = {name: values[concerned] for name, values in homes.columns.items()}
        tables, targets = [homes.read(table, self.name, mean=True) for table in self.means], []
        for table in tables:
            group, group_of_line = table.groups(mine, len(amounts))
            if (group < 0).any():
                cases = cases_shown({key: mine[key] for key in table.keys}, group < 0)
                raise table.refusal(
                    Text(f"It has no mean for {cases.en}", f"Il n'a pas de moyenne pour {cases.fr}"),
                    Text("Add these lines", "Ajoutez ces lignes"),
                )
            mean = np.empty(len(table))
            mean[group_of_line] = table.numbers
            targets.append(Target(group, mean * np.bincount(group, minlength=len(table))))
        amounts, figures = rake(amounts, targets), []
        for table, target in zip(tables, targets, strict=True):
            gap = 100 * target.misplaced(amounts)
            if gap > self.tolerated:
                others = [in_both(one.name) for one in tables if one is not table] or [
                    homes.called(self.name)
                ]
                moved = number(gap, ".3g")
                raise table.refusal(
                    Text(
                        f"It contradicts {listed(others).en}: {moved.en} % of the amount is in another group",
                        f"Il contredit {listed(others).fr} : {moved.fr} % du montant change de groupe",
                    ),
                    Text(
                        "Check that they are about the same households, in the same year and unit. If the "
                        "sources do differ, raise 'tolerated' in this step and say 'why'",
                        "Vérifiez qu'ils parlent des mêmes ménages, de la même année, dans la même unité. Si "
                        "les sources diffèrent vraiment, augmentez « tolerated » et dites pourquoi dans "
                        "« why »",
                    ),
                )
            label = Text(
                f"% of the amount misplaced in {table.name}", f"% du montant mal placé dans {table.name}"
            )
            figures.append(Figure(label, round(gap, 3)))
        return amounts, figures


@dataclass(frozen=True)
class Rank:
    """Sort the households by a column and cut them into equal groups, such as tenths: 1 is the lowest."""

    name: str
    of: str
    into: int

    def run(self, homes: Households) -> Step:
        homes.new(self.name)
        order = np.argsort(homes.column(self.of), kind="stable")
        group = np.empty(len(homes), dtype=np.int64)
        group[order] = np.arange(len(homes)) * self.into // len(homes) + 1
        homes.columns[self.name] = group
        homes.made_of[self.name] = self.of
        name, of = homes.called(self.name), homes.called(self.of)
        return Step(
            Text(f"Rank by {of.en}", f"Classer selon {of.fr}"),
            Text(
                f"Sort the households by {of.en} and cut them into {self.into} equal groups: {name.en}.",
                f"Trier les ménages selon {of.fr} et les couper en {self.into} groupes égaux : {name.fr}.",
            ),
        )


@dataclass(frozen=True)
class Band:
    """Put a column into classes. ``classes`` gives the lowest number of each, or the list of its values."""

    name: str
    of: str
    classes: Mapping[str | int, Any] = field(default_factory=dict)

    def run(self, homes: Households) -> Step:
        homes.new(self.name)
        column, held = homes.column(self.of), list(self.classes.values())
        place = np.full(len(column), -1)
        if all(isinstance(values, list) for values in held):
            for number_of_class, values in enumerate(held):
                met = Condition({self.of: values}).met(homes.columns, len(homes))
                place[met] = number_of_class
        else:
            lowest = np.array(held, dtype=float)
            order = np.argsort(lowest)
            found = np.searchsorted(lowest[order], column, side="right") - 1
            place = np.where(found < 0, -1, order[found])
        if (place < 0).any():
            cases = cases_shown({self.of: column}, place < 0)
            homes.refuse(
                Text(f"No class holds {cases.en}", f"Aucune classe ne contient {cases.fr}"),
                Text("Add them to a class", "Ajoutez-les à une classe"),
            )
        homes.columns[self.name] = np.array(list(self.classes))[place]
        homes.made_of[self.name] = self.of
        name, of = homes.called(self.name), homes.called(self.of)
        return Step(
            Text(f"Classes of {of.en}", f"Classes de {of.fr}"),
            Text(
                f"Put {of.en} into {len(held)} classes: {name.en}.",
                f"Répartir {of.fr} en {len(held)} classes : {name.fr}.",
            ),
        )


@dataclass(frozen=True)
class Mix:
    """Add columns up, each one times a number, and divide the sum by another column (``per``) if asked."""

    name: str
    of: Mapping[str, str | float] = field(default_factory=dict)
    per: str | None = None

    def run(self, homes: Households) -> Step:
        homes.new(self.name)
        total, terms = np.zeros(len(homes)), []
        for column, times in self.of.items():
            total += homes.column(column) * homes.number(times)
            sign, called = "-" if times == -1 else "+", homes.called(column)
            if isinstance(times, str):
                factor = homes.called(times)
                called = Text(f"{called.en} x {factor.en}", f"{called.fr} x {factor.fr}")
            terms.append(Text(f"{sign} {called.en}", f"{sign} {called.fr}"))
        english, french = (" ".join(getattr(term, one) for term in terms) for one in ("en", "fr"))
        english, french = english.removeprefix("+ "), french.removeprefix("+ ")
        if self.per:
            total = total / homes.column(self.per)
            per = homes.called(self.per)
            english, french = f"({english}) / {per.en}", f"({french}) / {per.fr}"
        homes.columns[self.name] = total
        name = homes.called(self.name)
        return Step(
            Text(f"Compute {name.en}", f"Calculer {name.fr}"),
            Text(f"{name.en} = {english}.", f"{name.fr} = {french}."),
            [Figure(Text("mean", "moyenne"), float(f"{total.mean():.6g}"))],
        )
