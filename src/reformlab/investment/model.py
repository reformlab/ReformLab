# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The model of every decision: how likely each option is, and what households own after some years.

**The choice.** A household gives each option a value: a constant, which stands for all that is not a cost,
plus a sensitivity times the cost (negative: dearer is less chosen). The chance of an option is then
``exp(value) / sum of exp(values)``: this is the logit model. Two things follow:

- the constants are read on the shares observed, whatever the sensitivity;
- a policy moves the chances from these shares, by the sensitivity times what it changes in the cost.

So an observed share says nothing of the reaction to a cost, which has to come from a study.

**The barriers.** A household is split between those who count every cost and those who ignore the bills, or
the aid. The constants are read on all of them together, so a barrier does not change today's shares: it
changes who takes what, and how a policy moves them.

**The years.** Each year, those who can decide do so at a given rate. The others keep what they have. Nobody
is drawn at random: each household is split between its situations, see ``situations.py``.

**The two paths.** The same years are followed under the law, then under the policies. What the country did,
or will do, without the policies is given by published series: the path under the law goes through them, and
the path under the policies takes from it all that these decisions do not explain.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from reformlab.investment.decision import ZERO, Condition, Decision, Number, Option, Owned, Way
from reformlab.investment.situations import Situations, joined
from reformlab.text import Text

# EUR per unit of energy, for each energy column and each household
Prices = Mapping[str, np.ndarray]


@dataclass(frozen=True)
class Path:
    """What households have on 1 January of each year, and what the country did besides these decisions.

    ``other_changes``: at the end of a year, the number of owners of a thing is multiplied by this factor. The
    key is the year that starts then, the column and the thing.
    """

    situations: dict[int, Situations] = field(default_factory=dict)
    other_changes: dict[tuple[int, str, str], float] = field(default_factory=dict)


@dataclass(frozen=True)
class Year:
    """What the choices of a year depend on, besides the household that makes them."""

    year: int
    january: Situations
    prices: Prices
    law: Path


class Model:
    """The decisions of the households of a population, with the constants read on what they chose."""

    def __init__(
        self, decisions: Sequence[Decision], columns: Mapping[str, np.ndarray], weight: np.ndarray
    ) -> None:
        """Split average households between what they own, then read the constants of each choice.

        Args:
            columns: The columns that the decisions read, except those of what average households own.
            weight: Number of households that each row stands for.

        Raises:
            ValueError: If shares do not add up, or if no constants give them.
        """
        self.decisions = decisions
        self.owned = [decision.owned for decision in decisions if decision.owned]
        options = [option for decision in decisions for way in decision.ways for option in way.options]
        self._things = sorted({column for option in options for column in option.sets})
        self._energies = {column for option in options for column in option.energy}
        self._if_burnt: dict[str, np.ndarray] = {}  # energy of a household that owns what burns it
        self.start = Situations.of(columns, weight)
        for owned in self.owned:
            self.start = self._split(owned, self.start)
        self.constants = {
            (decision.id, way.id): self._calibrated(decision, way)
            for decision in decisions
            for way in decision.ways
        }

    def follow(self, last_year: int, prices: Mapping[int, Prices], law: Path | None = None) -> Path:
        """Follow households from the first year known to ``last_year``.

        Args:
            prices: What the policies add to the price of energy, for each year when they change it.
            law: The path under the law. None: this one is the path under the law.
        """
        first = min(decision.first_year or last_year for decision in self.decisions)
        path = Path({first: self.start})
        for year in range(first, last_year):
            situations = path.situations[year]
            now = Year(year, situations, prices.get(year, {}), law or path)
            for decision in self.decisions:
                situations = self._decide(decision, situations, now)
            for owned in self.owned:
                situations = _other_changes(owned, situations, year + 1, path, law)
            path.situations[year + 1] = situations
        return path

    def energy(self, situations: Situations) -> dict[str, np.ndarray]:
        """Return the energy that each household can expect to burn, for the columns that decisions change."""
        changed = sorted(self._energies | self._if_burnt.keys())
        return {column: situations.by_household(situations.columns[column]) for column in changed}

    def _split(self, owned: Owned, situations: Situations) -> Situations:
        """Split each average household between the things it may own, and give each part what it burns."""
        states = list(owned.states.values())
        shares = with_the_rest([state.share for state in states], situations)
        in_the_data = with_the_rest([state.in_the_data for state in states], situations)
        for column in owned.energies:
            burners = [i for i, state in enumerate(states) if column in state.burns]
            self._if_burnt[column] = situations.columns[column] / in_the_data[:, burners].sum(axis=1)
        parts = [
            self._own({owned.column: thing}, situations).with_chance(shares[:, i])
            for i, thing in enumerate(owned.states)
        ]
        return joined(parts)

    def _own(self, things: Mapping[str, str], situations: Situations) -> Situations:
        """Change what households own, and the energy that they burn with it."""
        changed = {column: np.full(len(situations), thing) for column, thing in things.items()}
        for owned in self.owned:
            if owned.column in things:
                burns = owned.states[things[owned.column]].burns
                for column in owned.energies:
                    amount = self._if_burnt[column][situations.household]
                    changed[column] = amount if column in burns else np.zeros(len(situations))
        return situations.with_columns(changed)

    def _after(self, option: Option, rows: Situations) -> Situations:
        """Return the rows once they took an option: what they own, and the energy that they burn."""
        burnt = {column: energy.read(rows) for column, energy in option.energy.items()}
        return self._own(option.sets, rows).with_columns(burnt)

    def _decide(self, decision: Decision, situations: Situations, now: Year) -> Situations:
        """Let those who can decide do so during a year: each one is split between what it may choose."""
        facing = decision.who.met(situations)
        if not facing.any():
            return situations
        rows = situations.where(facing)
        parts = [situations.where(~facing)]
        as_before = np.ones(len(rows))
        for way in decision.ways:
            rate, chances = way.rate.read(rows), self.chances(decision, way, rows, now)
            as_before -= rate
            for option, chance in zip(way.options, chances.T, strict=True):
                parts.append(self._after(option, rows).with_chance(rate * chance))
        parts.append(rows.with_chance(as_before))
        return joined(parts).merged(self._things)

    def chances(self, decision: Decision, way: Way, rows: Situations, now: Year) -> np.ndarray:
        """Return the chance of each option (columns) for each row, when it decides in this year."""
        names, group = np.unique(_groups(way, rows), return_inverse=True)
        known = self.constants[decision.id, way.id]
        constants = np.array([known[str(name)] for name in names])[group] + _moved(decision, way, now)
        chances = np.zeros(constants.shape)
        for part, ignored in _by_barrier(decision, rows):
            values = self._values(decision, way, rows, now.prices, ignored)
            chances += part[:, None] * shares(values + constants)
        return chances

    def _values(
        self, decision: Decision, way: Way, rows: Situations, added: Prices, ignored: frozenset[str]
    ) -> np.ndarray:
        """Return the value of each option (columns) for each row, without its constant.

        Args:
            added: What the policies add to the price of each energy.
            ignored: The costs that these households do not count: ``bills``, ``aid``.
        """
        a_euro_a_year = way.bill_weight.read(rows) * present_value(
            way.interest.read(rows), way.years.read(rows)
        )
        costs = np.zeros((len(rows), len(way.options)))
        for i, option in enumerate(way.options):
            costs[:, i] = option.price.read(rows)
            if "aid" not in ignored:
                costs[:, i] -= option.aid.read(rows)
            if "bills" not in ignored:
                costs[:, i] += a_euro_a_year * self._bill(decision, option, rows, added)
        return np.asarray(way.sensitivity.read(rows)[:, None] * costs / 1000)

    def _bill(self, decision: Decision, option: Option, rows: Situations, added: Prices) -> np.ndarray:
        """Return what each row pays in a year for energy, once it took the option."""
        if option.uses is None:
            used = self._after(option, rows).columns
        else:
            used = {column: use.read(rows) for column, use in option.uses.items()}
        bill = np.zeros(len(rows))
        for column in sorted(used.keys() & (decision.prices.keys() | added.keys())):
            price = decision.prices.get(column, ZERO).read(rows)
            if column in added:
                price = price + added[column][rows.household]
            bill += price * used[column]
        return bill

    def _calibrated(self, decision: Decision, way: Way) -> dict[str, np.ndarray]:
        """Read the constants of a choice on the shares observed, for each group that has its own."""
        rows = self.start.where(decision.who.met(self.start))
        kinds = _by_barrier(decision, rows)
        values = np.concatenate([self._values(decision, way, rows, {}, ignored) for _, ignored in kinds])
        deciders = rows.weight * rows.chance * way.rate.read(rows) * decision.count.read(rows)
        deciders = np.concatenate([deciders * part for part, _ in kinds])
        observed = np.tile(with_the_rest([option.share for option in way.options], rows), (len(kinds), 1))
        groups = np.tile(_groups(way, rows), len(kinds))
        constants = {}
        for name in np.unique(groups):
            these = groups == name
            share = np.average(observed[these], axis=0, weights=deciders[these])
            constants[str(name)] = calibrate(values[these], deciders[these], share)
        return constants


def _by_barrier(decision: Decision, rows: Situations) -> list[tuple[np.ndarray, frozenset[str]]]:
    """Split those who decide by the costs that they ignore: the share of each kind, and these costs."""
    kinds = [(np.ones(len(rows)), frozenset[str]())]
    for barrier in decision.barriers:
        share = np.where(barrier.who.met(rows), barrier.share.read(rows), 0)
        kinds = [(part * (1 - share), ignored) for part, ignored in kinds] + [
            (part * share, ignored | {barrier.ignores}) for part, ignored in kinds
        ]
    return kinds


def _groups(way: Way, rows: Situations) -> np.ndarray:
    """Return the group of each row. Each group has its own constants."""
    return rows.columns[way.group] if way.group else np.full(len(rows), "all")


def _moved(decision: Decision, way: Way, now: Year) -> np.ndarray:
    """Return how far each option has moved in the whole country since the year of the constants, in logs."""
    if way.observed_in is None:
        return np.zeros(len(way.options))
    today = [_in_the_country(decision, option, now) for option in way.options]
    then = [option.by_year.in_year(way.observed_in) if option.by_year else None for option in way.options]
    return np.asarray(_log(today) - _log(then))


def _in_the_country(decision: Decision, option: Option, now: Year) -> float | None:
    """Return the share of an option in the whole country in a year, None if it is not followed.

    An option that comes from what households own, such as a used electric car, follows how many own it.
    """
    series = option.by_year
    if series is None:
        return None
    if now.year <= series.last or not series.as_owned:
        return series.in_year(now.year)
    owners, count = Condition({column: (thing,) for column, thing in option.sets.items()}), decision.count
    known = now.law.situations[series.last]
    ratio = series.observed[series.last] / known.share(owners.met(known), count.read(known))
    return min(1.0, ratio * now.january.share(owners.met(now.january), count.read(now.january)))


def _log(shares: Sequence[float | None]) -> np.ndarray:
    """Return the logarithm of shares, one of which takes the rest. A share of 0 is raised a little."""
    rest = 1 - sum(share for share in shares if share is not None)
    known = np.array([rest if share is None else share for share in shares])
    return np.asarray(np.log(np.clip(known, 1e-12, 1 - 1e-12)))


def _other_changes(
    owned: Owned, situations: Situations, year: int, path: Path, law: Path | None
) -> Situations:
    """Follow the published number of owners of each thing. Those who own none of them make up the rest."""
    followed = {thing: state.by_year for thing, state in owned.states.items() if state.by_year}
    if not followed:
        return situations
    things, count = situations.columns[owned.column], owned.count.read(situations)
    factor = np.ones(len(situations))
    for thing, series in followed.items():
        if law is None:
            multiplied = series.in_year(year) / situations.share(things == thing, count)
        else:
            multiplied = law.other_changes[year, owned.column, thing]
        path.other_changes[year, owned.column, thing] = multiplied
        factor[things == thing] = multiplied
    rest = ~np.isin(things, list(followed))
    left = 1 - situations.by_household(np.where(rest, 0, factor))
    factor[rest] = (left / situations.by_household(rest))[situations.household[rest]]
    return situations.with_chance(factor)


# --- The logit model ---

_SHARES_DO_NOT_ADD_UP = Text(
    "The shares must be 0 or more, and add up to 1",
    "Les parts doivent être positives ou nulles, et leur somme doit faire 1",
)


def shares(values: np.ndarray) -> np.ndarray:
    """Return the probability of each option (columns) for each household (rows).

    An option that a household cannot take has a value of minus infinity.
    """
    odds = np.exp(values - values.max(axis=1, keepdims=True))  # the highest is 1: no overflow
    return np.asarray(odds / odds.sum(axis=1, keepdims=True))


def calibrate(values: np.ndarray, weights: np.ndarray, observed: np.ndarray) -> np.ndarray:
    """Return the constant of each option for which all households together choose as observed.

    Args:
        values: Value of each option (columns) for each household (rows), without the constants.
        weights: Number of households that each row stands for.
        observed: Share of each option, adding up to 1. An option that nobody took is never taken.
            The first one taken has a constant of 0: only differences between options count.

    Raises:
        ValueError: If no constants give these shares, for example because too few households
            can take an option.
    """
    if (observed < 0).any() or not np.isclose(observed.sum(), 1):
        raise ValueError(_SHARES_DO_NOT_ADD_UP)
    taken = observed > 0
    constants: np.ndarray = np.where(taken, 0.0, -np.inf)
    for _ in range(1_000):
        chosen = np.average(shares(values + constants), axis=0, weights=weights)
        if not chosen[taken].all():
            break
        gap = np.log(observed[taken] / chosen[taken])
        if np.abs(gap).max() < 1e-10:
            return np.asarray(constants - constants[taken][0])
        constants[taken] += gap
    raise ValueError(
        Text(
            "No constants give the observed shares: can enough households take each option?",
            "Aucune constante ne donne les parts observées : assez de ménages peuvent-ils prendre chaque "
            "option ?",
        )
    )


def with_the_rest(numbers: Sequence[Number | None], situations: Situations) -> np.ndarray:
    """Read the share of each thing (columns) for each row. The one that is not given takes the rest.

    Raises:
        ValueError: If a share is negative, or if they do not add up to 1.
    """
    known = [None if number is None else number.read(situations) for number in numbers]
    rest = 1 - sum((share for share in known if share is not None), start=np.zeros(len(situations)))
    table = np.stack([rest if share is None else share for share in known], axis=1)
    if (table < 0).any() or not np.allclose(table.sum(axis=1), 1):
        raise ValueError(_SHARES_DO_NOT_ADD_UP)
    return table


def present_value(interest: np.ndarray, years: np.ndarray) -> np.ndarray:
    """Return what one euro a year for some years is worth on the day of the choice."""
    with np.errstate(invalid="ignore"):
        return np.where(interest == 0, years, (1 - (1 + interest) ** -years) / interest)
