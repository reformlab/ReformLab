# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A number for each household, and a condition that says which households: once read, see ``reader.py``."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from math import isfinite

import numpy as np

from reformlab.rules.situations import Situations
from reformlab.text import Text, listed

# Columns that the calculation adds to those of the population: the tenth of a household, the year simulated
TENTH, YEAR = "income_decile", "year"
# Ends the name of a column of the population for what it held before any choice, such as heating_at_first
AT_FIRST = "_at_first"
_FEW = 20  # names that a message can list


def wrong(en: str, fr: str) -> ValueError:
    """Return the error of one part of what is read. The refusal that names the whole takes its words."""
    return ValueError(Text(en, fr))


@dataclass(frozen=True)
class Number:
    """A number for each household: ``value * times / of + plus - minus``, from ``at_least`` to ``at_most``.

    ``value`` is the same for all, or one for each value of the column ``by``. None: that of ``column``.
    Each of them can be computed too. The ceiling comes last, so it wins over the floor. Below 0, it is 0:
    nothing is left for this aid once the others have reached the most allowed.

    A number with a ``name`` is used by others: it is computed once for the same households.
    """

    value: float | Number | Mapping[str, float | Number] | None
    by: str = ""
    column: str = ""
    times: tuple[Number, ...] = ()
    of: Number | None = None
    plus: tuple[Number, ...] = ()
    minus: tuple[Number, ...] = ()
    at_least: Number | None = None
    at_most: Number | None = None
    name: str = ""

    @property
    def parts(self) -> list[Number]:
        """The numbers that it is computed from."""
        values = self.value.values() if isinstance(self.value, Mapping) else [self.value]
        parts = (*values, *self.times, *self.plus, *self.minus, self.of, self.at_least, self.at_most)
        return [part for part in parts if isinstance(part, Number)]

    @cached_property
    def columns(self) -> set[str]:
        """The columns that it reads."""
        return ({self.by, self.column} - {""}).union(*(part.columns for part in self.parts))

    @cached_property
    def steps(self) -> int:
        """How many numbers it takes to compute it, itself included."""
        return 1 + sum(part.steps for part in self.parts)

    @cached_property
    def levels(self) -> int:
        """How many numbers are inside one another."""
        return 1 + max((part.levels for part in self.parts), default=0)

    @property
    def constant(self) -> float | None:
        """The number itself when it is the same for all, without any calculation."""
        return self.value if isinstance(self.value, float) and self == Number(self.value) else None

    def read(self, situations: Situations) -> np.ndarray:
        """Return the number of each row."""
        if not self.name:
            return self._computed(situations)
        if self.name not in situations.known:
            situations.known[self.name] = self._computed(situations)
        return situations.known[self.name]

    def _computed(self, situations: Situations) -> np.ndarray:
        result = self._alone(situations)
        for factor in self.times:
            result = result * factor.read(situations)
        if self.of:
            result = result / self.of.read(situations)
        for term in self.plus:
            result = result + term.read(situations)
        for term in self.minus:
            result = result - term.read(situations)
        if self.at_least:
            result = np.maximum(result, self.at_least.read(situations))
        if self.at_most:
            result = np.minimum(result, np.maximum(self.at_most.read(situations), 0))
        return result

    def _alone(self, situations: Situations) -> np.ndarray:
        if self.value is None:
            return _numbers_in(self.column, situations)
        if isinstance(self.value, Number):
            return self.value.read(situations)
        if not isinstance(self.value, Mapping):
            return np.full(len(situations), self.value)
        found, group = situations.values(self.by)
        names = names_of(found.tolist())
        if missing := [name for name in names if name not in self.value]:
            raise wrong(
                f"No number is given for {self.by} = {some_of(missing).en}",
                f"Aucun nombre n'est donné pour {self.by} = {some_of(missing).fr}",
            )
        of_group = [self.value[name] for name in names]
        result = np.array([0.0 if isinstance(one, Number) else one for one in of_group])[group]
        for i, one in enumerate(of_group):
            if isinstance(one, Number):
                rows = group == i
                result[rows] = one.read(situations.where(rows))
        return np.asarray(result)


ZERO, ONE = Number(0.0), Number(1.0)


def names_of(values: Iterable[str | float]) -> list[str]:
    """Write the values of a column as the files do: 2 and not 2.0."""
    return [value if isinstance(value, str) else f"{value:g}" for value in values]


def some_of(names: Sequence[str]) -> Text:
    """List the first names, when there are too many to read."""
    return listed([*names[:_FEW], *(["…"] if len(names) > _FEW else [])])


def _numbers_in(column: str, situations: Situations) -> np.ndarray:
    if column in situations.words:
        raise wrong(f"'{column}' holds words", f"« {column} » contient des mots")
    return situations.columns[column]


@dataclass(frozen=True)
class Limits:
    """The lowest and the highest number accepted: ``above`` and ``below`` do not accept the limit itself."""

    at_least: Number | None = None
    above: Number | None = None
    at_most: Number | None = None
    below: Number | None = None

    @property
    def columns(self) -> set[str]:
        """The columns that give these limits."""
        given = (self.at_least, self.above, self.at_most, self.below)
        return set().union(*(limit.columns for limit in given if limit))

    def met(self, found: np.ndarray, situations: Situations) -> np.ndarray:
        """Say of each number found whether it is inside."""
        met = np.ones(len(found), dtype=bool)
        if self.at_least:
            met &= found >= self.at_least.read(situations)
        if self.above:
            met &= found > self.above.read(situations)
        if self.at_most:
            met &= found <= self.at_most.read(situations)
        if self.below:
            met &= found < self.below.read(situations)
        return met


@dataclass(frozen=True)
class Condition:
    """Which households: the values accepted in each column named, or its limits. All of them must be met.

    A name can also be the one of a number in ``computed``, such as an income by person.
    """

    accepted: Mapping[str, tuple[str | float, ...] | Limits]
    computed: Mapping[str, Number] = field(default_factory=dict)

    @property
    def columns(self) -> set[str]:
        """The columns that it reads."""
        limits = (one.columns for one in self.accepted.values() if isinstance(one, Limits))
        computed = (self.computed[name].columns for name in self.accepted.keys() & self.computed.keys())
        return (self.accepted.keys() - self.computed.keys()).union(*limits, *computed)

    @property
    def parts(self) -> list[Condition]:
        """The same condition, one name at a time."""
        return [Condition({name: accepted}, self.computed) for name, accepted in self.accepted.items()]

    def met(self, situations: Situations) -> np.ndarray:
        """Say of each row whether it meets the condition."""
        met = np.ones(len(situations), dtype=bool)
        for name, accepted in self.accepted.items():
            number = self.computed.get(name)
            if isinstance(accepted, Limits):
                found = number.read(situations) if number else _numbers_in(name, situations)
                met &= accepted.met(found, situations)
                continue
            found = number.read(situations) if number else situations.columns[name]
            known = [float(value) for value in accepted if is_a_number(value)]
            if not number and name in situations.words:
                known = np.flatnonzero(np.isin(situations.words[name], names_of(accepted))).tolist()
            met &= np.isin(found, known)
        return met


# The classes that a column holds, each with its condition. The last one takes all the others
Classes = Sequence[tuple[str, Condition]]


def class_of(classes: Classes, situations: Situations) -> np.ndarray:
    """Return the class of each row: the first one whose condition is met."""
    met = np.stack([who.met(situations) for _, who in classes])
    return np.asarray(np.array([name for name, _ in classes])[met.argmax(axis=0)])


def is_a_number(value: str | float) -> bool:
    """Say whether a value of a list is a number, written as one or as a word."""
    try:
        return isfinite(float(value))
    except ValueError:
        return False
