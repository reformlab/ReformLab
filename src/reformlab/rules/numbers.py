# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A number for each household, and a condition that says which households: once read, see ``reader.py``."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from typing import TYPE_CHECKING

import numpy as np

from reformlab.text import Text, listed

if TYPE_CHECKING:
    from reformlab.investment.situations import Situations

TENTH = "income_decile"  # the column of the tenths of households, that the calculation always has


def wrong(en: str, fr: str) -> ValueError:
    """Return the error of one part of what is read. The refusal that names the whole takes its words."""
    return ValueError(Text(en, fr))


@dataclass(frozen=True)
class Number:
    """A number for each household: ``value * times / of + plus - minus``, up to ``at_most``.

    ``value`` is the same for all, or one for each value of the column ``by``. None: that of ``column``.
    A ceiling below 0 is 0: nothing is left for this aid once the others have reached the most allowed.
    """

    value: float | Mapping[str, float] | None
    by: str = ""
    column: str = ""
    times: tuple[Number, ...] = ()
    of: Number | None = None
    plus: tuple[Number, ...] = ()
    minus: tuple[Number, ...] = ()
    at_most: Number | None = None

    @property
    def columns(self) -> set[str]:
        """The columns that it reads."""
        parts = (*self.times, *self.plus, *self.minus, *filter(None, (self.of, self.at_most)))
        return ({self.by, self.column} - {""}).union(*(part.columns for part in parts))

    def read(self, situations: Situations) -> np.ndarray:
        """Return the number of each row."""
        result = self._alone(situations)
        for factor in self.times:
            result = result * factor.read(situations)
        if self.of:
            result = result / self.of.read(situations)
        for term in self.plus:
            result = result + term.read(situations)
        for term in self.minus:
            result = result - term.read(situations)
        if self.at_most:
            result = np.minimum(result, np.maximum(self.at_most.read(situations), 0))
        return result

    def _alone(self, situations: Situations) -> np.ndarray:
        if self.value is None:
            found = situations.columns[self.column]
            if found.dtype.kind == "U":
                raise wrong(f"'{self.column}' holds words", f"« {self.column} » contient des mots")
            return found
        if not isinstance(self.value, Mapping):
            return np.full(len(situations), self.value)
        found, group = np.unique(situations.columns[self.by], return_inverse=True)
        names = names_of(found)
        if missing := [name for name in names if name not in self.value]:
            raise wrong(
                f"No number is given for {self.by} = {listed(missing).en}",
                f"Aucun nombre n'est donné pour {self.by} = {listed(missing).fr}",
            )
        return np.array([self.value[name] for name in names])[group]


ZERO, ONE = Number(0.0), Number(1.0)


def names_of(values: np.ndarray) -> list[str]:
    """Write the values of a column as the files do: 2 and not 2.0."""
    return [value if isinstance(value, str) else f"{value:g}" for value in values.tolist()]


@dataclass(frozen=True)
class Condition:
    """Which households: the values accepted in each column named, or a ceiling. All of them must be met."""

    accepted: Mapping[str, tuple[str | float, ...] | Number]

    def met(self, situations: Situations) -> np.ndarray:
        """Say of each row whether it meets the condition."""
        met = np.ones(len(situations), dtype=bool)
        for column, accepted in self.accepted.items():
            found = situations.columns[column]
            if isinstance(accepted, Number):
                met &= found <= accepted.read(situations)
            elif found.dtype.kind == "U":
                met &= np.isin(found, [str(value) for value in accepted])
            else:
                met &= np.isin(found, [float(value) for value in accepted if _is_a_number(value)])
        return met


def _is_a_number(value: str | float) -> bool:
    try:
        return isfinite(float(value))
    except ValueError:
        return False
