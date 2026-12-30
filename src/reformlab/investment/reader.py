# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Reads a decision of households, written as a JSON file.

Those of ``data/populations/fr-deciles-2017/decisions/`` are examples, and the one of
``examples/populations/fr-households-2019/decisions/`` has prices, aid and barriers.

- ``who`` can decide: a condition on the columns of the population. ``rate``: the share of them who do so
  each year.
- ``options``: the choices. The ``share`` who took each one in a year observed sets how much households like
  it, all that is not a cost. One option may leave its share out: it takes the rest.
- An option costs its ``price``, less its ``aid``, plus the bills of the energy burnt afterwards (``energy``,
  what it does not name stays as it is) at the ``prices`` of the decision, for each energy it names. A cost
  left out is part of what the share says, as long as no policy changes it.
- ``sensitivity``: how a cost of 1,000 euros changes the choice, in log-odds. ``interest``, ``years`` and
  ``bill_weight`` turn a bill paid every year into a cost paid on the day of the choice.
- ``barriers``: a ``share`` of some households chooses as if it had no ``bills``, or no ``aid``.
- ``classes``: groups made from other columns before the first year. A household is in the first one whose
  condition it meets, and the last one takes all others.
- ``by_group``: what to know before reading the results of one group of households.
- ``words``: how each of these classes, or any other word of a column, is said to a person.
- ``start``: columns that the decision fills, with what they hold before the first year when the population
  does not have them.
- ``ways``: several markets for the same thing, such as new and used cars. A thing is replaced once a year at
  most, by one of them. Each has its own rate, options and sensitivity.
- ``owned``: what the average households of a population own, when its table does not say it.

Beside these files, ``order.json`` lists their names: each year, households decide in this order, and a
decision sees what the ones before it changed.

A number is written as it is, or by the name of one of the ``values`` of the file, where it has its unit, its
source and its assumption. A value in % is read as a share. No number is hidden in the code. It can also be a
``column`` of the population, and have factors (``times``), what divides it (``of``), what is added to it
(``plus``) and a ceiling (``at_most``).
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from reformlab.investment.decision import (
    BARRIERS,
    ROLES,
    Barrier,
    Condition,
    Decision,
    Number,
    Option,
    Owned,
    ShareByYear,
    Shown,
    State,
    Way,
)
from reformlab.investment.situations import TENTH
from reformlab.text import Refusal, Text, Written, in_both, listed, read_written, said

DECISIONS_FOLDER = "decisions"
ORDER = "order"  # name of the file that gives the order of the others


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
        if missing := (decision.columns | decision.for_classes) - decision.fills - known:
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


def with_variant(decision: Decision, variant: Mapping[str, Any]) -> Decision:
    """Return the same decision with the values of one variant."""
    values = [
        {**entry, "value": variant["set"].get(entry["name"], entry["value"])}
        for entry in decision.written["values"]
    ]
    return read_decision({**decision.written, "values": values})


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
    OWN = (
        *("ways", "who", "prices", "barriers", "classes", "start", "first_year", "owned", "shown"),
        *("values", "variants", "assumptions", "by_group", "words"),
    )

    def __init__(self, name: Written, data: Mapping[str, Any]) -> None:
        self.name = name
        self.data = data
        self.values: dict[str, dict[str, Any]] = {}
        self.columns: set[str] = set()

    def decision(self) -> Decision:
        data = self._known(self.data, (*self.WAY, *self.OWN))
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
        ways = tuple(self._way(way) for way in data.get("ways", [only_way]))
        start = data.get("start", {})
        fills = {*start, *data.get("classes", ()), *({owned.column} if owned else ())}
        read = Decision(
            id=self._id(data),
            name=self.name,
            ways=ways,
            who=self._condition(data.get("who", {})),
            prices=self._prices(data.get("prices", {}), ways, owned),
            barriers=tuple(self._barrier(barrier) for barrier in data.get("barriers", ())),
            classes={},
            start={key: value if isinstance(value, str) else float(value) for key, value in start.items()},
            first_year=data.get("first_year"),
            owned=owned,
            shown={name: self._shown(share) for name, share in data.get("shown", {}).items()},
            values=tuple(self.values.values()),
            variants=variants,
            assumptions=tuple(in_both(read_written(text)) for text in data.get("assumptions", ())),
            by_group=in_both(read_written(data["by_group"])) if "by_group" in data else None,
            words={key: in_both(read_written(word)) for key, word in data.get("words", {}).items()},
            columns=frozenset(self.columns),
            for_classes=frozenset(),
            fills=frozenset(fills),
            written=self.data,
        )
        self.columns = set()
        classes = {column: self._classes(rules) for column, rules in data.get("classes", {}).items()}
        return replace(read, classes=classes, for_classes=frozenset(self.columns))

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
        self._known(data, ("id", "name", "share", "by_year", "price", "aid", "energy", "uses", "sets"))
        sets, energy = dict(data.get("sets", {})), self._numbers(data.get("energy", {}))
        self.columns.update(sets, energy)
        return Option(
            id=self._id(data),
            name=read_written(data["name"]),
            share=self._number(data["share"]) if "share" in data else None,
            by_year=self._by_year(data["by_year"]) if "by_year" in data else None,
            price=self._number(data.get("price", 0)),
            aid=self._number(data.get("aid", 0)),
            energy=energy,
            uses=self._numbers(data["uses"]) if "uses" in data else None,
            sets=sets,
        )

    def _prices(self, data: Mapping[str, Any], ways: Sequence[Way], owned: Owned | None) -> dict[str, Number]:
        """Read the price of each energy. An energy without a price would be free without a warning."""
        named = set(owned.energies if owned else ())
        for way in ways:
            for option in way.options:
                named.update(option.energy, option.uses or ())
        if data and data.keys() != named:
            raise ValueError(
                Text(
                    f"The options change {listed(sorted(named)).en}: give the price of each one and no other",
                    f"Les options changent {listed(sorted(named)).fr} : donnez le prix de chacune, et aucun "
                    "autre",
                )
            )
        return self._numbers(data)

    def _barrier(self, data: Mapping[str, Any]) -> Barrier:
        self._known(data, ("name", "who", "share", "ignores"))
        if data["ignores"] not in BARRIERS:
            raise ValueError(f"'ignores' is one of {listed(BARRIERS)}, not {data['ignores']!r}")
        who = self._condition(data.get("who", {}))
        return Barrier(read_written(data["name"]), who, self._number(data["share"]), data["ignores"])

    def _classes(self, data: Sequence[Mapping[str, Any]]) -> tuple[tuple[str, Condition], ...]:
        """Read the classes that a column holds. The last one takes everybody else."""
        rules = [self._known(rule, ("name", "who")) for rule in data]
        if any(("who" in rule) != (rule is not rules[-1]) for rule in rules):
            raise ValueError("each class has a 'who' except the last one, which takes all others")
        return tuple((rule["name"], self._condition(rule.get("who", {}))) for rule in rules)

    def _shown(self, data: Mapping[str, Any]) -> Shown:
        self._known(data, ("name", "who"))
        return Shown(read_written(data["name"]), self._condition(data["who"]))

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

    def _numbers(self, data: Mapping[str, Any]) -> dict[str, Number]:
        return {name: self._number(number) for name, number in data.items()}

    def _number(self, data: Any) -> Number:
        """Read a number: as it is, by the name of a value or of a column, or computed from others."""
        if isinstance(data, (int, float)) and not isinstance(data, bool):
            return Number(float(data))
        if isinstance(data, str):
            data = {"value": data}
        self._known(data, ("value", "year", "column", "times", "of", "plus", "at_most"))
        value, by, column = None, "", data.get("column", "")
        if not column:
            value = self._value(data["value"])
            if isinstance(value, dict):
                if "year" in data:
                    value = value[str(data["year"])]
                else:
                    by = self._by(data["value"])
        self.columns.update({by, column} - {""})

        def several(key: str) -> tuple[Number, ...]:
            given = data.get(key, [])
            return tuple(self._number(number) for number in (given if isinstance(given, list) else [given]))

        return Number(
            value,
            by,
            column,
            times=several("times"),
            of=self._number(data["of"]) if "of" in data else None,
            plus=several("plus"),
            at_most=self._number(data["at_most"]) if "at_most" in data else None,
        )

    def _by(self, name: str) -> str:
        """Return the column that tells which number of a value a household takes."""
        entry = self.values[name]
        return TENTH if isinstance(entry["value"], list) else str(entry["by"])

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
        if not isinstance(value, float):
            raise TypeError(f"{data!r} must be one number")
        return value

    def _condition(self, data: Mapping[str, Any]) -> Condition:
        self.columns.update(data)
        return Condition(
            {
                column: self._number(self._known(accepted, ("at_most",))["at_most"])
                if isinstance(accepted, Mapping)
                else tuple(accepted)
                for column, accepted in data.items()
            }
        )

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
