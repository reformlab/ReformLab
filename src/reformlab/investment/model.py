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

**The policies.** They add to the price of energy, or change what an option costs and what is ignored. The
constants and the sensitivity stay those read before them.

**The years.** Each year, those who can decide do so at a given rate. The others keep what they have. Nobody
is drawn at random: each household is split between its situations, see ``situations.py``.

**The two paths.** Each year is followed under the law, then under the policies. What the country did, or
will do, without the policies is given by published series: the path under the law goes through them, and the
path under the policies takes from it all that these decisions do not explain. A year is given to who asks
for it, then forgotten: thirty years take no more memory than one.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace

import numpy as np

from reformlab.investment.decision import (
    LIMITS,
    ZERO,
    Condition,
    Decision,
    Number,
    Option,
    Owned,
    Way,
    check_limits,
    named,
    names_of,
    wrong,
)
from reformlab.investment.situations import Situations, about, joined
from reformlab.population.table import columns_by_name
from reformlab.text import Refusal, Text, in_both, listed, number

_FEW = 20  # values of a column that a refusal can list
_MOST_SITUATIONS = 3_000_000  # they take about 2.4 GB, and 10 s for each year and each path
# EUR per unit of energy, for each energy column and each household
Prices = Mapping[str, np.ndarray]
# An amount of each household, for each payer and option (its position)
ByOption = Mapping[tuple[str, int], np.ndarray]


@dataclass(frozen=True)
class Taken:
    """What households take in one market during a year, on one path, and the aid that they receive for it.

    Attributes:
        number: How many each household (columns) can expect to take of each option (rows).
        aid: What each payer gives to each household, in EUR.
        aided: How many of the options taken by each household receive the aid of this payer.
        added, removed: What the policies add to the aid of those who take an option on this path, where they
            raise it, and what they take away where they lower it. By household, in EUR, only for the payers
            and the options (by their position) whose aid they change. Under the law, nobody receives it: it
            is what the same purchases would.
    """

    decision: Decision
    way: Way
    number: np.ndarray
    aid: Mapping[str, np.ndarray]
    aided: Mapping[str, np.ndarray]
    added: ByOption
    removed: ByOption


@dataclass(frozen=True)
class Policies:
    """What the policies change for those who choose.

    Attributes:
        prices: What they add to the price of energy, each year.
        decisions: The same decisions, with the costs and the barriers that the policies set.
        classes: What these decisions read of each household and the others do not: a policy can move the
            limits of a class, or give an aid by the values of another column. One row for each household.
    """

    prices: Mapping[int, Prices]
    decisions: Sequence[Decision]
    classes: Situations

    def applied(self, situations: Situations) -> Situations:
        """Put each household in its class."""
        return situations.with_columns_of(self.classes)


@dataclass(frozen=True)
class Year:
    """What the choices of a year depend on, besides the household that makes them, and what they give.

    Attributes:
        year: None for the first choices, those observed.
        january: What households have on 1 January.
        owners: Share of those who had what an option gives, under the law, in the last year observed: see
            ``_in_the_country``. By decision, way and option.
        prices: What the policies add to the price of energy: nothing under the law.
        policies: Those whose change of the aid is counted, on both paths.
        taken: What households take during the year, in the same order on each path.
    """

    year: int | None
    january: Situations
    owners: Mapping[tuple[str, str, str], float] = field(default_factory=dict)
    prices: Prices = field(default_factory=dict)
    policies: Policies | None = None
    taken: list[Taken] = field(default_factory=list)


@dataclass(frozen=True)
class Choice:
    """What each household that has to choose under the law does in one market, with and without the policies.

    Attributes:
        deciders: How likely it is to choose this year. For cars: how many it replaces.
        before: How likely it is to choose this year and to take each option, without the policies.
        after: The same with the policies.
    """

    decision: Decision
    way: Way
    deciders: np.ndarray
    before: Sequence[np.ndarray]
    after: Sequence[np.ndarray]


@dataclass(frozen=True)
class Cost:
    """What an option costs in EUR, on average: its price, the aid of each payer, and the bills of a year.

    None: the decision does not give it. It is then part of what the share says.
    """

    price: float | None
    aid: Mapping[str, float]
    bill: float | None


@dataclass(frozen=True)
class Offer:
    """What an option is for those who have to choose in a year.

    ``deciders``: how many choose, or how many cars they choose. ``share``: how many of them take this option
    today. The costs are means over those who can take it, None when nobody can.
    """

    decision: Decision
    way: Way
    option: Option
    deciders: float
    share: float
    today: Cost | None
    with_policies: Cost | None


class Model:
    """The decisions of the households of a population, with the constants read on what they chose."""

    def __init__(
        self,
        decisions: Sequence[Decision],
        households: Situations,
        energies: Collection[str] = (),
    ) -> None:
        """Split average households between what they own, then read the constants of each choice.

        A decision can be for those who took another one before it: its constants are read on the households
        that decide once each decision before it has been taken as observed.

        Args:
            decisions: The decisions as they are without the policies.
            households: One row for each, with the columns that they read, except those of what average
                households own: see ``households_read``.
            energies: Energy columns of the population. The others only count what changes: they can be
                below 0.

        Raises:
            ValueError: If nobody decides, if shares do not add up, or if no constants give them.
        """
        self.decisions = decisions
        self.owned = [decision.owned for decision in decisions if decision.owned]
        options = [option for decision in decisions for option in decision.options]
        self._energies = {column for option in options for column in option.energy}
        self._measured = set(energies)
        self.weight = households.weight
        # The class of each household before the policies: they can move its limits
        self._classes = households.only({name for decision in decisions for name in decision.classes})
        self.start = households
        for decision in decisions:
            if decision.owned:
                with named(decision):
                    self.start = self._split(decision.owned, self.start)
        # What options change tells the situations of a household apart. To give two of them the mean of their
        # energies would change who is under a limit, and what each one counts for its bill.
        apart = {column for option in options for column in (*option.sets, *option.energy)}
        for owned in self.owned:
            apart |= {owned.column, *(_if_burnt(column) for column in self._energies & {*owned.energies})}
        self._told_apart = sorted(apart)
        self.constants: dict[tuple[str, str], dict[str, np.ndarray]] = {}
        self.sensitivity: dict[tuple[str, str], Number] = {}
        self._first: dict[str, Situations] = {}  # those who decide, the first time
        households = self.start
        for decision in decisions:
            rows = self._first[decision.id] = households.where(decision.who.met(households))
            _check_numbers(decision, rows)
            for way in decision.ways:
                with named(decision):
                    if not _deciders(decision, way, rows).any():
                        raise _nobody_decides(decision, households)
                    self.sensitivity[decision.id, way.id] = way.sensitivity or _from_sales(
                        decision, way, rows
                    )
                    self.constants[decision.id, way.id] = self._calibrated(decision, way, rows)
            with named(decision):
                households = self._decide(decision, households, Year(None, self.start))

    def follow(self, years: range, policies: Policies) -> Iterator[tuple[Year, Year]]:
        """Follow households from the first year known, and yield each year simulated: see ``Year``.

        First under the law, then with the policies, which are there from the first year simulated on.
        """
        for decision in policies.decisions:
            rows = policies.applied(self._first[decision.id])
            _check_numbers(decision, rows.where(decision.who.met(rows)))
        first = min(decision.first_year or years[0] for decision in self.decisions)
        owners: dict[tuple[str, str, str], float] = {}
        law = changed = self.start
        for year in range(first, years[-1] + 1):
            owners = {**self._owners(year, law), **owners}
            now = [Year(year, law, owners, policies=policies if year in years else None)]
            after = [self._after_a_year(self.decisions, law, now[0], years[0])]
            if year in years:
                now.append(replace(now[0], january=changed, prices=policies.prices[year], taken=[]))
                situations = policies.applied(changed)
                after.append(self._after_a_year(policies.decisions, situations, now[1], years[0]))
            for owned in self.owned:
                factors = _other_changes(owned, after[0], year + 1)
                after = [_multiplied(owned, situations, factors) for situations in after]
            if year in years:
                yield now[0], now[1]
            law, changed = after[0], after[-1]

    def _owners(self, year: int, law: Situations) -> dict[tuple[str, str, str], float]:
        """Return the share of those who have what an option gives, once its last year observed has come."""
        return {
            (decision.id, way.id, option.id): _owners(decision, option, law)
            for decision in self.decisions
            for way in decision.ways
            for option in way.options
            if (series := option.by_year) and series.as_owned and year >= series.last
        }

    def _after_a_year(
        self, decisions: Sequence[Decision], situations: Situations, now: Year, start: int
    ) -> Situations:
        """Let households take each decision in turn. One without a first year starts with the simulation."""
        for decision in decisions:
            if now.year is None or now.year >= (decision.first_year or start):
                with named(decision):
                    situations = self._decide(decision, situations, now)
        return situations

    def energy(self, situations: Situations) -> dict[str, np.ndarray]:
        """Return the energy that each household can expect to burn, for the columns that decisions change."""
        changed = sorted(self._energies.union(*(owned.energies for owned in self.owned)))
        return {column: situations.by_household(situations.columns[column]) for column in changed}

    def choices(self, law: Year, policies: Year) -> Iterator[Choice]:
        """Say what those who choose in a year do without the policies, and what they do with them.

        They are the same households: those who have to choose under the law. ``law`` and ``policies`` are a
        year of ``follow``.
        """
        assert policies.policies
        applied, situations = policies.policies, law.january
        without = replace(law, policies=None, taken=[])
        with_them = replace(without, prices=policies.prices)
        for decision, changed in zip(self.decisions, applied.decisions, strict=True):
            rows = situations.where(decision.who.met(situations))
            for way, changed_way in zip(decision.ways, changed.ways, strict=True):
                part = rows.chance * way.rate.read(rows) * decision.count.read(rows)
                before = self.chances(decision, way, rows, without)
                after = self.chances(changed, changed_way, applied.applied(rows), with_them)
                deciders, *taken = (
                    self._by_household(rows, part * chance)
                    for chance in (np.ones(len(rows)), *before.T, *after.T)
                )
                count = len(way.options)
                yield Choice(decision, way, deciders, taken[:count], taken[count:])
            situations = self._decide(decision, situations, without)

    def offers(self, law: Year, policies: Year) -> Iterator[Offer]:
        """Say what each option costs those who choose in a year, without the policies then with them."""
        assert policies.policies
        applied, situations = policies.policies, law.january
        without = replace(law, policies=None, taken=[])
        for decision, changed in zip(self.decisions, applied.decisions, strict=True):
            rows = situations.where(decision.who.met(situations))
            for way, changed_way in zip(decision.ways, changed.ways, strict=True):
                count = _deciders(decision, way, rows)
                shares = count @ self.chances(decision, way, rows, without) / count.sum()
                billed = bool(decision.prices) or any(option.bill is not ZERO for option in way.options)
                for i, (option, new) in enumerate(zip(way.options, changed_way.options, strict=True)):
                    able = np.where(option.only_if.met(rows), count, 0)
                    today = self._cost(decision, option, rows, {}, able, billed)
                    after = self._cost(changed, new, applied.applied(rows), policies.prices, able, billed)
                    yield Offer(decision, way, option, float(count.sum()), float(shares[i]), today, after)
            situations = self._decide(decision, situations, without)

    def _cost(
        self,
        decision: Decision,
        option: Option,
        rows: Situations,
        added: Prices,
        weight: np.ndarray,
        billed: bool,
    ) -> Cost | None:
        if not weight.any():
            return None

        def mean(amounts: np.ndarray) -> float:
            return float(np.average(amounts, weights=weight))

        given = option.price is not ZERO or not option.sets  # to take nothing costs nothing
        return Cost(
            mean(option.price.read(rows)) if given else None,
            {payer: mean(aid.read(rows)) for payer, aid in option.aid.items()},
            mean(self._bill(decision, option, rows, added)) if billed else None,
        )

    def _split(self, owned: Owned, situations: Situations) -> Situations:
        """Split each average household between the things it may own, and give each part what it burns."""
        states = list(owned.states.values())
        shares = with_the_rest([state.share for state in states], situations)
        in_the_data = with_the_rest([state.in_the_data for state in states], situations)
        if_burnt = {}
        for column in owned.energies:
            burners = in_the_data[:, [i for i, state in enumerate(states) if column in state.burns]]
            if not burners.sum(axis=1).all():
                raise wrong(
                    f"In the data, nobody owns what burns '{column}'",
                    f"Dans les données, personne ne possède ce qui consomme « {column} »",
                )
            if_burnt[_if_burnt(column)] = situations.columns[column] / burners.sum(axis=1)
        situations = situations.with_columns(if_burnt)
        parts = [
            self._own({owned.column: thing}, situations).with_chance(shares[:, i])
            for i, thing in enumerate(owned.states)
        ]
        return joined(parts)

    def _own(self, things: Mapping[str, str], situations: Situations) -> Situations:
        """Change what households own, and the energy that they burn with it."""
        changed = {of[0]: np.full(len(situations), situations.position(*of)) for of in things.items()}
        for owned in self.owned:
            if owned.column in things:
                burns = owned.states[things[owned.column]].burns
                for column in owned.energies:
                    amount = situations.columns[_if_burnt(column)]
                    changed[column] = amount if column in burns else np.zeros(len(situations))
        return situations.with_columns(changed)

    def _after(self, option: Option, rows: Situations) -> Situations:
        """Return the rows once they took an option: what they own, and the energy that they burn."""
        # To twelve digits: two savings leave the same amount whatever their order
        burnt = {column: about(energy.read(rows), 12) for column, energy in option.energy.items()}
        for owned in self.owned:
            # What a new roof saves is still saved after the next boiler. An energy that stops with the thing
            # that burnt it is not a saving
            thing = option.sets.get(owned.column)
            for column in option.energy.keys() & (owned.states[thing].burns if thing else owned.energies):
                needed = rows.with_columns({column: rows.columns[_if_burnt(column)]})
                burnt[_if_burnt(column)] = about(option.energy[column].read(needed), 12)
        return self._own(option.sets, rows).with_columns(burnt)

    def _by_household(self, rows: Situations, amounts: np.ndarray) -> np.ndarray:
        """Add up the amounts of the rows of each household."""
        return np.bincount(rows.household, amounts, minlength=len(self.weight))

    def _decide(self, decision: Decision, situations: Situations, now: Year) -> Situations:
        """Let those who can decide do so during a year: each one is split between what it may choose."""
        facing = decision.who.met(situations)
        rows = situations.where(facing)
        parts = [situations.where(~facing)]
        as_before = np.ones(len(rows))
        for way in decision.ways:
            rate, chances = way.rate.read(rows), self.chances(decision, way, rows, now)
            as_before -= rate
            for option, chance in zip(way.options, chances.T, strict=True):
                parts.append(self._after(option, rows).with_chance(rate * chance))
                self._check_energy(option, parts[-1])
            now.taken.append(self._taken(decision, way, rows, chances, now.policies))
        parts.append(rows.with_chance(as_before))
        found = joined(parts).merged(self._told_apart)
        if len(found) > _MOST_SITUATIONS:
            raise _too_many_situations(len(found), len(self.weight), now.year)
        return found

    def _taken(
        self, decision: Decision, way: Way, rows: Situations, chances: np.ndarray, policies: Policies | None
    ) -> Taken:
        """Count what those who choose take, and the aid that goes with it."""
        number = (rows.chance * way.rate.read(rows) * decision.count.read(rows))[:, None] * chances
        payers = sorted({payer for option in way.options for payer in option.aid})
        aid, aided = ({payer: np.zeros(len(self.weight)) for payer in payers} for _ in range(2))
        for i, option in enumerate(way.options):
            for payer, given in option.aid.items():
                amount = given.read(rows)
                aid[payer] += self._by_household(rows, number[:, i] * amount)
                aided[payer] += self._by_household(rows, number[:, i] * given.share.read(rows) * (amount > 0))
        added: dict[tuple[str, int], np.ndarray] = {}
        removed: dict[tuple[str, int], np.ndarray] = {}
        for (payer, i), more in self._changes_in_aid(decision.id, way.id, rows, policies).items():
            for change, part in ((added, np.maximum(more, 0)), (removed, np.maximum(-more, 0))):
                if part.any():
                    change[payer, i] = self._by_household(rows, number[:, i] * part)
        by_household = np.stack([self._by_household(rows, taken) for taken in number.T])
        return Taken(decision, way, by_household, aid, aided, added, removed)

    def _changes_in_aid(
        self, decision: str, way: str, rows: Situations, policies: Policies | None
    ) -> ByOption:
        """Return what the policies change in the aid of each row, for each payer and option of a market."""
        if policies is None:
            return {}
        before, after = (
            next(one for of in decisions if of.id == decision for one in of.ways if one.id == way)
            for decisions in (self.decisions, policies.decisions)
        )
        with_them = policies.applied(rows)
        without = rows.with_columns_of(self._classes)
        return {
            (payer, i): new.aid[payer].read(with_them) - old.aid[payer].read(without)
            for i, (old, new) in enumerate(zip(before.options, after.options, strict=True))
            for payer in new.aid
        }

    def _check_energy(self, option: Option, taken: Situations) -> None:
        """Refuse an option after which households would burn less than nothing: their tax would be a gift."""
        for column in sorted(option.energy.keys() & self._measured):
            for burnt in taken.columns[column][taken.columns[column] < -1e-9][:1]:
                known, left, name = (
                    columns_by_name([]).get(column),
                    number(burnt, ",.0f"),
                    in_both(option.name),
                )
                unit = known.unit if known and known.unit else Text("a year", "par an")
                raise wrong(
                    f"With '{name.en}', a household would burn {left.en} {unit.en} of '{column}': save less, "
                    "or a part of what it burns, with 'times'",
                    f"Avec « {name.fr} », un ménage consommerait {left.fr} {unit.fr} de « {column} » : "
                    "économisez moins, ou une part de sa consommation, avec « times »",
                )

    def chances(self, decision: Decision, way: Way, rows: Situations, now: Year) -> np.ndarray:
        """Return the chance of each option (columns) for each row, when it decides in this year."""
        names, group = _groups(way, rows)
        known = self.constants[decision.id, way.id]
        of_groups = np.array([known[str(name)] for name in names]).reshape(-1, len(way.options))
        constants = of_groups[group] + _moved(decision, way, now)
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
        possible = np.stack([option.only_if.met(rows) for option in way.options], axis=1)
        if not possible.any(axis=1).all():
            raise wrong(
                "Some households cannot take any option: leave one without 'only_if'",
                "Des ménages ne peuvent prendre aucune option : laissez-en une sans « only_if »",
            )
        for i, option in enumerate(way.options):
            costs[:, i] = option.price.read(rows) + option.hurdle.read(rows)
            if "aid" not in ignored:
                costs[:, i] -= way.aid_weight.read(rows) * option.all_aid(rows)
            if "bills" not in ignored:
                costs[:, i] += a_euro_a_year * self._bill(decision, option, rows, added)
        if not np.isfinite(costs).all():
            raise wrong("A cost is divided by 0", "Un coût est divisé par 0")
        sensitivity = self.sensitivity[decision.id, way.id].read(rows)
        return np.where(possible, sensitivity[:, None] * costs / 1000, -np.inf)

    def _bill(self, decision: Decision, option: Option, rows: Situations, added: Prices) -> np.ndarray:
        """Return what each row pays in a year once it took the option: its energy, and what goes with it."""
        if option.uses is None:
            used = self._after(option, rows).columns
        else:
            used = {column: use.read(rows) for column, use in option.uses.items()}
        bill = option.bill.read(rows)
        for column in sorted(used.keys() & (decision.prices.keys() | added.keys())):
            price = decision.prices.get(column, ZERO).read(rows)
            if column in added:
                price = price + added[column][rows.household]
            bill = bill + price * used[column]
        return bill

    def _calibrated(self, decision: Decision, way: Way, rows: Situations) -> dict[str, np.ndarray]:
        """Read the constants of a choice on the shares observed, for each group that has its own."""
        kinds = _by_barrier(decision, rows)
        values = np.concatenate([self._values(decision, way, rows, {}, ignored) for _, ignored in kinds])
        deciders = np.concatenate([_deciders(decision, way, rows) * part for part, _ in kinds])
        observed = np.tile(with_the_rest([option.share for option in way.options], rows), (len(kinds), 1))
        names, group = _groups(way, rows)
        groups = np.tile(group, len(kinds))
        constants = {}
        for i, name in enumerate(names):
            these = groups == i
            weights = deciders[these] if deciders[these].any() else np.ones(these.sum())
            share = np.average(observed[these], axis=0, weights=weights)
            constants[str(name)] = calibrate(values[these], weights, share)
        return constants


def _if_burnt(column: str) -> str:
    """Name the column of what a household would burn of an energy if it owned what burns it."""
    return f"{column} if burnt"


def _check_numbers(decision: Decision, rows: Situations) -> None:
    """Refuse a number that means nothing: a rate of 150 %, or a dearer option that is more chosen."""
    parts = [*decision.ways, *decision.options, *decision.barriers]
    with named(decision):
        numbers = [("rate", np.sum([way.rate.read(rows) for way in decision.ways], axis=0))]
        for part, name in ((part, name) for part in parts for name in LIMITS):
            if isinstance(given := getattr(part, name, None), Number):
                numbers.append((name, given.read(rows)))
        for given in (aid for option in decision.options for aid in option.aid.values()):
            numbers += [("aid", given.amount.read(rows)), ("share", given.share.read(rows))]
        for name, found in numbers:
            check_limits(name, name, found)
        for option in decision.options:
            able = rows.where(option.only_if.met(rows))
            aid, price = option.all_aid(able), option.price.read(able)
            for i in np.flatnonzero((aid > price) & (price > 0))[:1]:
                given, paid, name_ = number(aid[i], ",.0f"), number(price[i], ",.0f"), in_both(option.name)
                raise wrong(
                    f"The aid for '{name_.en}' is {given.en} EUR, more than its price, {paid.en} EUR",
                    f"L'aide pour « {name_.fr} » est de {given.fr} euros, plus que son prix, {paid.fr} euros",
                )


def _nobody_decides(decision: Decision, households: Situations) -> ValueError:
    """Say that no household can decide, and what the columns of the condition hold."""
    held = [
        Text(f"'{column}' holds {listed(values).en}", f"« {column} » contient {listed(values).fr}")
        for column in decision.who.accepted
        if len(values := names_of(households.values(column)[0].tolist())) <= _FEW
    ]
    return wrong(
        "Nobody decides in the first year: no household meets 'who', or 'rate' is 0. "
        + "; ".join(text.en for text in held),
        "Personne ne décide la première année : aucun ménage ne remplit « who », ou « rate » est nul. "
        + " ; ".join(text.fr for text in held),
    )


def _too_many_situations(count: int, households: int, year: int | None) -> Refusal:
    """Say why a run stops: a choice that can be made again multiplies what a household may own and burn."""
    found, most, each = number(count), number(_MOST_SITUATIONS), number(count / households, ".0f")
    when = Text(f"In {year}", f"En {year}") if year else Text("At the start", "Au départ")
    return Refusal(
        Text("This run would be too large", "Cette simulation serait trop lourde"),
        Text(
            f"{when.en}, choices split households between {found.en} situations, by what they own and burn: "
            f"{each.en} for each kind of household. A run can follow {most.en}, and each year adds some",
            f"{when.fr}, les choix répartissent les ménages entre {found.fr} situations, selon ce qu'ils "
            f"possèdent et consomment : {each.fr} par type de ménage. Une simulation peut en suivre "
            f"{most.fr}, et chaque année en ajoute",
        ),
        Text(
            "Simulate fewer years, or let each option that changes an energy be taken once, with 'sets' and "
            "'who': taken again, it leaves another amount each time",
            "Simulez moins d'années, ou faites que chaque option qui change une énergie ne se prenne qu'une "
            "fois, avec « sets » et « who » : reprise, elle laisse à chaque fois une autre quantité",
        ),
    )


def _deciders(decision: Decision, way: Way, rows: Situations) -> np.ndarray:
    """Return how many households each row stands for that choose in a year, or how many cars they choose."""
    return np.asarray(rows.weight * rows.chance * way.rate.read(rows) * decision.count.read(rows))


def _from_sales(decision: Decision, way: Way, rows: Situations) -> Number:
    """Return the sensitivity for which so much more is sold, all options together, when they cost 10 % less.

    This holds for households that are alike. Those that differ, by their aid for example, react a little
    less or more together.
    """
    assert way.sales_if_10_percent_cheaper is not None
    observed = with_the_rest([option.share for option in way.options], rows)
    prices = np.stack([option.price.read(rows) for option in way.options], axis=1)
    weights = _deciders(decision, way, rows)
    sold = float(np.average((observed * (prices > 0)).sum(axis=1), weights=weights))
    spent = float(np.average((observed * prices).sum(axis=1), weights=weights))
    if not 0 < sold < 1:
        raise wrong(
            "To know what is sold when all is 10 % cheaper, some options need a price above 0, and one must "
            "cost nothing",
            "Pour savoir ce qui se vend quand tout coûte 10 % de moins, il faut des options dont le prix "
            "dépasse 0, et une qui ne coûte rien",
        )
    more = np.log(1 + np.average(way.sales_if_10_percent_cheaper.read(rows), weights=weights))
    return Number(float(-more / (0.1 * spent / sold / 1000 * (1 - sold))))


def _by_barrier(decision: Decision, rows: Situations) -> list[tuple[np.ndarray, frozenset[str]]]:
    """Split those who decide by the costs that they ignore: the share of each kind, and these costs."""
    kinds = [(np.ones(len(rows)), frozenset[str]())]
    for barrier in decision.barriers:
        share = np.where(barrier.who.met(rows), barrier.share.read(rows), 0)
        kinds = [(part * (1 - share), ignored) for part, ignored in kinds] + [
            (part * share, ignored | {barrier.ignores}) for part, ignored in kinds
        ]
    return kinds


def _groups(way: Way, rows: Situations) -> tuple[np.ndarray, np.ndarray]:
    """Return the names of the groups, then the group of each row. Each group has its own constants."""
    return rows.values(way.group) if way.group else (np.array(["all"]), np.zeros(len(rows), dtype=int))


def _moved(decision: Decision, way: Way, now: Year) -> np.ndarray:
    """Return how far each option has moved in the whole country since the year of the constants, in logs."""
    if way.observed_in is None or now.year is None:
        return np.zeros(len(way.options))
    today = [_in_the_country(decision, way, option, now) for option in way.options]
    then = [option.by_year.in_year(way.observed_in) if option.by_year else None for option in way.options]
    return np.asarray(_log(today) - _log(then))


def _in_the_country(decision: Decision, way: Way, option: Option, now: Year) -> float | None:
    """Return the share of an option in the whole country in a year, None if it is not followed.

    An option that comes from what households own, such as a used electric car, follows how many own it since
    the last year observed, or since the first year followed if it is later.
    """
    series = option.by_year
    if series is None or now.year is None:
        return None
    if now.year <= series.last or not series.as_owned:
        return series.in_year(now.year)
    owners = _owners(decision, option, now.january)
    return min(1.0, series.observed[series.last] / now.owners[decision.id, way.id, option.id] * owners)


def _owners(decision: Decision, option: Option, situations: Situations) -> float:
    """Return the share of those who have what an option gives, among households, or among cars."""
    owners = Condition({column: (thing,) for column, thing in option.sets.items()})
    return situations.share(owners.met(situations), decision.count.read(situations))


def _log(shares: Sequence[float | None]) -> np.ndarray:
    """Return the logarithm of shares, one of which takes the rest. A share of 0 is raised a little."""
    rest = 1 - sum(share for share in shares if share is not None)
    known = np.array([rest if share is None else share for share in shares])
    return np.asarray(np.log(np.clip(known, 1e-12, 1 - 1e-12)))


def _other_changes(owned: Owned, law: Situations, year: int) -> dict[str, float]:
    """Return what the owners of each thing are multiplied by at the end of a year, besides these decisions.

    It brings those of the path under the law to their published number of the next year, ``year``.
    """
    count = owned.count.read(law)
    return {
        thing: state.by_year.in_year(year) / law.share(Condition({owned.column: (thing,)}).met(law), count)
        for thing, state in owned.states.items()
        if state.by_year
    }


def _multiplied(owned: Owned, situations: Situations, factors: Mapping[str, float]) -> Situations:
    """Multiply the owners of each thing. Those who own none of them make up the rest."""
    if not factors:
        return situations
    things, factor = situations.columns[owned.column], np.ones(len(situations))
    for thing, multiplied in factors.items():
        factor[things == situations.position(owned.column, thing)] = multiplied
    rest = ~Condition({owned.column: tuple(factors)}).met(situations)
    left = 1 - situations.by_household(np.where(rest, 0, factor))
    factor[rest] = (left / situations.by_household(rest))[situations.household[rest]]
    return situations.with_chance(factor)


# --- The logit model ---

_SHARES_DO_NOT_ADD_UP = Text(
    "The shares must be 0 or more, and add up to 100%",
    "Les parts doivent être positives ou nulles, et leur somme doit faire 100 %",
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
    raise wrong(
        "No constants give the observed shares: can enough households take each option?",
        "Aucune constante ne donne les parts observées : chaque option a-t-elle assez de ménages ?",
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
