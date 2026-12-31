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
from reformlab.text import Text, Written, in_both, listed, read_written

LIST = Text("a list, between [ ]", "une liste, entre [ ]")
OBJECT = Text("an object, between { }", "un objet, entre { }")
_WITHOUT_A_SOURCE = {0, 1, 0.001, 0.01, 0.1, 10, 100, 1000}


class Reader:
    """Looks up the values that what it reads names, and notes the columns it needs."""

    # A decision describes what households do: its numbers have a source. Those of a policy are choices
    SOURCED = True
    NUMBER: tuple[str, ...] = (
        *("value", "by", "column", "times", "of", "plus", "minus"),
        *("at_least", "at_most"),
    )
    SHAPES: Mapping[str, Text] = {  # what each word holds, when it is not a word or a number
        **dict.fromkeys(("values", "variants"), LIST),
        **dict.fromkeys(("who", "classes", "set"), OBJECT),
    }

    def __init__(self, data: Mapping[str, Any]) -> None:
        self.name: Written = ""
        self.data = data
        self.place: list[str | int] = []  # of what is being read, such as options, 1, price
        self.values: dict[str, dict[str, Any]] = {}
        self.used: set[str] = set()
        self.columns: set[str] = set()

    def in_words[T](self, read: Callable[[], T]) -> T:
        """Read, and say what is wrong for the person who wrote it, as a ``ValueError``."""
        try:
            return read()
        except KeyError as exc:
            raise wrong(f"It does not say {exc}", f"Il manque « {exc.args[0]} »") from exc
        except (TypeError, AttributeError, IndexError) as exc:
            if isinstance(exc.args[0], Text):  # a text in one language has its own words, not those of Python
                raise ValueError(exc.args[0]) from exc
            raise wrong(
                "A part does not have the form expected", "Une partie n'a pas la forme prévue"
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
        reading, self.place = self.place, self._place_of(name)
        entry = self.values[name]
        # A policy that turns a share of the price into euros says ``percent_of: null``: the unit stays in %
        in_percent = entry["percent_of"] if "percent_of" in entry else entry["unit"].en.startswith("%")
        value, unit = entry["value"], 100 if in_percent else 1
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

    def _place_of(self, name: str) -> list[str | int]:
        return ["values", [*self.values].index(name), "value"]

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
                name = entry.get("name", "?")
                raise wrong(f"'{name}' has no '{key}'", f"« {name} » n'a pas de « {key} »")
        return {**entry, **{key: in_both(read_written(entry[key], key)) for key in texts}}

    def _known(self, data: Mapping[str, Any], keys: Collection[str]) -> Mapping[str, Any]:
        """Refuse a word that the format does not have: it would be ignored without a warning."""
        of_shape(OBJECT, data)
        for word in data:
            if word in self.SHAPES:
                of_shape(self.SHAPES[word], data[word], word)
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


def of_shape(shape: Text, given: Any, word: str = "") -> None:
    """Refuse a list where an object is expected, or the reverse. ``word``: what holds it."""
    if not isinstance(given, list if shape is LIST else Mapping):
        called = Text(f"'{word}'", f"« {word} »") if word else Text("What is here", "Ce qui est écrit ici")
        raise wrong(f"{called.en} must be {shape.en}", f"{called.fr} doit être {shape.fr}")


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
