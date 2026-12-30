# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What must be true of a household: the conditions and the rules of the description of a population.

A condition gives, for each column it names, one value, a list of values, or limits. A limit is a number or
another column: ``{cars: 0}``, ``{heating: [gas, oil]}``, ``{consumption_units: {min: 1, max: persons}}``.

A rule says ``when`` it applies and what ``must`` then be true. It is used twice: a case that it forbids is
never given to a household, and each household is checked at the end. Nothing is corrected.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from reformlab.population.pipeline.published import Columns
from reformlab.text import Text, Written

_LIMITS = ("min", "max")


@dataclass(frozen=True)
class Condition:
    """What is wanted in each column named. All of it must be true."""

    wanted: Mapping[str, Any]

    def __post_init__(self) -> None:
        for column, value in self.wanted.items():
            values = value.values() if isinstance(value, dict) else np.ravel(np.array(value, dtype=object))
            if isinstance(value, dict) and not (value and value.keys() <= set(_LIMITS)):
                raise ValueError(
                    Text(
                        f"the condition on '{column}' is neither values, nor limits written min and max",
                        f"la condition sur « {column} » n'est ni des valeurs, ni des limites min et max",
                    )
                )
            if any(isinstance(one, bool) or one is None for one in values):
                raise ValueError(
                    Text(
                        f"the condition on '{column}' has an empty value, or yes or no without quotes",
                        f"la condition sur « {column} » a une valeur vide, ou yes ou no sans guillemets",
                    )
                )

    def met(self, columns: Columns, size: int) -> np.ndarray:
        """Say of each household whether all is true."""
        met = np.ones(size, dtype=bool)
        for name, value in self.wanted.items():
            column, is_words = columns[name], columns[name].dtype.kind == "U"
            if isinstance(value, dict):
                if is_words:
                    raise ValueError(
                        Text(f"'{name}' holds words, so it has no min and no max",
                             f"« {name} » contient des mots, donc ni min ni max")
                    )  # fmt: skip
                low, high = (
                    columns[limit] if isinstance(limit, str) else limit
                    for limit in (value.get("min", -np.inf), value.get("max", np.inf))
                )
                room = 1e-9 * np.maximum(1, np.abs(column))  # what a computer loses in a sum
                met &= (column >= low - room) & (column <= high + room)
            else:
                values = np.ravel(value)
                met &= np.isin(column, values.astype(str) if is_words else values)
        return met

    @property
    def columns(self) -> set[str]:
        """Every column that it reads, those used as limits included."""
        limits = (value.values() for value in self.wanted.values() if isinstance(value, dict))
        return {*self.wanted, *(limit for some in limits for limit in some if isinstance(limit, str))}

    @property
    def compares_columns(self) -> bool:
        """Whether a column is the limit of another one."""
        return bool(self.columns - self.wanted.keys())

    def limits_of(self, column: str) -> list[float]:
        """Return the numbers that limit a column."""
        value = self.wanted.get(column)
        return [one for one in value.values() if not isinstance(one, str)] if isinstance(value, dict) else []


EVERYONE = Condition({})


@dataclass(frozen=True)
class Rule:
    """A thing true of each household.

    Attributes:
        tolerated: Part of the households that can break it, in %, when a rare case exists. ``why`` says so.
    """

    name: Written
    must: Condition
    when: Condition = EVERYONE
    tolerated: float = 0.0
    why: Written | None = None

    def __post_init__(self) -> None:
        if self.tolerated and not self.why:
            raise ValueError(
                Text(
                    f"the rule '{self.name}' tolerates exceptions without saying why",
                    f"la règle « {self.name} » tolère des exceptions sans dire why (pourquoi)",
                )
            )

    def broken(self, columns: Columns, size: int) -> np.ndarray:
        """Say of each household whether it breaks the rule."""
        return np.asarray(self.when.met(columns, size) & ~self.must.met(columns, size))

    @property
    def columns(self) -> set[str]:
        """Every column that it reads."""
        return self.when.columns | self.must.columns

    @property
    def compares_columns(self) -> bool:
        """Whether a column is the limit of another one."""
        return self.when.compares_columns or self.must.compares_columns

    def about(self, known: Collection[str]) -> Rule | None:
        """Return the rule for the columns that a population has, or None when nothing is left of it."""
        if not self.when.columns <= set(known):
            return None
        must = {
            column: value
            for column, value in self.must.wanted.items()
            if Condition({column: value}).columns <= set(known)
        }
        return replace(self, must=Condition(must)) if must else None

    def parts(self) -> Iterator[Rule]:
        """Return one rule for each column that must have a value: a part can be used before the others."""
        for column, value in self.must.wanted.items():
            yield replace(self, must=Condition({column: value}))


# True in every country. Each one is used when the population has its columns
ALWAYS = (
    Rule(
        Text("No car, no motor fuel", "Pas de voiture, pas de carburant"),
        must=Condition({"energy_transport_fuel": 0, "energy_transport_diesel": 0}),
        when=Condition({"cars": 0}),
    ),
    Rule(
        Text("One consumption unit or more", "Une unité de consommation ou plus"),
        must=Condition({"consumption_units": {"min": 1}}),
    ),
)
