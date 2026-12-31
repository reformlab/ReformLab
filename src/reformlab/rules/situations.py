# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Households, each split between the situations it may be in, with the chance of each one.

Nothing is drawn at random. A household heated with gas that has 3 chances in 100 to buy a heat pump this
year becomes two rows, 0.97 with gas and 0.03 with a heat pump. The rows of a household always add up to 1.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

import numpy as np


@dataclass(frozen=True)
class Situations:
    """One row for each situation of each household.

    Attributes:
        household: Position of the household in the population.
        chance: Probability that the household is in this situation.
        weight: Number of households that it stands for.
        columns: What is known of the row: what the household is, what it owns, the energy it burns.
        words: Each word that a column of words can hold, once. The column then holds positions among them:
            they are ten times faster to compare, and take less memory.
        known: Each number with a name, once it is computed for these rows. Other rows start without any.
    """

    household: np.ndarray
    chance: np.ndarray
    weight: np.ndarray
    columns: Mapping[str, np.ndarray]
    words: Mapping[str, np.ndarray] = field(default_factory=dict)
    known: dict[str, np.ndarray] = field(default_factory=dict, init=False, repr=False)

    @classmethod
    def of(cls, columns: Mapping[str, np.ndarray], weight: np.ndarray) -> Situations:
        """Start with one row for each household: its situation is known."""
        weight = np.asarray(weight, dtype=float)
        return cls(np.arange(len(weight)), np.ones(len(weight)), weight, {}).with_read(columns)

    def __len__(self) -> int:
        return len(self.household)

    def where(self, kept: np.ndarray) -> Situations:
        """Keep some rows."""
        columns = {name: column[kept] for name, column in self.columns.items()}
        return Situations(self.household[kept], self.chance[kept], self.weight[kept], columns, self.words)

    def only(self, names: Collection[str]) -> Situations:
        """Keep some columns."""
        columns, words = ({k: v for k, v in of.items() if k in names} for of in (self.columns, self.words))
        return replace(self, columns=columns, words=words)

    def with_columns(self, columns: Mapping[str, np.ndarray]) -> Situations:
        """Change some columns, or add numbers. Words are already positions."""
        return replace(self, columns={**self.columns, **columns})

    def with_read(self, columns: Mapping[str, np.ndarray]) -> Situations:
        """Add columns of numbers or of words, as they are read."""
        of_words = {name: column for name, column in columns.items() if column.dtype.kind == "U"}
        found = {name: np.unique(column, return_inverse=True) for name, column in of_words.items()}
        words, positions = ({name: pair[i] for name, pair in found.items()} for i in range(2))
        return replace(self.with_columns({**columns, **positions}), words={**self.words, **words})

    def with_columns_of(self, households: Situations) -> Situations:
        """Change some columns, or add them: those of ``households``, which has one row for each."""
        columns = {name: of[self.household] for name, of in households.columns.items()}
        return replace(self.with_columns(columns), words={**self.words, **households.words})

    def split(self, kind: np.ndarray, kinds: Situations) -> Situations:
        """Split each row between the situations of its kind, which change some of its columns or add them.

        ``kind`` is the one of each household. Both are independent, so their chances multiply.
        """
        order, count = np.argsort(kinds.household, kind="stable"), np.bincount(kinds.household)
        first, times = (np.cumsum(count) - count)[kind[self.household]], count[kind[self.household]]
        rows = np.repeat(np.arange(len(self)), times)
        rank = np.arange(len(rows)) - np.repeat(np.cumsum(times) - times, times)
        split, given = self.where(rows), kinds.where(order[first[rows] + rank])
        changed = split.with_columns(given.columns).with_chance(given.chance)
        return replace(changed, words={**self.words, **kinds.words})

    def with_words(self, words: Iterable[tuple[str, str]]) -> Situations:
        """Let columns hold words that no row has yet."""
        known = dict(self.words)
        for column, word in words:
            if word not in (held := known.get(column, np.empty(0, dtype=str))):
                known[column] = np.append(held, word)
        return replace(self, words=known)

    def position(self, column: str, word: str) -> int:
        """Return what stands for a word in a column."""
        return int(np.flatnonzero(self.words[column] == word)[0])

    def values(self, column: str) -> tuple[np.ndarray, np.ndarray]:
        """Return the different values of a column, and which one each row has."""
        held = self.columns[column]
        if held.dtype.kind == "f":
            return np.unique(held, return_inverse=True)
        there = np.bincount(held) > 0  # ten times faster for positions, and for tenths
        found = np.flatnonzero(there)
        return self.words[column][found] if column in self.words else found, (np.cumsum(there) - 1)[held]

    def with_chance(self, factor: np.ndarray) -> Situations:
        """Multiply the chance of each row. Those without a chance any more go away."""
        changed = replace(self, chance=self.chance * factor)
        return changed.where(changed.chance > 0)

    def share(self, met: np.ndarray, count: np.ndarray | float = 1.0) -> float:
        """Return the share of some rows among all households, or among all cars with their ``count``."""
        weight = self.weight * self.chance * count
        return float(weight[met].sum() / weight.sum())

    def by_household(self, amounts: np.ndarray) -> np.ndarray:
        """Return what each household can expect: the mean of its situations."""
        return np.bincount(self.household, self.chance * amounts)

    def merged(self, columns: Collection[str]) -> Situations:
        """Add up the rows of a household that hold the same things, so that they stay few over the years.

        The columns named here tell the rows apart. The amounts of rows put together, such as the energy
        burnt, become their mean.
        """
        first, group = alike([self.household, *(self.columns[name] for name in columns)])
        chance = np.bincount(group, self.chance)

        def together(column: np.ndarray) -> np.ndarray:
            is_an_amount = column.dtype.kind == "f"
            return np.bincount(group, self.chance * column) / chance if is_an_amount else column[first]

        merged = {name: together(column) for name, column in self.columns.items()}
        return Situations(self.household[first], chance, self.weight[first], merged, self.words)


def alike(columns: Sequence[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Put together the rows that hold the same in every column.

    Returns the first row of each group, and the group of each row.
    """
    group, size = np.zeros(len(columns[0]), dtype=np.int64), 1
    for column in columns:
        # What is not an amount is already a position, from 0 on
        values = np.unique(column, return_inverse=True)[1] if column.dtype.kind == "f" else column
        count = int(values.max(initial=0)) + 1
        if size * count > np.iinfo(np.int64).max:
            group = np.unique(group, return_inverse=True)[1]
            size = int(group.max(initial=0)) + 1
        group, size = group * count + values, size * count
    return np.unique(group, return_index=True, return_inverse=True)[1:]


def joined(parts: Sequence[Situations]) -> Situations:
    """Put rows together."""
    return Situations(
        np.concatenate([part.household for part in parts]),
        np.concatenate([part.chance for part in parts]),
        np.concatenate([part.weight for part in parts]),
        {name: np.concatenate([part.columns[name] for part in parts]) for name in parts[0].columns},
        parts[0].words,
    )
