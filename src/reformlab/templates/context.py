# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a policy can depend on besides the table of households: what they have become by their choices."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
import pyarrow as pa

from reformlab.data.weights import numbers
from reformlab.rules.situations import Situations


@dataclass(frozen=True)
class Became:
    """What some decisions have made of households.

    Attributes:
        kind: The one of each household of the table: those of a kind have the same choices.
        situations: Those that each kind may be in, with what the policies read of them: the things that it
            owns, and its energy, as a multiple of what it burnt before any choice.
    """

    kind: np.ndarray
    situations: Situations


@dataclass(frozen=True)
class Choices:
    """What all the decisions have made of households, on 1 January of a year.

    Attributes:
        scales: What the energy of each household is multiplied by, for each energy column: the mean of its
            situations. This is all that a tax on each litre needs.
        became: The situations themselves, for the policies that depend on them, one for each group of
            decisions that cannot change each other.
    """

    scales: Mapping[str, np.ndarray] = field(default_factory=dict)
    became: Sequence[Became] = ()


@dataclass(frozen=True)
class Context:
    """What a policy can read besides the table. ``choices``: None when households decide nothing."""

    choices: Choices | None = None


def scale_energy(population: pa.Table, factors: Mapping[str, np.ndarray]) -> pa.Table:
    """Multiply the energy columns that a population has, by one number or one per row."""
    for column, factor in factors.items():
        if column in population.column_names:
            scaled = pa.array(numbers(population, column) * factor)
            population = population.set_column(population.schema.get_field_index(column), column, scaled)
    return population
