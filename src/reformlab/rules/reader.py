# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""How a number, a condition and a class are written, in a decision of households or in a policy.

A **number** is written as it is, or by the name of one of the ``values``. It can also be an object:

- ``value``, a number or such a name, or ``column``, what a column of the population holds;
- ``times``, what multiplies it, ``of``, what divides it, then ``plus`` and ``minus``. Each is a number too,
  ``times``, ``plus`` and ``minus`` can be a list of them, and each can be computed in its turn;
- ``at_least`` and ``at_most``, the lowest and the highest result. The highest one comes last.

One number for each value of a column, or for each class, is ``{"value": {"owner": 1000, "tenant": 0},
"by": "tenure"}``. A list of ten numbers is for the ten tenths of households, from the lowest incomes.

A **condition** gives, for each column, the list of the values accepted, such as ``{"tenure": ["owner"]}``, or
limits: ``{"income": {"at_least": 10000, "below": 20000}}``, with ``at_least`` or ``above``, ``at_most`` or
``below``. ``above`` and ``below`` do not accept the limit itself. A limit can be computed for each household:
``{"at_most": {"value": 11000, "times": {"column": "tax_units"}}}``. Every column must be met.

**Classes** make a new column from conditions, such as bands of income: ``{"band": [{"name": "low", "who":
{"income": {"below": 15000}}}, {"name": "high"}]}``. The first one met counts, the last one takes all others.
Two classes can have the same name: a household then needs to meet one of the two.

The column ``income_decile`` always exists: the tenth of the household, from 1 for the lowest incomes.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from math import isfinite
from typing import Any

from reformlab.rules.numbers import TENTH, Condition, Limits, Number, wrong
from reformlab.text import Text, Written, in_both, listed, read_written, said

_WITHOUT_A_SOURCE = {0, 1, 0.001, 0.01, 0.1, 10, 100, 1000}
# The numbers that one calculation can take, and how many inside one another: no example needs more than 20
MOST_STEPS, MOST_LEVELS = 10_000, 40


class Reader:
    """Looks up the values that what it reads names, and notes the columns it needs."""

    # A decision describes what households do: its numbers have a source. Those of a policy are choices
    SOURCED = True
    NUMBER: tuple[str, ...] = (
        *("value", "by", "column", "times", "of", "plus", "minus"),
        *("at_least", "at_most"),
    )

    def __init__(self, data: Mapping[str, Any]) -> None:
        self.name: Written = "?"
        self.data = data
        self.place: list[str | int] = []  # of what is being read, such as options, 1, price
        self.values: dict[str, dict[str, Any]] = {}
        self.used: set[str] = set()
        self.columns: set[str] = set()
        self.level = 0  # how many numbers are being read, one inside another

    def in_words[T](self, read: Callable[[], T]) -> T:
        """Read, and say what is wrong for the person who wrote it, as a ``ValueError``."""
        try:
            return read()
        except KeyError as exc:
            raise wrong(f"It does not say {exc}", f"Il manque {exc}") from exc
        except (TypeError, AttributeError, IndexError) as exc:
            words = said(exc)
            raise wrong(
                f"A part does not have the form expected: {words.en}",
                f"Une partie n'a pas la forme prévue : {words.fr}",
            ) from exc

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
        self.level += 1
        read = self._read_number(data) if self.level <= MOST_LEVELS else None
        self.level -= 1
        if read is None or read.levels > MOST_LEVELS or read.steps > MOST_STEPS:
            raise wrong(
                f"This calculation is too long: it can take {MOST_STEPS:,} numbers, and {MOST_LEVELS} inside "
                "one another",
                f"Ce calcul est trop long : il peut demander {MOST_STEPS} nombres, et {MOST_LEVELS} les uns "
                "dans les autres",
            )
        return read

    def _read_number(self, data: Any) -> Number:
        if isinstance(data, (int, float)) and not isinstance(data, bool) and isfinite(data):
            if self.SOURCED and data not in _WITHOUT_A_SOURCE:
                raise wrong(
                    f"{data} has no source: put it in 'values' with its unit and its source, and write its "
                    "name here",
                    f"{data} n'a pas de source : mettez-le dans « values » avec son unité et sa source, et "
                    "écrivez son nom ici",
                )
            return Number(float(data))
        if isinstance(data, (str, list)):
            data = {"value": data}
        if not isinstance(data, Mapping):
            raise wrong(f"{data!r} is not a number", f"{data!r} n'est pas un nombre")
        self._known(data, self.NUMBER)
        if ("value" in data) == ("column" in data):
            raise wrong(
                "A number starts from a 'value' or from a 'column': give one of them",
                "Un nombre part d'une « value » ou d'une « column » : donnez l'une des deux",
            )
        column = self._word(data["column"]) if "column" in data else ""
        value, by, whole = (None, "", []) if column else self._given(data)
        if "by" in data and not isinstance(data.get("value"), Mapping):
            raise wrong(
                "'by' goes with one number for each value of a column",
                "« by » va avec un nombre pour chaque valeur d'une colonne",
            )
        self.columns.update({by, column} - {""})
        low, high = (self._if_given(self._number, data, key) for key in ("at_least", "at_most"))
        _check_order(low, high, or_equal=True)
        return Number(
            value,
            by,
            column,
            times=tuple(map(self._number, [*several(data, "times"), *whole])),
            of=self._if_given(self._number, data, "of"),
            plus=tuple(map(self._number, several(data, "plus"))),
            minus=tuple(map(self._number, several(data, "minus"))),
            at_least=low,
            at_most=high,
        )

    def _given(
        self, data: Mapping[str, Any]
    ) -> tuple[float | Number | Mapping[str, float | Number], str, list[str]]:
        """Return the value of a number, the column that it goes by, and the values that it is a share of."""
        given = data["value"]
        if isinstance(given, str):
            return self._named(data)
        if isinstance(given, list):
            return self._each_number(self._by_tenth(given)), TENTH, []
        if isinstance(given, Mapping):
            if "by" not in data:
                raise wrong(
                    "'value' gives several numbers: say in 'by' for which column. A number to compute is "
                    "written without 'value' around it",
                    "« value » donne plusieurs nombres : dites dans « by » pour quelle colonne. Un nombre à "
                    "calculer s'écrit sans « value » autour",
                )
            return self._each_number(given), self._word(data["by"]), []
        return self._simplest(given), "", []

    def _each_number(self, given: Mapping[Any, Any]) -> dict[str, float | Number]:
        return {str(key): self._simplest(one) for key, one in given.items()}

    def _simplest(self, data: Any) -> float | Number:
        """Read a number, without the calculation when there is none."""
        read = self._number(data)
        return read if read.constant is None else read.constant

    @staticmethod
    def _by_tenth(given: Sequence[Any], name: str = "value") -> dict[str, Any]:
        """Return a number for each tenth of households."""
        if len(given) != 10:
            raise wrong(
                f"'{name}' has {len(given)} numbers, and there are ten tenths of households",
                f"« {name} » a {len(given)} nombres, et il y a dix dixièmes de ménages",
            )
        return {str(tenth): amount for tenth, amount in enumerate(given, start=1)}

    def _named(
        self, data: Mapping[str, Any]
    ) -> tuple[float | Number | Mapping[str, float | Number], str, list[str]]:
        """Read a number that starts from one of the documented values: see ``_given``."""
        name, by = data["value"], ""
        value = self._value(name)
        if isinstance(value, dict) and "year" in data:
            value = value[str(data["year"])]
        elif isinstance(value, dict):
            entry = self.values[name]
            by = TENTH if isinstance(entry["value"], list) else self._word(entry["by"])
        return value, by, self._whole(name)

    @staticmethod
    def _unit(entry: Mapping[str, Any]) -> float:
        """Return what divides a value: 100 when it is in %.

        A policy that turns a share of the price into euros says ``percent_of: null``: the unit stays in %.
        """
        in_percent = in_both(read_written(entry.get("unit", ""), "unit")).en.startswith("%")
        return 100.0 if (entry["percent_of"] if "percent_of" in entry else in_percent) else 1.0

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
        value, unit = entry["value"], self._unit(entry)
        if isinstance(value, list):
            value = self._by_tenth(value, name)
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
        accepted: dict[str, tuple[str | float, ...] | Limits] = {}
        computed: dict[str, Number] = {}
        for name, given in data.items():
            if number := self._computed(name):
                computed[name] = number
            else:
                self.columns.add(name)
            if isinstance(given, Mapping):
                accepted[name] = self._limits(name, given)
            elif isinstance(given, list) and all(isinstance(value, (str, int, float)) for value in given):
                accepted[name] = tuple(given)
            else:
                raise wrong(
                    f"'{name}' needs the list of the values accepted: [{given!r}]",
                    f"« {name} » demande la liste des valeurs acceptées : [{given!r}]",
                )
        return Condition(accepted, computed)

    def _computed(self, name: str) -> Number | None:
        """Return the number that a condition is about, when its name is not the one of a column."""
        return None

    def _limits(self, name: str, data: Mapping[str, Any]) -> Limits:
        lows, highs = ("at_least", "above"), ("at_most", "below")
        self._known(data, (*lows, *highs))
        if not data or any(set(pair) <= data.keys() for pair in (lows, highs)):
            raise wrong(
                f"'{name}' needs a lowest limit, a highest one, or one of each",
                f"« {name} » demande une limite basse, une limite haute, ou une de chaque",
            )
        read = {key: self._number(limit) for key, limit in data.items()}
        low, high = (next((read[key] for key in pair if key in read), None) for pair in (lows, highs))
        _check_order(low, high, or_equal=read.keys() == {"at_least", "at_most"}, name=name)
        return Limits(**read)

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


def _check_order(low: Number | None, high: Number | None, or_equal: bool, name: str = "") -> None:
    """Refuse two limits that no number can meet, when both are the same for all households."""
    lowest, highest = (limit.constant if limit else None for limit in (low, high))
    if lowest is None or highest is None or lowest < highest or (or_equal and lowest == highest):
        return
    where = Text(f" for '{name}'", f" pour « {name} »") if name else Text.same("")
    raise wrong(
        f"No number can be above {lowest:g} and below {highest:g}{where.en}",
        f"Aucun nombre ne dépasse {lowest:g} en restant sous {highest:g}{where.fr}",
    )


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
    if not possible:
        raise wrong(
            f"'{word}' is {given!r}, which is not a number, and 'values' names none",
            f"« {word} » vaut {given!r}, qui n'est pas un nombre, et « values » n'en nomme aucun",
        )
    if given not in possible:
        names = listed(list(possible))
        raise wrong(
            f"'{word}' is {given!r}: choose among {names.en}",
            f"« {word} » vaut {given!r} : choisissez parmi {names.fr}",
        )
