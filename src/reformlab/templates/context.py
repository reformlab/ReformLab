# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a policy can depend on besides the table of households: what they have become by their choices."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
import pyarrow as pa

from reformlab.data.weights import numbers
from reformlab.rules.numbers import Condition
from reformlab.rules.situations import Situations


def after_choices(burnt: np.ndarray, change: np.ndarray) -> np.ndarray:
    """Return what households burn: ``change`` times what they burnt, or ``change`` if they burnt none."""
    return np.where(burnt == 0, change, burnt * change)


@dataclass(frozen=True)
class Became:
    """What some decisions have made of households.

    Attributes:
        kind: The one of each household of the table: those of a kind have the same choices.
        situations: Those that each kind may be in, with what the policies read of them: the things that it
            owns, and the change of its energy (see ``after_choices``).
    """

    kind: np.ndarray
    situations: Situations


@dataclass(frozen=True)
class Choices:
    """What all the decisions have made of households, on 1 January of a year.

    Attributes:
        energies: The change of each energy of each household, for the mean of its situations. This is all
            that a tax on each litre needs.
        became: The situations themselves, for the policies that depend on them, one for each group of
            decisions that cannot change each other.
        fills: The columns that the decisions add to those of the population.
        owners: Who is counted in each column of the results about what households own, by its name.
    """

    energies: Mapping[str, np.ndarray] = field(default_factory=dict)
    became: Sequence[Became] = ()
    fills: Collection[str] = ()
    owners: Mapping[str, Condition] = field(default_factory=dict)

    def burnt(self, population: pa.Table) -> pa.Table:
        """Return the table with what each household burns after its choices, on average."""
        for name in self.energies.keys() & {*population.column_names}:
            burnt = pa.array(after_choices(numbers(population, name), self.energies[name]))
            population = population.set_column(population.schema.get_field_index(name), name, burnt)
        return population


@dataclass(frozen=True)
class Context:
    """What a policy can read besides the table. ``choices``: None when households decide nothing."""

    choices: Choices | None = None
