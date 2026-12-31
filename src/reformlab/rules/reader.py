# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Reads numbers, conditions and classes, written as JSON."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from math import isfinite
from typing import Any

from reformlab.rules.numbers import Condition, Number, wrong
from reformlab.rules.situations import TENTH
from reformlab.text import Written, in_both, listed, read_written

_WITHOUT_A_SOURCE = {0, 1, 0.001, 0.01, 0.1, 10, 100, 1000}


class Reader:
    """Looks up the values that what it reads names, and notes the columns it needs."""

    def __init__(self, data: Mapping[str, Any]) -> None:
        self.name: Written = "?"
        self.data = data
        self.place: list[str | int] = []  # of what is being read, such as options, 1, price
        self.values: dict[str, dict[str, Any]] = {}
        self.used: set[str] = set()
        self.columns: set[str] = set()

    @contextmanager
    def _at(self, *place: str | int) -> Iterator[None]:
        """Say where the reader is. An error leaves it there."""
        self.place += place
        yield
        del self.place[-len(place) :]

    def _classes(self, data: Sequence[Mapping[str, Any]]) -> tuple[tuple[str, Condition], ...]:
        """Read the classes that a column holds. The last one takes everybody else."""
        rules = [self._known(rule, ("name", "who")) for rule in data]
        if any(("who" in rule) != (rule is not rules[-1]) for rule in rules):
            raise wrong(
                "Each class has a 'who', except the last one, which takes all others",
                "Chaque classe a un « who », sauf la dernière, qui prend tous les autres",
            )
        return tuple((self._word(rule["name"]), self._condition(rule.get("who", {}))) for rule in rules)

    def _number(self, data: Any) -> Number:
        """Read a number: as it is, by the name of a value or of a column, or computed from others."""
        if isinstance(data, (int, float)) and not isinstance(data, bool):
            if data not in _WITHOUT_A_SOURCE:
                raise wrong(
                    f"{data} has no source: put it in 'values' with its unit and its source, and write its "
                    "name here",
                    f"{data} n'a pas de source : mettez-le dans « values » avec son unité et sa source, et "
                    "écrivez son nom ici",
                )
            return Number(float(data))
        if isinstance(data, str):
            data = {"value": data}
        self._known(data, ("value", "year", "column", "times", "of", "plus", "minus", "at_most"))
        value, by, column, times = None, "", data.get("column", ""), several(data, "times")
        if not column:
            value = self._value(data["value"])
            if isinstance(value, dict) and "year" in data:
                value = value[str(data["year"])]
            elif isinstance(value, dict):
                entry = self.values[data["value"]]
                by = TENTH if isinstance(entry["value"], list) else self._word(entry["by"])
            times = [*times, *self._whole(data["value"])]
        self.columns.update({by, column} - {""})

        return Number(
            value,
            by,
            column,
            times=tuple(map(self._number, times)),
            of=self._if_given(self._number, data, "of"),
            plus=tuple(map(self._number, several(data, "plus"))),
            minus=tuple(map(self._number, several(data, "minus"))),
            at_most=self._if_given(self._number, data, "at_most"),
        )

    def _whole(self, name: str) -> list[str]:
        """Return the name of the value that this one is a share of, if it is one."""
        whole = self.values[name].get("percent_of")
        if not whole:
            return []
        one_of("percent_of", whole, self.values)
        if self.values[whole].get("percent_of"):
            raise wrong(
                f"'{whole}' is itself a share of another value", f"« {whole} » est déjà une part d'une autre"
            )
        return [whole]

    def _value(self, name: str) -> float | dict[str, float]:
        """Look up a documented value. A list has one number for each tenth of households."""
        one_of("value", name, self.values)
        self.used.add(name)
        reading, self.place = self.place, ["values", [*self.values].index(name), "value"]
        entry = self.values[name]
        # A policy that turns a share of the price into euros says ``percent_of: null``: the unit stays in %
        in_percent = entry["percent_of"] if "percent_of" in entry else entry["unit"].en.startswith("%")
        value, unit = entry["value"], 100 if in_percent else 1
        if isinstance(value, list):
            value = {str(tenth): amount for tenth, amount in enumerate(value, start=1)}
            if len(value) != 10:
                raise wrong(
                    f"'{name}' has {len(value)} numbers, and there are ten tenths of households",
                    f"« {name} » a {len(value)} nombres, et il y a dix dixièmes de ménages",
                )
        for number in value.values() if isinstance(value, dict) else [value]:
            if isinstance(number, bool) or not isinstance(number, (int, float)) or not isfinite(number):
                raise wrong(
                    f"'{name}' holds {number!r}, which is not a number",
                    f"« {name} » contient {number!r}, qui n'est pas un nombre",
                )
        self.place = reading
        if isinstance(value, dict):
            return {key: float(amount) / unit for key, amount in value.items()}
        return float(value) / unit

    def _condition(self, data: Mapping[str, Any]) -> Condition:
        self.columns.update(data)
        accepted: dict[str, tuple[str | float, ...] | Number] = {}
        for column, given in data.items():
            if isinstance(given, Mapping):
                accepted[column] = self._number(self._known(given, ("at_most",))["at_most"])
            elif isinstance(given, list) and all(isinstance(value, (str, int, float)) for value in given):
                accepted[column] = tuple(given)
            else:
                raise wrong(
                    f"'{column}' needs the list of the values accepted: [{given!r}]",
                    f"« {column} » demande la liste des valeurs acceptées : [{given!r}]",
                )
        return Condition(accepted)

    def _documented(self, entry: Mapping[str, Any], *texts: str) -> dict[str, Any]:
        """Read the texts of a value or of a variant. None goes without a source."""
        if "assumption" in entry:
            texts = (*texts, "assumption")
        for key in texts:
            if not str(entry.get(key, "")).strip():
                raise wrong(f"'{entry['name']}' has no '{key}'", f"« {entry['name']} » n'a pas de « {key} »")
        return {**entry, **{key: in_both(read_written(entry[key], key)) for key in texts}}

    def _known(self, data: Mapping[str, Any], keys: Collection[str]) -> Mapping[str, Any]:
        """Refuse a word that the format does not have: it would be ignored without a warning."""
        for word in data:
            if word not in keys:
                raise wrong(
                    f"The format has no '{word}' here, only {listed(list(keys)).en}",
                    f"Le format n'a pas de « {word} » ici, seulement {listed(list(keys)).fr}",
                )
        return data

    @staticmethod
    def _each[T](read: Callable[[Any], T], data: Mapping[str, Any]) -> dict[str, T]:
        return {name: read(given) for name, given in data.items()}

    def _each_of[T](self, read: Callable[[Any], T], data: Mapping[str, Any], key: str) -> list[T]:
        found = []
        for i, given in enumerate(data[key]):
            with self._at(key, i):
                found.append(read(given))
        return found

    def _if_given[T](self, read: Callable[[Any], T], data: Mapping[str, Any], key: str) -> T | None:
        if key not in data:
            return None
        with self._at(key):
            return read(data[key])

    @staticmethod
    def _word(data: Any) -> str:
        if not isinstance(data, str) or not data:
            raise wrong(f"{data!r} is not a word", f"{data!r} n'est pas un mot")
        return data

    @staticmethod
    def _year(data: Any) -> int:
        if type(data) is not int:
            raise wrong(f"{data!r} is not a year", f"{data!r} n'est pas une année")
        return data

    @staticmethod
    def _id(data: Mapping[str, Any]) -> str:
        """Return the short name that the rest of the file uses: the name itself if none is given."""
        return str(data.get("id") or read_written(data["name"]))


def twice(names: Iterable[str]) -> list[str]:
    return [name for name, count in Counter(names).items() if count > 1]


def several(data: Mapping[str, Any], key: str) -> list[Any]:
    """Return what is written under a key, one or a list, as a list."""
    given = data.get(key, [])
    return given if isinstance(given, list) else [given]


def once(word: str, names: Iterable[str]) -> None:
    for name in twice(names):
        raise wrong(f"'{name}' is twice in '{word}'", f"« {name} » est deux fois dans « {word} »")


def one_of(word: str, given: Any, possible: Collection[str]) -> None:
    if given not in possible:
        names = listed(list(possible))
        raise wrong(
            f"'{word}' is {given!r}: choose among {names.en}",
            f"« {word} » vaut {given!r} : choisissez parmi {names.fr}",
        )
