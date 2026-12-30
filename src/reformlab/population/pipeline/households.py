# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The households while they are made, and what stops a step."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import NoReturn

import numpy as np

from reformlab.population.pipeline.conditions import Condition, Rule
from reformlab.population.pipeline.published import (
    Columns,
    PublishedTable,
    cases_shown,
    meant,
    read_published,
)
from reformlab.population.table import PopulationError
from reformlab.text import Text, Written, in_both, listed

# The part of the households, in %, that can be in the wrong case of a table when several tables do not agree.
# Our choice: in the French study the tables of different sources differ by 3 % at most (design/synthetic.md)
MOST_MISPLACED = 5.0
IDENTIFIER = "household_id"
_NO_WORD = "none"  # for the households that a step does not concern; an amount is then 0


class Households:
    """The households while they are made, and what the steps leave for the recipe.

    Attributes:
        columns: The columns so far.
        weight: How many real households each row stands for. It is the same for all.
        given: The columns that a source gives, and not a computation.
        seen: For each table or survey, the columns that it shows together.
        made_of: For each class or rank, the column it was made from.
        links: For each pair of columns linked by hand, the name of the strength.
    """

    def __init__(
        self, folder: Path, numbers: Mapping[str, float], names: Mapping[str, Text], rules: Sequence[Rule]
    ) -> None:
        self.folder = folder
        self.rules = rules
        self.columns: Columns = {}
        self.weight = 0.0
        self.given: list[str] = []
        self.seen: list[set[str]] = []
        self.made_of: dict[str, str] = {}
        self.links: dict[frozenset[str], str] = {}
        self.now = ""  # the step that runs, for a refusal
        self._numbers, self._names = numbers, names

    def __len__(self) -> int:
        return len(next(iter(self.columns.values())))

    @property
    def known(self) -> list[str]:
        """Names of the columns, without the identifier."""
        return [name for name in self.columns if name != IDENTIFIER]

    @property
    def characteristics(self) -> list[str]:
        """Names of the columns that make groups: words and whole numbers, not amounts."""
        return [name for name in self.known if self.columns[name].dtype.kind != "f"]

    @property
    def sorting(self) -> list[str]:
        """Columns that sort the households before a new one is given, so that it depends on none of them.

        The last amount given comes first among the amounts: without it, two amounts given one after the other
        to the same households would be in the same order.
        """
        groups = self.characteristics
        return groups + [name for name in reversed(self.given) if name not in groups]

    def column(self, name: str) -> np.ndarray:
        """Return a column, or refuse the step that reads it."""
        self.need([name])
        return self.columns[name]

    def need(self, names: Collection[str]) -> None:
        """Refuse the step if a column that it reads is not there yet."""
        for name in names:
            if name not in self.known:
                have, guess = listed(self.known), meant(name, self.known)
                self.refuse(
                    Text(
                        f"It reads '{name}', and the households only have {have.en}{guess.en}",
                        f"Elle lit « {name} », et les ménages ont seulement {have.fr}{guess.fr}",
                    ),
                    Text(
                        f"Correct the name, or add '{name}' in a step before this one",
                        f"Corrigez le nom, ou ajoutez « {name} » dans une étape précédente",
                    ),
                )

    def concerned(self, when: Condition) -> np.ndarray:
        """Say which households a step is about. Refuse a condition that nobody meets."""
        self.need(when.columns)
        met = when.met(self.columns, len(self))
        if not met.any():
            some = {name: self.columns[name] for name in when.wanted}
            cases = cases_shown(some, np.ones(len(self), dtype=bool))
            self.refuse(
                Text(
                    f"No household meets its condition 'when'. There are: {cases.en}",
                    f"Aucun ménage ne remplit sa condition « when ». Il y a : {cases.fr}",
                ),
                Text("Correct the condition", "Corrigez la condition"),
            )
        return met

    def number(self, name: str | float) -> float:
        """Return a number that the description documents. Only 1 and -1 can be written as they are."""
        if isinstance(name, (int, float)) and abs(name) == 1:
            return float(name)
        if name not in self._numbers:
            known = listed(sorted(self._numbers)) if self._numbers else Text("none", "aucune")
            self.refuse(
                Text(
                    f"The number '{name}' has no source and no range. The assumptions of the description "
                    f"are: {known.en}",
                    f"Le nombre « {name} » n'a ni source ni fourchette. Les hypothèses de la description "
                    f"sont : {known.fr}",
                ),
                Text(
                    "Write it in 'assumptions', with its unit, its source and its range, and give its name "
                    "here",
                    "Écrivez-le dans « assumptions », avec son unité, sa source et sa fourchette, et donnez "
                    "son nom ici",
                ),
            )
        return self._numbers[str(name)]

    def called(self, name: str) -> Text:
        """Return the words for a column, between quotes: its own name if the description gives none."""
        words = in_both(self._names.get(name, name))
        return Text(f"'{words.en}'", f"« {words.fr} »")

    def read(self, table: str, adds: str, *, mean: bool = False) -> PublishedTable:
        """Read a table next to the description. What it shows together is then known."""
        published = read_published(self.folder / table, adds, self.known, mean=mean)
        self.show_together([adds, *published.keys])
        return published

    def show_together(self, names: Collection[str]) -> None:
        """Note that a source shows these columns for the same households."""
        self.seen.append(set(names))

    def write(self, name: str, concerned: np.ndarray, values: np.ndarray) -> None:
        """Add a column. The households that are not concerned have 0, or 'none' when it holds words."""
        self.new(name)
        if concerned.all():
            self.columns[name] = values
        elif values.dtype.kind == "U":
            column = np.full(len(self), _NO_WORD, dtype=np.result_type(values.dtype, f"U{len(_NO_WORD)}"))
            column[concerned] = values
            self.columns[name] = column
        else:
            self.columns[name] = np.zeros(len(self), dtype=values.dtype)
            self.columns[name][concerned] = values

    def new(self, name: str) -> None:
        """Refuse a column that the households already have: a step never changes one."""
        if name in self.columns:
            self.refuse(
                Text(f"The households already have '{name}'", f"Les ménages ont déjà « {name} »"),
                Text("Give the new column another name", "Donnez un autre nom à la nouvelle colonne"),
            )

    def accept(self, tolerated: float, why: Written | None) -> None:
        """Refuse a step that lets its tables disagree more than usual without a reason."""
        if tolerated > MOST_MISPLACED and not why:
            self.refuse(
                Text(
                    f"It tolerates {tolerated:g} % of households misplaced without saying why",
                    f"Elle tolère {tolerated:g} % de ménages mal placés sans dire pourquoi",
                ),
                Text("Write the reason in 'why'", "Écrivez la raison dans « why »"),
            )

    def refuse(self, why: Text, fix: Text) -> NoReturn:
        """Stop at the step that runs."""
        what = Text(f"The step '{self.now}' cannot be done", f"L'étape « {self.now} » ne peut pas être faite")
        raise PopulationError(what, why, fix)
