# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a decision of households is: who decides, when, between which options, at what cost.

A decision is a JSON file. The two of ``data/populations/fr-deciles-2017/decisions/`` are examples:

- ``who`` can decide: a condition on the columns of the population. ``rate``: the share of them who do so
  each year.
- ``options``: the choices. The ``share`` who took each one in a year observed sets how much households like
  it, all that is not a cost. One option may leave its share out: it takes the rest.
- ``sensitivity``: how a cost of 1,000 euros changes the choice, in log-odds. ``interest``, ``years`` and
  ``bill_weight`` turn a bill paid every year into a cost paid on the day of the choice.
- ``ways``: several markets for the same thing, such as new and used cars. A thing is replaced once a year at
  most, by one of them. Each has its own rate, options and sensitivity.
- ``owned``: what the average households of a population own, when its table does not say it.

Beside these files, ``order.json`` lists their names: each year, households decide in this order, and a
decision sees what the ones before it changed.

A number is written as it is, or by the name of one of the ``values`` of the file, where it has its unit, its
source and its assumption. A value in % is read as a share. No number is hidden in the code.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from reformlab.investment.situations import TENTH, Situations
from reformlab.text import Refusal, Text, Written, in_both, listed, read_written, said

DECISIONS_FOLDER = "decisions"
ORDER = "order"  # name of the file that gives the order of the others

# What each documented value is for. Only ``chosen`` calibrates the logit model: it sets its constants.
ROLES = {
    "owned": Text(
        "What households own, and how much of it they replace each year",
        "Ce que les ménages possèdent, et ce qu'ils en remplacent chaque année",
    ),
    "chosen": Text(
        "What buyers chose: the model is calibrated on these shares",
        "Ce que les acheteurs ont choisi : le modèle est calé sur ces parts",
    ),
    "reaction": Text(
        "How buyers react to a cost: from studies, because the shares above do not say it",
        "Comment les acheteurs réagissent à un coût : d'après des études, car les parts ci-dessus ne le "
        "disent pas",
    ),
    "tax": Text(
        "What the tax adds to the cost of a car or of heating",
        "Ce que la taxe ajoute au coût d'une voiture ou d'un chauffage",
    ),
    "later": Text("What comes after the last year observed", "Ce qui suit la dernière année observée"),
}


@dataclass(frozen=True)
class Number:
    """A number of a decision, for each household: ``value``, times ``times``, divided by ``of``.

    ``value`` is the same for all, or one for each value of the column ``by``.
    """

    value: float | Mapping[str, float]
    by: str = ""
    times: tuple[Number, ...] = ()
    of: Number | None = None

    def read(self, situations: Situations) -> np.ndarray:
        """Return the number of each row."""
        if isinstance(self.value, Mapping):
            groups, group = np.unique(situations.columns[self.by], return_inverse=True)
            result = np.array([self.value[str(name)] for name in groups])[group]
        else:
            result = np.full(len(situations), self.value)
        for factor in self.times:
            result = result * factor.read(situations)
        return result / self.of.read(situations) if self.of else result


ZERO, ONE = Number(0.0), Number(1.0)


@dataclass(frozen=True)
class Condition:
    """Which households: the values accepted in each column named. All of them must be met."""

    accepted: Mapping[str, tuple[str, ...]]

    def met(self, situations: Situations) -> np.ndarray:
        """Say of each row whether it meets the condition."""
        met = np.ones(len(situations), dtype=bool)
        for column, values in self.accepted.items():
            met &= np.isin(situations.columns[column], values)
        return met


@dataclass(frozen=True)
class ShareByYear:
    """A share observed each year in the whole country, and what follows the last year observed.

    After it, the share changes by ``change`` each year, or goes in a straight line to ``target`` in the year
    ``target_year``, or follows what households own (``as_owned``): used cars come from the cars on the road.
    """

    observed: Mapping[int, float]
    change: float | None = None
    target: float | None = None
    target_year: int = 0
    as_owned: bool = False

    @property
    def last(self) -> int:
        """Last year observed."""
        return max(self.observed)

    def in_year(self, year: int) -> float:
        """Return the share of a year, when it does not follow what households own."""
        if year <= self.last:
            return self.observed[year]
        if self.change is not None:
            return self.observed[self.last] * (1 + self.change) ** (year - self.last)
        if self.target is None:
            raise ValueError(f"nothing is said of {year}, after {self.last}")
        done = min(1.0, (year - self.last) / (self.target_year - self.last))
        return self.observed[self.last] + (self.target - self.observed[self.last]) * done


@dataclass(frozen=True)
class Option:
    """One of the choices.

    Attributes:
        share: Share of those who chose it, in the year observed. None: it takes the rest.
        by_year: The same share in the whole country, year after year.
        uses: Energy it uses in a year for its bill, when it is not what the household then burns: a new car
            burns less than the average car of the population.
        sets: What the household owns once it took the option.
    """

    id: str
    name: Written
    share: Number | None = None
    by_year: ShareByYear | None = None
    uses: Mapping[str, Number] | None = None
    sets: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Way:
    """One market: how many decide each year, between which options, and how a cost changes their choice."""

    id: str
    name: Written
    options: tuple[Option, ...]
    rate: Number = ONE
    group: str = ""  # one constant for each value of this column, instead of one for all
    observed_in: int | None = None  # year of the shares, when they are followed by year
    sensitivity: Number = ZERO
    interest: Number = ZERO
    years: Number = ONE
    bill_weight: Number = ONE


@dataclass(frozen=True)
class State:
    """One of the things that average households own: how many of them, and what it burns.

    ``share`` is the one of the first year, ``in_the_data`` the one of the year of the population. None: the
    rest. Average households burn the mean of all states: in the data, only part of them burn ``burns``.
    """

    share: Number | None = None
    in_the_data: Number | None = None
    by_year: ShareByYear | None = None
    burns: tuple[str, ...] = ()


@dataclass(frozen=True)
class Owned:
    """What the average households of a population own, in a new column. ``count``: how many each one has."""

    column: str
    states: Mapping[str, State]
    count: Number = ONE

    @property
    def energies(self) -> tuple[str, ...]:
        """Energy columns that these things burn."""
        return tuple(sorted({column for state in self.states.values() for column in state.burns}))


@dataclass(frozen=True)
class Decision:
    """A decision of households, with its documented values.

    Attributes:
        first_year: First year that can be simulated.
        shown: Shares of households to follow year after year, by name.
        values: One entry per documented value: name, role, label, unit, value, source, and the assumption
            made when the source does not measure exactly that.
        variants: Documented changes of some values, each with its source.
        assumptions: What this decision leaves out, in plain words.
        columns: Columns that it reads and does not fill itself.
        written: The content of the file.
    """

    id: str
    name: Written
    ways: tuple[Way, ...]
    who: Condition
    first_year: int | None
    owned: Owned | None
    shown: Mapping[str, Condition]
    values: tuple[Mapping[str, Any], ...]
    variants: tuple[Mapping[str, Any], ...]
    assumptions: tuple[Text, ...]
    columns: frozenset[str]
    written: Mapping[str, Any]

    def with_variant(self, variant: Mapping[str, Any]) -> Decision:
        """Return the same decision with the values of one variant."""
        values = [
            {**entry, "value": variant["set"].get(entry["name"], entry["value"])}
            for entry in self.written["values"]
        ]
        return read_decision({**self.written, "values": values})

    def tested_range(self, name: str) -> tuple[float, float] | None:
        """Return the lowest and the highest number a value takes, None if no variant changes it."""
        tested = [variant["set"][name] for variant in self.variants if name in variant["set"]]
        if not tested:
            return None
        central = next(entry["value"] for entry in self.values if entry["name"] == name)
        numbers: list[float] = []
        for value in (central, *tested):
            numbers += value.values() if isinstance(value, Mapping) else np.ravel(value).tolist()
        return min(numbers), max(numbers)

    @property
    def count(self) -> Number:
        """How many of the things decided on each household has: cars, for example."""
        return self.owned.count if self.owned else ONE

    @property
    def fills(self) -> frozenset[str]:
        """Columns that it adds to the population."""
        return frozenset({self.owned.column} if self.owned else ())


def load_decisions(folder: Path) -> tuple[Decision, ...]:
    """Read the decisions of a population, in their order. None: no folder.

    Raises:
        Refusal: If a file cannot be read, or if ``order.json`` does not name each of them once.
    """
    files = {path.stem: path for path in (folder / DECISIONS_FOLDER).glob("*.json")}
    if not files:
        return ()
    order = _content(files.pop(ORDER)) if ORDER in files else []
    if sorted(order) != sorted(files):
        names = listed(sorted(files))
        raise _refusal(
            f"{ORDER}.json",
            Text("The order of the decisions is not known", "L'ordre des décisions n'est pas connu"),
            Text(
                f"Write in {DECISIONS_FOLDER}/{ORDER}.json the list of {names.en}, in the order in which "
                "households decide",
                f"Écrivez dans {DECISIONS_FOLDER}/{ORDER}.json la liste de {names.fr}, dans l'ordre où les "
                "ménages décident",
            ),
        )
    return tuple(read_decision(_content(files[name])) for name in order)


def _content(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise _refusal(
            path.name,
            Text(f"It is not a JSON file: {exc}", f"Ce n'est pas un fichier JSON : {exc}"),
            Text("Correct the file", "Corrigez le fichier"),
        ) from exc


def check_columns(decisions: Sequence[Decision], population: Collection[str]) -> None:
    """Refuse a decision that reads a column which is nowhere, or which only a later decision fills."""
    known = set(population)
    for i, decision in enumerate(decisions):
        name = in_both(decision.name)
        if missing := decision.columns - known:
            columns = listed(sorted(missing))
            later = [in_both(other.name) for other in decisions[i + 1 :] if other.fills & missing]
            if later:
                raise _refusal(
                    name,
                    Text(
                        f"It reads {columns.en}, which '{later[0].en}' fills after it",
                        f"Elle lit {columns.fr}, que « {later[0].fr} » remplit après elle",
                    ),
                    Text(
                        f"Put '{later[0].en}' before it, in {ORDER}.json",
                        f"Placez « {later[0].fr} » avant elle, dans {ORDER}.json",
                    ),
                )
            raise _refusal(
                name,
                Text(f"The population has no {columns.en}", f"La population n'a pas de colonne {columns.fr}"),
                Text(
                    "Choose a population that has it, or run without the investment decisions",
                    "Choisissez une population qui l'a, ou simulez sans les décisions d'investissement",
                ),
            )
        known |= decision.fills


def assumptions_of(decisions: Sequence[Decision]) -> list[Text]:
    """Return what the decisions leave out. What several of them leave out is said once."""
    return list(dict.fromkeys(text for decision in decisions for text in decision.assumptions))


def read_decision(data: Mapping[str, Any]) -> Decision:
    """Read a decision written as JSON.

    Raises:
        Refusal: If something is missing, unknown or impossible. It says what to correct.
    """
    name: Written = "?"
    try:
        name = read_written(data["name"], "name")
        return _Reader(name, data).decision()
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as exc:
        missing = isinstance(exc, KeyError)
        why = Text(f"It does not say {exc}", f"Il manque {exc}") if missing else said(exc)
        raise _refusal(name, why, _SEE_THE_FORMAT) from exc


_SEE_THE_FORMAT = Text(
    "Correct it: the files of data/populations/fr-deciles-2017/decisions show the format",
    "Corrigez-la : les fichiers de data/populations/fr-deciles-2017/decisions montrent le format",
)


def _refusal(decision: Written, why: Text, fix: Text) -> Refusal:
    name = in_both(decision)
    what = Text(
        f"The decision '{name.en}' cannot be used",
        f"La décision « {name.fr} » ne peut pas être utilisée",
    )
    return Refusal(what, why, fix)


class _Reader:
    """Reads one decision, looks up the documented values that it names, and notes the columns it needs."""

    NUMBERS = ("rate", "sensitivity", "interest", "years", "bill_weight")
    WAY = ("id", "name", "group", "observed_in", "options", *NUMBERS)

    def __init__(self, name: Written, data: Mapping[str, Any]) -> None:
        self.name = name
        self.data = data
        self.values: dict[str, dict[str, Any]] = {}
        self.columns: set[str] = set()

    def decision(self) -> Decision:
        own = ("first_year", "who", "owned", "ways", "shown", "values", "variants", "assumptions")
        data = self._known(self.data, (*self.WAY, *own))
        for entry in data.get("values", ()):
            self.values[entry["name"]] = self._documented(entry, "label", "unit", "source")
            if entry["role"] not in ROLES:
                raise ValueError(f"unknown role {entry['role']!r}")
        variants = tuple(self._documented(entry, "label", "source") for entry in data.get("variants", ()))
        for variant in variants:
            if unknown := variant["set"].keys() - self.values.keys():
                raise ValueError(f"the variant {variant['name']!r} changes unknown {sorted(unknown)}")
        owned = self._owned(data["owned"]) if "owned" in data else None
        only_way = {key: data[key] for key in self.WAY if key in data}
        return Decision(
            id=self._id(data),
            name=self.name,
            ways=tuple(self._way(way) for way in data.get("ways", [only_way])),
            who=self._condition(data.get("who", {})),
            first_year=data.get("first_year"),
            owned=owned,
            shown={name: self._condition(rule) for name, rule in data.get("shown", {}).items()},
            values=tuple(self.values.values()),
            variants=variants,
            assumptions=tuple(in_both(read_written(text)) for text in data.get("assumptions", ())),
            columns=frozenset(self.columns - ({owned.column} if owned else set())),
            written=self.data,
        )

    def _way(self, data: Mapping[str, Any]) -> Way:
        self._known(data, self.WAY)
        if group := data.get("group", ""):
            self.columns.add(group)
        return Way(
            id=self._id(data),
            name=read_written(data["name"]),
            options=tuple(self._option(option) for option in data["options"]),
            group=group,
            observed_in=data.get("observed_in"),
            **{key: self._number(data[key]) for key in self.NUMBERS if key in data},
        )

    def _option(self, data: Mapping[str, Any]) -> Option:
        self._known(data, ("id", "name", "share", "by_year", "uses", "sets"))
        return Option(
            id=self._id(data),
            name=read_written(data["name"]),
            share=self._number(data["share"]) if "share" in data else None,
            by_year=self._by_year(data["by_year"]) if "by_year" in data else None,
            uses={k: self._number(use) for k, use in data["uses"].items()} if "uses" in data else None,
            sets=dict(data.get("sets", {})),
        )

    def _owned(self, data: Mapping[str, Any]) -> Owned:
        self._known(data, ("column", "count", "states"))
        states = {name: self._state(state) for name, state in data["states"].items()}
        owned = Owned(data["column"], states, self._number(data.get("count", 1)))
        self.columns.update(owned.energies)
        return owned

    def _state(self, data: Mapping[str, Any]) -> State:
        self._known(data, ("share", "in_the_data", "by_year", "burns"))
        return State(
            share=self._number(data["share"]) if "share" in data else None,
            in_the_data=self._number(data["in_the_data"]) if "in_the_data" in data else None,
            by_year=self._by_year(data["by_year"]) if "by_year" in data else None,
            burns=tuple(data.get("burns", ())),
        )

    def _number(self, data: Any) -> Number:
        """Read a number: as it is, or by the name of a value, with its year, its factors, what divides it."""
        if isinstance(data, (int, float)) and not isinstance(data, bool):
            return Number(float(data))
        if isinstance(data, str):
            data = {"value": data}
        self._known(data, ("value", "year", "times", "of"))
        value, by = self._value(data["value"]), ""
        if isinstance(value, dict):
            if "year" in data:
                value = value[str(data["year"])]
            else:
                by = TENTH
                self.columns.add(by)
        times, of = data.get("times", []), data.get("of")
        return Number(
            value,
            by,
            times=tuple(self._number(factor) for factor in (times if isinstance(times, list) else [times])),
            of=None if of is None else self._number(of),
        )

    def _value(self, name: str) -> float | dict[str, float]:
        """Look up a documented value. A list has one number for each tenth of households."""
        entry = self.values[name]
        value, unit = entry["value"], 100 if entry["unit"].en.startswith("%") else 1
        if isinstance(value, list):
            value = {str(tenth): amount for tenth, amount in enumerate(value, start=1)}
        if isinstance(value, dict):
            return {key: float(amount) / unit for key, amount in value.items()}
        return float(value) / unit

    def _by_year(self, data: Mapping[str, Any]) -> ShareByYear:
        self._known(data, ("value", "then"))
        observed = self._value(data["value"])
        if not isinstance(observed, dict):
            raise TypeError(f"{data['value']!r} must give a share for each year")
        then = self._known(data["then"], ("change", "share", "in", "as_owned"))
        change, target = (self._one(then[key]) if key in then else None for key in ("change", "share"))
        return ShareByYear(
            {int(year): share for year, share in observed.items()},
            change=change,
            target=target,
            target_year=then.get("in", 0),
            as_owned=then.get("as_owned", False),
        )

    def _one(self, data: Any) -> float:
        """Read a number that is the same for all households."""
        value = self._number(data).value
        if isinstance(value, Mapping):
            raise TypeError(f"{data!r} must be one number")
        return value

    def _condition(self, data: Mapping[str, Any]) -> Condition:
        self.columns.update(data)
        return Condition({column: tuple(values) for column, values in data.items()})

    def _documented(self, entry: Mapping[str, Any], *texts: str) -> dict[str, Any]:
        """Read the texts of a value or of a variant. None goes without a source."""
        if "assumption" in entry:
            texts = (*texts, "assumption")
        return {**entry, **{key: in_both(read_written(entry[key], key)) for key in texts}}

    def _known(self, data: Mapping[str, Any], keys: Collection[str]) -> Mapping[str, Any]:
        """Refuse a word that the format does not have: it would be ignored without a warning."""
        if unknown := [key for key in data if key not in keys]:
            names, known = listed(unknown), listed(list(keys))
            raise _refusal(
                self.name,
                Text(f"The format has no {names.en} here", f"Le format n'a pas de {names.fr} ici"),
                Text(f"Use only {known.en}", f"N'utilisez que {known.fr}"),
            )
        return data

    @staticmethod
    def _id(data: Mapping[str, Any]) -> str:
        """Return the short name that the rest of the file uses: the name itself if none is given."""
        return str(data.get("id") or read_written(data["name"]))
