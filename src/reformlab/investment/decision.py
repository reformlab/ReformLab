# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a decision of households is, once read: who decides, when, between which options, at what cost.

``reader.py`` says how it is written.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from math import inf, isfinite
from typing import Any, NamedTuple

import numpy as np

from reformlab.investment.situations import Situations
from reformlab.text import Refusal, Text, Written, in_both, listed, number, said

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
    "cost": Text("What each option costs", "Ce que coûte chaque option"),
    "barrier": Text(
        "What some households leave out when they choose",
        "Ce que certains ménages laissent de côté quand ils choisissent",
    ),
    "tax": Text(
        "What the tax adds to the cost of a car or of heating",
        "Ce que la taxe ajoute au coût d'une voiture ou d'un chauffage",
    ),
    "later": Text("What comes after the last year observed", "Ce qui suit la dernière année observée"),
}


class Limit(NamedTuple):
    """What a number of a choice must be, and how to say it. ``percent``: 1 is said 100 %."""

    low: float
    high: float
    must_be: Text
    percent: bool = False


_SHARE = Limit(0, 1, Text("between 0 and 100%", "entre 0 et 100 %"), percent=True)
_POSITIVE = Limit(0, inf, Text("0 or more", "0 ou plus"))
LIMITS = {
    "rate": _SHARE,
    "share": _SHARE,
    "sensitivity": Limit(-inf, 0, Text("0 or less", "0 ou moins")),
    "years": Limit(1, inf, Text("1 or more", "1 ou plus")),
    **dict.fromkeys(("sales_if_10_percent_cheaper", "interest"), _POSITIVE._replace(percent=True)),
    **dict.fromkeys(("price", "aid", "bill_weight", "aid_weight"), _POSITIVE),
}
BARRIERS = ("bills", "aid")  # what some households ignore
CHANGED_BY_A_POLICY = ("cost", "barrier")  # the others say what households own and like, whatever the policy


def refusal(decision: Written, why: Text, fix: Text, where: str = "") -> Refusal:
    """Return the refusal of a decision, for the person who wrote it. ``where``: see ``Refusal``."""
    name = in_both(decision)
    what = Text(
        f"The decision '{name.en}' cannot be used" if decision else "This decision cannot be used",
        f"La décision « {name.fr} » ne peut pas être utilisée"
        if decision
        else "Cette décision ne peut pas être utilisée",
    )
    refused = Refusal(what, why, fix)
    refused.where = where
    return refused


def wrong(en: str, fr: str, fix: Text | None = None) -> ValueError:
    """Return the error of a part of a decision. A refusal with the name of the decision takes its words.

    ``fix``: what to do, when it is not to look at the format.
    """
    return ValueError(Text(en, fr), fix)


def check_limits(name: Written, key: str, numbers: np.ndarray) -> None:
    """Refuse numbers that mean nothing, such as a share of 150 %. ``name`` is how the reader knows them."""
    low, high, must_be, percent = LIMITS[key]
    for out in numbers[~((numbers >= low) & (numbers <= high))][:1]:
        is_, called = number(out * 100 if percent else out, "g"), in_both(name)
        raise wrong(
            f"'{called.en}' is {is_.en}{'%' if percent else ''}, and must be {must_be.en}",
            f"« {called.fr} » vaut {is_.fr}{' %' if percent else ''}, et doit être {must_be.fr}",
            Text("Correct this number", "Corrigez ce nombre"),
        )


@dataclass(frozen=True)
class Number:
    """A number of a decision, for each household: ``value * times / of + plus - minus``, up to ``at_most``.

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
            return _numbers(self.column, situations)
        if not isinstance(self.value, Mapping):
            return np.full(len(situations), self.value)
        found, group = situations.values(self.by)
        names = names_of(found.tolist())
        if missing := [name for name in names if name not in self.value]:
            raise wrong(
                f"No number is given for {self.by} = {listed(missing).en}",
                f"Aucun nombre n'est donné pour {self.by} = {listed(missing).fr}",
            )
        return np.asarray(np.array([self.value[name] for name in names])[group])


ZERO, ONE = Number(0.0), Number(1.0)


def _numbers(column: str, situations: Situations) -> np.ndarray:
    if column in situations.words:
        raise wrong(f"'{column}' holds words", f"« {column} » contient des mots")
    return situations.columns[column]


def names_of(values: Iterable[str | float]) -> list[str]:
    """Write the values of a column as the files do: 2 and not 2.0."""
    return [value if isinstance(value, str) else f"{value:g}" for value in values]


@dataclass(frozen=True)
class Condition:
    """Which households: the values accepted in each column named, or a ceiling. All of them must be met."""

    accepted: Mapping[str, tuple[str | float, ...] | Number]

    @property
    def columns(self) -> set[str]:
        """The columns that decide whether a household meets it."""
        limits = (of.columns for of in self.accepted.values() if isinstance(of, Number))
        return {*self.accepted}.union(*limits)

    def met(self, situations: Situations) -> np.ndarray:
        """Say of each row whether it meets the condition."""
        met = np.ones(len(situations), dtype=bool)
        for column, accepted in self.accepted.items():
            if isinstance(accepted, Number):
                met &= _numbers(column, situations) <= accepted.read(situations)
                continue
            known = [float(value) for value in accepted if _is_a_number(value)]
            if column in situations.words:
                known = np.flatnonzero(np.isin(situations.words[column], names_of(accepted))).tolist()
            met &= np.isin(situations.columns[column], known)
        return met


def _is_a_number(value: str | float) -> bool:
    try:
        return isfinite(float(value))
    except ValueError:
        return False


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
            if year not in self.observed:
                raise wrong(f"No share is given for {year}", f"Aucune part n'est donnée pour {year}")
            return self.observed[year]
        if self.change is not None:
            return self.observed[self.last] * (1 + self.change) ** (year - self.last)
        assert self.target is not None  # ``reader.py`` checks what follows the last year
        done = min(1.0, (year - self.last) / (self.target_year - self.last))
        return self.observed[self.last] + (self.target - self.observed[self.last]) * done


@dataclass(frozen=True)
class Aid:
    """What one payer gives, in EUR, to a ``share`` of those who take an option: all of them by default.

    Nobody knows who is left out: each household counts on what it can expect.
    """

    amount: Number
    share: Number = ONE

    @property
    def columns(self) -> set[str]:
        """The columns that decide how much a household receives."""
        return self.amount.columns | self.share.columns

    def read(self, situations: Situations) -> np.ndarray:
        """Return what each row can expect."""
        return np.asarray(self.amount.read(situations) * self.share.read(situations))


@dataclass(frozen=True)
class Option:
    """One of the choices.

    Attributes:
        share: Share of those who chose it, in the year observed. None: it takes the rest.
        by_year: The same share in the whole country, year after year.
        price: What it costs on the day of the choice, in EUR.
        hurdle: What else holds households back, as if the option cost that much more. Nobody pays it.
        aid: What each payer gives back of this price: see ``PAYERS``.
        bill: What it adds to the bills of a year besides the energy, in EUR. Below 0: what it earns.
        energy: What the household burns in a year once it took the option, from what it burnt before.
        uses: Energy it uses in a year for its bill, when it is not what the household then burns: a new car
            burns less than the average car of the population.
        sets: What the household owns once it took the option.
        only_if: Which households can take it. The others choose between the other options.
    """

    id: str
    name: Written
    share: Number | None = None
    by_year: ShareByYear | None = None
    price: Number = ZERO
    hurdle: Number = ZERO
    aid: Mapping[str, Aid] = field(default_factory=dict)
    bill: Number = ZERO
    energy: Mapping[str, Number] = field(default_factory=dict)
    uses: Mapping[str, Number] | None = None
    sets: Mapping[str, str] = field(default_factory=dict)
    only_if: Condition = Condition({})

    def all_aid(self, situations: Situations) -> np.ndarray:
        """Return what each row receives from all payers together, in EUR."""
        return sum((aid.read(situations) for aid in self.aid.values()), np.zeros(len(situations)))


@dataclass(frozen=True)
class Way:
    """One market: how many decide each year, between which options, and how a cost changes their choice.

    The reaction to a cost is ``sensitivity``, or ``sales_if_10_percent_cheaper``: how much more is sold then.
    """

    id: str
    name: Written
    options: tuple[Option, ...]
    rate: Number = ONE
    group: str = ""  # one constant for each value of this column, instead of one for all
    observed_in: int | None = None  # year of the shares, when they are followed by year
    sensitivity: Number | None = None
    sales_if_10_percent_cheaper: Number | None = None
    interest: Number = ZERO
    years: Number = ONE
    bill_weight: Number = ONE  # what one euro of bills, or of aid, counts in the choice: 1 as one of price
    aid_weight: Number = ONE


@dataclass(frozen=True)
class Barrier:
    """Why some households do not choose as the others: a ``share`` of them ignores the bills, or the aid."""

    name: Written
    who: Condition
    share: Number
    ignores: str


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
class Shown:
    """A share of households to follow year after year."""

    name: Written
    who: Condition


@dataclass(frozen=True)
class Decision:
    """A decision of households, with its documented values.

    Attributes:
        prices: Price of one unit of each energy when the shares were observed, in EUR. Policies add to it.
        first_year: First year that can be simulated. None: the decision starts with the simulation.
        values: One entry per documented value: name, role, label, unit, value, source, and the assumption
            made when the source does not measure exactly that.
        variants: Documented changes of some values, each with its source.
        assumptions: What this decision leaves out, in plain words.
        check: What to know before reading its results: what it predicted, and what was observed.
        by_group: What to know before reading them for one group of households.
        words: What the words found in the columns mean, for the person who reads the values.
        columns: Columns that the choices read.
        for_classes: Columns that its classes are made from.
        fills: Columns that it adds to the population.
        written: The content of the file, with each id.
    """

    id: str
    name: Written
    ways: tuple[Way, ...]
    who: Condition
    prices: Mapping[str, Number]
    barriers: tuple[Barrier, ...]
    classes: Mapping[str, tuple[tuple[str, Condition], ...]]
    start: Mapping[str, str | float]
    first_year: int | None
    owned: Owned | None
    shown: Mapping[str, Shown]
    values: tuple[Mapping[str, Any], ...]
    variants: tuple[Mapping[str, Any], ...]
    assumptions: tuple[Text, ...]
    check: Text | None
    by_group: Text | None
    words: Mapping[str, Text]
    columns: frozenset[str]
    for_classes: frozenset[str]
    fills: frozenset[str]
    written: Mapping[str, Any]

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
    def changeable(self) -> list[Mapping[str, Any]]:
        """The values that a policy can change."""
        return [entry for entry in self.values if entry["role"] in CHANGED_BY_A_POLICY]

    @property
    def options(self) -> list[Option]:
        """All the options, whatever the way."""
        return [option for way in self.ways for option in way.options]

    @property
    def energies(self) -> set[str]:
        """The energy columns that its options change."""
        named = [set(option.energy) | set(option.uses or ()) for option in self.options]
        return set(self.owned.energies if self.owned else ()).union(*named)

    @property
    def changes(self) -> set[str]:
        """The columns that it fills, or that its options change."""
        taken = {column for option in self.options for column in (*option.sets, *option.energy)}
        return {*self.fills, *taken, *(self.owned.energies if self.owned else ())}

    @property
    def conditions(self) -> list[Condition]:
        """All that it asks of households while they choose: its classes are made before."""
        asked = [self.who, *(option.only_if for option in self.options)]
        return [*asked, *(one.who for one in self.barriers), *(one.who for one in self.shown.values())]

    @property
    def count(self) -> Number:
        """How many of the things decided on each household has: cars, for example."""
        return self.owned.count if self.owned else ONE


def read_exactly(decisions: Sequence[Decision]) -> set[str]:
    """Return the columns that a condition reads, and the energy from which a choice makes one of these."""
    columns = {column for one in decisions for asked in one.conditions for column in asked.columns}
    made = [item for one in decisions for option in one.options for item in option.energy.items()]
    while more := {before for name, of in made if name in columns for before in of.columns} - columns:
        columns |= more
    return columns


@contextmanager
def named(decision: Decision) -> Iterator[None]:
    """Say of which decision an error is."""
    try:
        yield
    except ValueError as exc:
        fix = Text(
            "Correct it, or choose a population that suits it",
            "Corrigez-la, ou choisissez une population qui lui convient",
        )
        raise refusal(decision.name, said(exc), fix) from exc
