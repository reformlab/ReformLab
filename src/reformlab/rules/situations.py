# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Households, each split between the situations it may be in, with the chance of each one.

Nothing is drawn at random. A household heated with gas that has 3 chances in 100 to buy a heat pump this
year becomes two rows, 0.97 with gas and 0.03 with a heat pump. The rows of a household always add up to 1.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace

import numpy as np
import pyarrow as pa

from reformlab.data.weights import household_tenths, household_weights

TENTH = "income_decile"


@dataclass(frozen=True)
class Situations:
    """One row for each situation of each household.

    Attributes:
        household: Position of the household in the population.
        chance: Probability that the household is in this situation.
        weight: Number of households that it stands for.
        columns: What is known of the row: what the household is, what it owns, the energy it burns.
    """

    household: np.ndarray
    chance: np.ndarray
    weight: np.ndarray
    columns: Mapping[str, np.ndarray]

    @classmethod
    def of(cls, columns: Mapping[str, np.ndarray], weight: np.ndarray) -> Situations:
        """Start with one row for each household: its situation is known."""
        return cls(np.arange(len(weight)), np.ones(len(weight)), np.asarray(weight, dtype=float), columns)

    def __len__(self) -> int:
        return len(self.household)

    def where(self, kept: np.ndarray) -> Situations:
        """Keep some rows."""
        columns = {name: column[kept] for name, column in self.columns.items()}
        return Situations(self.household[kept], self.chance[kept], self.weight[kept], columns)

    def with_columns(self, columns: Mapping[str, np.ndarray]) -> Situations:
        """Change some columns, or add them."""
        return replace(self, columns={**self.columns, **columns})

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

        Text columns named here tell the rows apart. The numbers of rows put together, such as the energy
        burnt, become their mean.
        """
        first, group = alike([self.household, *(self.columns[name] for name in columns)])
        chance = np.bincount(group, self.chance)

        def together(column: np.ndarray) -> np.ndarray:
            is_a_number = column.dtype.kind == "f"
            return np.bincount(group, self.chance * column) / chance if is_a_number else column[first]

        merged = {name: together(column) for name, column in self.columns.items()}
        return Situations(self.household[first], chance, self.weight[first], merged)


def households_of(population: pa.Table, columns: Collection[str]) -> Situations:
    """Start from a table of households: what these columns hold, and the tenth of each household."""
    read = {name: _numbers_or_words(population[name].to_numpy()) for name in columns if name != TENTH}
    return Situations.of({**read, TENTH: household_tenths(population)}, household_weights(population))


def _numbers_or_words(column: np.ndarray) -> np.ndarray:
    return column.astype(str if column.dtype == object else float)


def alike(columns: Sequence[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Put together the rows that hold the same in every column.

    Returns the first row of each group, and the group of each row.
    """
    group = np.zeros(len(columns[0]), dtype=np.int64)
    for column in columns:
        values = np.unique(column, return_inverse=True)[1]
        group = np.unique(group * (values.max(initial=0) + 1) + values, return_inverse=True)[1]
    return np.unique(group, return_index=True)[1], group


def joined(parts: Sequence[Situations]) -> Situations:
    """Put rows together."""
    return Situations(
        np.concatenate([part.household for part in parts]),
        np.concatenate([part.chance for part in parts]),
        np.concatenate([part.weight for part in parts]),
        {name: np.concatenate([part.columns[name] for part in parts]) for name in parts[0].columns},
    )
