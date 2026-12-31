# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A targeted aid that households receive each year, or a levy that they pay: who, how much, and take-up.

The rules are written in the language of ``rules/``, on any column of the population. For each row::

    what it can expect = amount x take_up, 0 for those who do not meet ``who``

Nobody knows who does not claim an aid. Each household then counts with what it can expect, and the winners
and losers of ``indicators/groups.py`` with its two parts: those who receive the aid, those who do not.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.weights import WEIGHT_COLUMN, household_tenths, household_weights, numbers
from reformlab.rules.numbers import (
    TENTH,
    YEAR,
    Classes,
    Condition,
    Number,
    class_of,
    is_a_number,
    names_of,
    some_of,
    wrong,
)
from reformlab.rules.reader import Reader, once
from reformlab.rules.situations import Situations
from reformlab.templates.exceptions import PolicyError
from reformlab.text import Text, listed, number, said

if TYPE_CHECKING:
    from reformlab.templates.schema import TransferParameters

LAW = "current_law_"  # starts the name of the columns that say what the law gives, below zero for a tax
STATE, HOUSEHOLDS = "state", "households"  # who pays
# The columns of the results: the aid or the levy, who it is for, and the share of them who claim or pay it
AID, LEVY = "transfer", "transfer_levy"
CONCERNED, RECEIVERS = "transfer_concerned", "transfer_receivers"

NO_SOURCE = Text(
    "The conditions and the amounts of a targeted aid or levy are choices of the user, without a public "
    "source.",
    "Les conditions et les montants d'une aide ou d'un prélèvement ciblé sont des choix de l'utilisateur, "
    "sans source publique.",
)
TAKE_UP_ASSUMED = Text(
    "The share of those who claim a targeted aid, or pay a levy, is an assumption without a public source.",
    "La part de ceux qui demandent une aide ciblée, ou paient un prélèvement, est une hypothèse sans "
    "source publique.",
)
ADDS_TO_THE_LAW = Text(
    "A targeted aid or levy that does not say what it replaces adds to today's law, even if the law already "
    "has something for the same purpose.",
    "Une aide ou un prélèvement ciblé qui ne dit pas ce qu'il remplace s'ajoute à la loi actuelle, même si "
    "elle a déjà quelque chose pour le même but.",
)
SAME_HOUSEHOLDS = Text(
    "The households that do not claim one aid are supposed to be those that do not claim the others. The "
    "cost and the mean effect do not depend on it, the numbers of winners and losers do: as many households "
    "as possible then receive nothing, and as many as possible receive everything.",
    "Les ménages qui ne demandent pas une aide sont supposés être ceux qui ne demandent pas les autres. Le "
    "coût et l'effet moyen n'en dépendent pas, mais les nombres de gagnants et de perdants, si : le plus de "
    "ménages possible ne reçoivent alors rien, et le plus possible reçoivent tout.",
)
_CANNOT_BE_READ = Text("This aid or levy cannot be read", "Cette aide ou ce prélèvement est illisible")
_A_SHARE = (
    "The share of those who claim it must be from 0 to 1",
    "La part de ceux qui la demandent doit aller de 0 à 1",
)


@dataclass(frozen=True)
class Rules:
    """What a policy says of who receives how much, once read."""

    who: Condition
    amount: Number
    take_up: Number
    classes: Mapping[str, Classes]

    @property
    def conditions(self) -> list[Condition]:
        """All its conditions, those that make the classes included."""
        return [self.who, *(who for classes in self.classes.values() for _, who in classes)]

    @property
    def columns(self) -> set[str]:
        """The columns that it reads: of the population, of its classes, the tenth and the year."""
        read = [*(who.columns for who in self.conditions), self.amount.columns, self.take_up.columns]
        return set().union(*read)


class _Reader(Reader):
    """Reads the rules of a policy. Its numbers are choices: they can have a source, and do not need one."""

    SOURCED = False
    ABOUT = ("name", "label", "unit", "source", "assumption", "percent_of")

    def rules(self, policy: TransferParameters) -> Rules:
        self.known: dict[str, Number] = {}
        self.after = [entry.get("name") for entry in policy.values]
        for i, entry in enumerate(policy.values):
            with self._at("values", i):
                name = self._word(entry["name"])
                self.known[name] = self._entry(entry)
                self.after.remove(name)
        once("values", [entry["name"] for entry in policy.values])
        with self._at("who"):
            who = self._condition(policy.who)
        with self._at("classes"):
            classes = self._each(self._classes, policy.classes)
            once("classes", [*classes, *self.known, YEAR, TENTH])
        with self._at("take_up"):
            take_up = self._number(policy.take_up)
            if take_up.constant is not None and not 0 <= take_up.constant <= 1:
                raise wrong(*_A_SHARE)
        with self._at("amount"):
            if policy.amount is None:
                raise wrong("It does not say how much", "Elle ne dit pas combien")
            rules = Rules(who, self._number(policy.amount), take_up, classes)
        self._check(rules)
        return rules

    def _check(self, rules: Rules) -> None:
        """Refuse a value or a class that nothing uses: the user believes that it counts."""
        unused = [*(self.known.keys() - self.used), *(rules.classes.keys() - rules.columns)]
        if unused:
            names = listed(sorted(unused))
            raise wrong(f"Nothing uses {names.en}", f"Rien n'utilise {names.fr}")

    def _entry(self, entry: Mapping[str, Any]) -> Number:
        """Read one of the values. In %, it is a share, of another value if it says so."""
        self._known(entry, (*self.ABOUT, *self.NUMBER))
        read = self._number({key: entry[key] for key in entry if key in self.NUMBER})
        whole = [self._look_up(entry["percent_of"])] if entry.get("percent_of") else []
        if (unit := self._unit(entry)) != 1:
            read = Number(read, times=(*whole,), of=Number(unit))
        return replace(read, name=entry["name"])

    def _look_up(self, name: str) -> Number:
        if name in self.after:  # a number cannot depend on itself
            raise wrong(
                f"'{name}' comes after in 'values': put it before what uses it",
                f"« {name} » vient après dans « values » : placez-le avant ce qui l'utilise",
            )
        if name not in self.known:
            known = some_of([*self.known]) if self.known else Text("none", "aucune")
            column = json.dumps({"column": name}, ensure_ascii=False)
            raise wrong(
                f"{name!r} is not a number, nor one of the values: {known.en}. For a column of the "
                f"population, write {column}",
                f"{name!r} n'est pas un nombre, ni une des valeurs : {known.fr}. Pour une colonne de la "
                f"population, écrivez {column}",
            )
        self.used.add(name)
        return self.known[name]

    def _named(self, data: Mapping[str, Any]) -> tuple[Number, str, list[str]]:
        return self._look_up(data["value"]), "", []

    def _computed(self, name: str) -> Number | None:
        return self._look_up(name) if name in self.known else None


def read_rules(policy: TransferParameters) -> Rules:
    """Read the rules of a policy.

    Raises:
        PolicyError: If something is missing, unknown or impossible, with its place in the policy.
    """
    reader = _Reader({})
    try:
        return reader.in_words(lambda: reader.rules(policy))
    except ValueError as exc:
        place = ".".join(["policy", *map(str, reader.place)])
        raise PolicyError(
            _CANNOT_BE_READ,
            said(exc),
            Text(
                f"Correct {place}: the example aid-falling-with-income shows the format",
                f"Corrigez {place} : l'exemple aid-falling-with-income montre le format",
            ),
            invalid_fields=(place,),
        ) from exc


def simulate_transfer(
    population: pa.Table, policy: TransferParameters, year: int
) -> tuple[pa.Table, dict[str, Any]]:
    """Give the aid to each household, or take the levy, and say what was assumed.

    Raises:
        ValueError: If the population lacks a column, or if the rules give no amount to some rows.
    """
    rules = policy.rules
    households = _households(population, rules, year)
    met = rules.who.met(households)
    amount, share = np.zeros((2, population.num_rows))
    amount[met], share[met] = _amounts(rules, households.where(met))

    concerned = amount > 0
    given = amount * share
    results = {
        "household_id": population["household_id"],
        "income": pc.cast(population["income"], pa.float64()),
        LEVY if policy.paid_by == HOUSEHOLDS else AID: given,
        CONCERNED: concerned.astype(float),
        RECEIVERS: np.where(concerned, share, 0.0),
        "disposable_income": numbers(population, "income")
        + (-given if policy.paid_by == HOUSEHOLDS else given),
    }
    if WEIGHT_COLUMN in population.column_names:
        results[WEIGHT_COLUMN] = population[WEIGHT_COLUMN]
    return pa.table(results), _assumptions(policy)


def not_all_claimed(results: pa.Table) -> list[tuple[np.ndarray, np.ndarray]]:
    """Return two numbers for each row, for each aid or levy that only some of its households claim or pay.

    First what the household can expect, below zero for a levy or for an aid of the law that is replaced. Then
    the share of them who claim it.
    """
    found = []
    for name in results.column_names:
        if name.endswith(RECEIVERS):
            chance, start = numbers(results, name), name.removesuffix(RECEIVERS)
            aid = start + AID in results.column_names
            sign = 1 if aid and not start.startswith(LAW) else -1
            if ((chance > 0) & (chance < 1)).any():
                found.append((sign * numbers(results, start + (AID if aid else LEVY)), chance))
    return found


def _households(population: pa.Table, rules: Rules, year: int) -> Situations:
    """Return what the rules read of each household, with the classes that they make.

    An empty cell meets no condition.
    """
    has = population.column_names
    needed = rules.columns - {YEAR, TENTH, *rules.classes}
    if missing := sorted(needed - {*has}):
        names = listed(missing)
        possible = listed(sorted({*has, TENTH, YEAR} - {"household_id", WEIGHT_COLUMN}))
        raise wrong(
            f"The population has no column {names.en}. It has {possible.en}",
            f"La population n'a pas de colonne {names.fr}. Elle a {possible.fr}",
        )
    columns = {name: _as_read(population[name]) for name in needed}
    columns |= {TENTH: household_tenths(population), YEAR: np.full(population.num_rows, float(year))}
    households = Situations.of(columns, household_weights(population))
    for name, classes in rules.classes.items():
        households = households.with_read({name: class_of(classes, households)})
        households = households.with_words((name, one) for one, _ in classes)
    for condition in rules.conditions:
        _check_words(condition, households)
    return households


def _as_read(column: pa.ChunkedArray) -> np.ndarray:
    """Return a column of numbers, or of words, where an empty cell has none."""
    if pa.types.is_dictionary(column.type):
        column = column.cast(column.type.value_type)
    if pa.types.is_string(column.type) or pa.types.is_large_string(column.type):
        return np.asarray(column.fill_null("").to_numpy().astype(str))
    return np.asarray(column.to_numpy().astype(float))


def _check_words(condition: Condition, households: Situations) -> None:
    """Refuse a value that a column never has: with a typing mistake, nobody would meet the condition."""
    for column, accepted in condition.accepted.items():
        if not isinstance(accepted, tuple) or column in condition.computed or column == YEAR:
            continue
        words = column in households.words
        held = households.words[column] if words else np.unique(households.columns[column])
        known = {*range(1, 11)} if column == TENTH else {*held.tolist()} - {""}
        for value, name in zip(accepted, names_of(accepted), strict=True):
            if (float(value) if not words and is_a_number(value) else name) not in known:
                shown = some_of(names_of(sorted(one for one in known if one == one)))
                raise wrong(
                    f"'{column}' is never '{value}': it can be {shown.en}",
                    f"« {column} » ne vaut jamais « {value} » : il y a {shown.fr}",
                )


def _amounts(rules: Rules, households: Situations) -> tuple[np.ndarray, np.ndarray]:
    """Return the amount for each household that meets the conditions, and the share of them who claim it."""
    amount, share = rules.amount.read(households), rules.take_up.read(households)
    if without := int((~np.isfinite(amount)).sum()):
        count = number(without)
        raise wrong(
            f"It gives no amount to {count.en} rows: a column is empty there, or something is divided by 0",
            f"Elle ne donne aucun montant à {count.fr} lignes : une colonne y est vide, ou on y divise par 0",
        )
    if below := int((amount < -1e-9).sum()):
        count = number(below)
        raise wrong(
            f'The amount is below 0 for {count.en} rows: add "at_least": 0. For a levy, write "paid_by": '
            '"households"',
            f'Le montant est sous 0 pour {count.fr} lignes : ajoutez "at_least": 0. Pour un prélèvement, '
            'écrivez "paid_by": "households"',
        )
    if not ((share >= 0) & (share <= 1)).all():
        raise wrong(*_A_SHARE)
    return np.maximum(amount, 0.0), share


def _assumptions(policy: TransferParameters) -> dict[str, Any]:
    """Say which parts of the policy have no public source, and that nothing is replaced."""
    with_source = [entry["name"] for entry in policy.values if entry.get("source")]
    share_known = policy.source or policy.rules.take_up.constant == 1 or policy.take_up in with_source
    said_so = {
        "transfer.rules": None if policy.source else NO_SOURCE,
        "transfer.take_up": None if share_known else TAKE_UP_ASSUMED,
        "transfer.replaces": None if policy.replaces else ADDS_TO_THE_LAW,
    }
    return {key: text for key, text in said_so.items() if text}
