# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The decisions of households during one run, under its policies and under today's law."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property, partial
from itertools import chain
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.emission_factors import KG_CO2_PER_UNIT
from reformlab.data.weights import household_tenths, household_weights
from reformlab.indicators.groups import DECILE, check_group_by
from reformlab.investment.aid import INVESTMENT_DECISIONS, Added, AddedByYear, added, aid_by_year
from reformlab.investment.decision import Decision, named, refusal
from reformlab.investment.model import Model, Offer, Policies, Year
from reformlab.investment.reader import (
    DECISIONS_FOLDER,
    check_together,
    read_decision,
    with_policy,
    with_variant,
)
from reformlab.orchestrator.panel import kinds_of_household, own_columns
from reformlab.orchestrator.panel import values_of as values_of_column
from reformlab.rules.numbers import ONE, TENTH, YEAR, class_of, names_of
from reformlab.rules.situations import Situations, alike, joined
from reformlab.templates.carbon_tax.compute import ENERGY_COLUMN_TO_FACTOR
from reformlab.templates.context import Became, Choices
from reformlab.templates.current_law import CURRENT_LAW_RATE, CURRENT_LAW_SOURCE, current_law
from reformlab.templates.purchase_aid import AID_RECEIVED, BUYERS, STATE
from reformlab.templates.schema import CarbonTaxParameters, PolicyParameters
from reformlab.templates.sensitivity import (
    CENTRAL,
    Variant,
    VariantResult,
    household_sensitivity,
    rate_paid,
)
from reformlab.text import Refusal, Text, Written, in_both

if TYPE_CHECKING:
    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.computation.types import ComputationResult, PopulationData
    from reformlab.governance.manifest import AssumptionEntry
    from reformlab.templates.schema import PolicyConfig

TENTHS = range(1, 11)

# A documented value like those of the decisions, but that belongs to none of them
VAT: dict[str, Any] = {
    "name": "vat",
    "role": "tax",
    "label": Text("VAT paid on the carbon tax", "TVA payée sur la taxe carbone"),
    "unit": Text.same("%"),
    "value": 20,
    "source": Text.same("SDES, Bilan énergétique de la France pour 2017, figure 1.3.3.1"),
}

# What the model leaves out, whatever the decision. The files say what is particular to theirs
LEFT_OUT = (
    Text(
        "Households expect the carbon tax of the year they choose to stay the same.",
        "Les ménages s'attendent à ce que la taxe carbone de l'année de leur choix ne change plus.",
    ),
    Text(
        "Policies change what is chosen, not when households choose nor how much they use what they have.",
        "Les politiques changent ce qui est choisi, pas le moment du choix ni l'usage de ce que l'on a.",
    ),
    Text(
        "What is chosen in a year counts from the next 1 January.",
        "Ce qui est choisi dans l'année compte à partir du 1er janvier suivant.",
    ),
    Text(
        "Choosing changes incomes by the carbon tax only: neither the price of what is chosen, nor the aid "
        "received, nor the tax paid on it, nor the energy that is not taxed.",
        "Choisir ne change les revenus que par la taxe carbone : ni par le prix de ce qui est choisi, ni par "
        "l'aide reçue, ni par la taxe payée à l'achat, ni par l'énergie non taxée.",
    ),
    Text(
        "The public budget counts the taxes and the aid that the State pays. Everyone who takes an option "
        "receives its aid, unless the decision gives the share of those who do.",
        "Le budget public compte les taxes et les aides que verse l'État. Tous ceux qui prennent une option "
        "reçoivent ses aides, sauf si la décision donne la part de ceux qui les reçoivent.",
    ),
)

# A purchase can change what a later one gives right to
ANOTHER_AID_OPENED = Text(
    "What goes at most to those who would have chosen the same counts the aids whose rule a policy changes. "
    "When a purchase that a policy helps, such as a new roof, opens a larger aid for a later one, this "
    "larger aid is in the cost only, even if a policy also changes its rule.",
    "Ce qui va au plus à ceux qui auraient fait le même choix compte les aides dont une politique change la "
    "règle. Quand un achat aidé par une politique, comme un toit neuf, ouvre une aide plus forte pour un "
    "achat suivant, cette aide plus forte n'est que dans le coût, même si une politique change aussi sa "
    "règle.",
)


_PATHS = ("policies", "law")


class InvestmentAdapter:
    """Run an adapter on what households have become each year."""

    def __init__(self, adapter: ComputationAdapter, choices: Callable[[int], Choices]) -> None:
        self._adapter = adapter
        self._choices = choices

    def version(self) -> str:
        """Return the version of the adapter that computes the taxes."""
        return self._adapter.version()

    def compute(self, population: PopulationData, policy: PolicyConfig, period: int) -> ComputationResult:
        """Compute one year of a policy."""
        context = replace(population.context, choices=self._choices(period))
        return self._adapter.compute(replace(population, context=context), policy, period)


@dataclass(frozen=True)
class OnAPath:
    """What is kept of a year on one path, for each kind of household.

    Attributes:
        energies: The change of its energy: see ``Choices``.
        situations: Those that it may be in, with what the policies read: see ``Became``.
        own: How many of each thing followed it can expect to own on 1 January, such as electric cars, and
            ``out_of`` how many, such as its cars. ``shares``: this share among all households.
        given: What each payer gives it (``aid``), and for how many of the options taken (``aided``).
    """

    energies: Mapping[str, np.ndarray]
    situations: Situations
    own: Mapping[str, np.ndarray]
    out_of: Mapping[str, np.ndarray]
    shares: Mapping[str, float]
    given: Mapping[tuple[str, str], np.ndarray]


@dataclass(frozen=True)
class OfAYear:
    """What is kept of a year, for one group of decisions.

    Attributes:
        kind: The one of each household of the population.
        added: What the policies change in each market, by decision and way.
        chosen: For each option, its decision, its way and its name, then four numbers (rows) in each group
            of households (columns): see ``InvestmentRun.choices``.
    """

    kind: np.ndarray
    law: OnAPath
    policies: OnAPath
    added: Mapping[tuple[str, str], Added]
    chosen: Sequence[tuple[dict[str, str], np.ndarray]]


# By year, and by group of decisions: see ``InvestmentRun._apart``
Outcome = Mapping[tuple[int, int], OfAYear]


@dataclass(frozen=True)
class Figures:
    """What the results take from the result, then from each documented variant of a decision."""

    variant: Variant
    shares: Mapping[tuple[int, str], tuple[float, float]]
    """Each share to follow, by year and name: with the policies, then under the law."""
    added: AddedByYear
    effects: Mapping[int, VariantResult]
    chosen: Mapping[tuple[int, int], Sequence[tuple[dict[str, str], np.ndarray]]]


@dataclass(frozen=True)
class Followed:
    """The households that some decisions follow, one of each kind: see ``InvestmentRun._followed``.

    Attributes:
        changed: What the policies change.
        kind: The one of each household of the population.
        burnt: The energy of each kind before any choice.
        grouped: How many households each kind (rows) has in each group (columns).
        read: The columns that the policies read, whether a decision changes them or not.
    """

    model: Model
    changed: Policies
    kind: np.ndarray
    burnt: Mapping[str, np.ndarray]
    grouped: np.ndarray
    read: set[str]

    def keep(self, law: Year, policies: Year) -> OfAYear:
        """Take from a year all that the results need."""
        markets = zip(law.taken, policies.taken, strict=True)
        changes = {(a.decision.id, a.way.id): added(self.model.weight, a, b) for a, b in markets}
        chosen = [*self._chosen(law, policies)]
        return OfAYear(self.kind, self._on_a_path(law), self._on_a_path(policies), changes, chosen)

    def _chosen(self, law: Year, policies: Year) -> Iterator[tuple[dict[str, str], np.ndarray]]:
        """Count, in each group, those who choose, those who take each option without the policies and with
        them, and how many more take it."""
        for choice, before, after in zip(
            self.model.choices(law, policies), law.taken, policies.taken, strict=True
        ):
            more = after.number - before.number
            for i, option in enumerate(choice.way.options):
                counts = np.stack([choice.deciders, choice.before[i], choice.after[i], more[i]])
                name = {"decision": choice.decision.id, "way": choice.way.id, "option": option.id}
                yield name, counts @ self.grouped

    def _on_a_path(self, now: Year) -> OnAPath:
        burnt, rows, weight = self.model.energy(now.january), now.january, self.model.weight
        own, out_of = {}, {}
        for decision in self.model.decisions:
            count = decision.count.read(rows)
            for name, shown in decision.shown.items():
                own[name] = rows.by_household(count * shown.who.met(rows))
                out_of[name] = rows.by_household(count)
        energies = {
            name: _change(burnt[name], before) for name, before in self.burnt.items() if name in burnt
        }
        given: dict[tuple[str, str], np.ndarray] = {}
        for one in now.taken:
            for what, by_payer in (("aid", one.aid), ("aided", one.aided)):
                for payer, amounts in by_payer.items():
                    given[what, payer] = given.get((what, payer), 0) + amounts
        return OnAPath(
            energies,
            self._read_by_policies(rows),
            own,
            out_of,
            {name: float(weight @ own[name] / (weight @ out_of[name])) for name in own},
            given,
        )

    def _read_by_policies(self, rows: Situations) -> Situations:
        """Keep what the policies read of what the decisions change, for each situation that a kind may be in.

        A household without a car has no kind of car: the column is then empty.
        """
        changed = set().union(*(decision.changes for decision in self.model.decisions))
        unknown = {name for name in changed if name.startswith("energy_")} - self.burnt.keys()
        names = self.read & (changed - unknown)
        if not names:
            return rows.where(np.empty(0, dtype=int)).only(names)
        for decision in self.model.decisions:
            if decision.owned and decision.owned.column in names and decision.count != ONE:
                rows = _with_none(rows, decision.owned.column, 1 - decision.count.read(rows))
        burnt = {
            name: _change(rows.columns[name], self.burnt[name][rows.household])
            for name in names & self.burnt.keys()
        }
        return rows.only(names).with_columns(burnt).merged(names)


@dataclass(frozen=True)
class InvestmentRun:
    """The decisions of households during one run, under its policies and under today's law.

    ``policies`` are those computed on the table of households, such as a carbon tax. ``changes`` are what the
    others do, those of ``purchase_aid``: for each decision, the new value of some of its costs or barriers,
    in all the years, and what they add to an option. ``reference`` holds the laws that the effects are
    compared with, none when the law has nothing like these policies, or None to compare with their absence.
    """

    decisions: tuple[Decision, ...]
    population: pa.Table
    policies: tuple[PolicyParameters, ...]
    years: range
    law_rate: float = CURRENT_LAW_RATE
    changes: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    reference: tuple[PolicyParameters, ...] | None = None

    def __post_init__(self) -> None:
        check_together(self.decisions, self.changes, [*self.population.column_names, TENTH])
        changed = self._changed(self.decisions)
        check_together(changed, (), [*self.population.column_names, TENTH], by_year=True)
        for decision in self.decisions:
            first, start = decision.first_year or self.years[0], self.years[0]
            if start < first:
                raise refusal(
                    decision.name,
                    Text(
                        f"It is known from {first} on, and the run starts in {start}",
                        f"Elle est connue à partir de {first}, et la simulation commence en {start}",
                    ),
                    Text(
                        f"Start the run in {first} or later", f"Commencez la simulation en {first} ou après"
                    ),
                )
            if "shown" not in decision.written:
                self._check_nobody_has(decision)
        if not set(TENTHS) <= set(self._tenths):
            raise Refusal(
                Text("Households cannot decide", "Les ménages ne peuvent pas décider"),
                Text(
                    "The population has no household in some tenths",
                    "La population n'a aucun ménage dans certains dixièmes",
                ),
                Text("Choose another population", "Choisissez une autre population"),
            )

    def _check_nobody_has(self, decision: Decision) -> None:
        """Refuse to follow those who have what an option gives when some had it before anybody chose."""
        for column, thing in (item for option in decision.options for item in option.sets.items()):
            known = column in self.population.column_names
            if known and thing in self.population[column].unique().to_pylist():
                raise refusal(
                    decision.name,
                    Text(
                        f"An option gives '{thing}' in '{column}', which some households have at first: this "
                        "share would not be that of those who took the option",
                        f"Une option donne « {thing} » dans « {column} », que des ménages ont dès le début : "
                        "cette part ne serait pas celle de ceux qui ont pris l'option",
                    ),
                    Text(
                        "Say in 'shown' which shares of households to follow, or give another name in 'sets' "
                        "to what is new",
                        "Dites dans « shown » quelles parts des ménages suivre, ou donnez dans « sets » un "
                        "autre nom à ce qui est nouveau",
                    ),
                )

    def _changed(self, decisions: Sequence[Decision]) -> list[Decision]:
        """Return the same decisions as the policies make them."""
        return [with_policy(decision, self.changes.get(decision.id, {})) for decision in decisions]

    @cached_property
    def _tenths(self) -> np.ndarray:
        return household_tenths(self.population)

    @cached_property
    def _added_prices(self) -> dict[int, dict[str, np.ndarray]]:
        """What the policies add to the price of one unit of energy, each year, for each household."""
        taxed = [column for column in ENERGY_COLUMN_TO_FACTOR if column in self.population.column_names]
        return {year: {column: self._added_price(year, column) for column in taxed} for year in self.years}

    def _added_price(self, year: int, column: str) -> np.ndarray:
        """Return the change of the carbon tax on one unit of energy, with its VAT, in EUR."""
        taxes = [policy for policy in self.policies if isinstance(policy, CarbonTaxParameters)]
        paid, in_force = (
            rate_paid(self.population, some, year, self._tenths, column)
            for some in (taxes, [current_law([year], self.law_rate)])
        )
        tonnes = KG_CO2_PER_UNIT[ENERGY_COLUMN_TO_FACTOR[column]] / 1000
        return np.asarray((paid - in_force) * tonnes * (1 + VAT["value"] / 100))

    @cached_property
    def _apart(self) -> list[list[Decision]]:
        """Put together the decisions that can change each other: one changes what another reads or changes.

        The groups are followed apart. Together, each kind of household that buys cars would be split by all
        that tells apart those who choose solar panels, then by what each one chose, for the same results.
        """
        groups: list[list[Decision]] = []
        for decision in self.decisions:
            linked = [group for group in groups if any(self._linked(decision, other) for other in group)]
            groups = [group for group in groups if group not in linked]
            groups.append([*(other for group in linked for other in group), decision])
        order = self.decisions.index
        return sorted((sorted(group, key=order) for group in groups), key=lambda group: order(group[0]))

    def _linked(self, *two: Decision) -> bool:
        reads = [
            {column for one in (of, *self._changed([of])) for column in one.columns | one.for_classes}
            for of in two  # a policy can give an aid by another column
        ]
        first, second = (of.changes for of in two)
        return bool(first & (reads[1] | second) or second & reads[0])

    @cached_property
    def _groupings(self) -> dict[str, tuple[list[Any], np.ndarray]]:
        """The names of the groups, and the position of the group of each household, for each way to group."""
        found: dict[str, tuple[list[Any], np.ndarray]] = {DECILE: ([0, *TENTHS], self._tenths)}
        for shown, name in kinds_of_household(self.population).items():
            column = self.population[name]
            labels = values_of_column(column)
            found[shown] = labels, pc.index_in(column, pa.array(labels, column.type)).to_numpy()
        return found

    def _follow(self, group: int, decisions: Sequence[Decision]) -> Outcome:
        """Follow the decisions of a group, and keep of each year what the results need, then no more.

        All that 200,000 households have each year, for each variant, would fill the memory.
        """
        of = self._followed(decisions)
        years = zip(self.years, of.model.follow(self.years, of.changed), strict=True)
        return {(year, group): of.keep(*paths) for year, paths in years}

    @cached_property
    def _central(self) -> Outcome:
        """What the decisions give as they are."""
        groups = [self._follow(i, group) for i, group in enumerate(self._apart)]
        return {when: one for group in groups for when, one in group.items()}

    def _variants(self) -> Iterator[tuple[Variant, Outcome]]:
        """Yield what each documented variant of a decision gives, the others unchanged: one at a time."""
        for decision in self.decisions:
            i, group = next((i, group) for i, group in enumerate(self._apart) if decision in group)
            for entry in decision.variants:
                changed = [with_variant(one, entry) if one is decision else one for one in group]
                variant = Variant(entry["name"], entry["label"], entry["source"])
                yield variant, {**self._central, **self._follow(i, changed)}

    @cached_property
    def _figures(self) -> list[Figures]:
        """The figures of the result, then of each variant. This is the long part of a run."""
        return [
            Figures(
                variant,
                {
                    (year, name): (share, one.law.shares[name])
                    for (year, _), one in outcome.items()
                    for name, share in one.policies.shares.items()
                },
                {
                    (year, *market): one
                    for (year, _), of in outcome.items()
                    for market, one in of.added.items()
                },
                {year: replace(one, variant=variant) for year, (one,) in self._effects(outcome).items()},
                {when: one.chosen for when, one in outcome.items()},
            )
            for variant, outcome in chain([(CENTRAL, self._central)], self._variants())
        ]

    def _followed(self, decisions: Sequence[Decision]) -> Followed:
        """Prepare the households to follow.

        Those that the decisions cannot tell apart are followed as one, with the sum of their weights and
        the mean of their energy: see ``_about``. Two households on each side of a limit on an energy are
        never one. The carbon tax cannot tell them apart either: what it adds to a price depends on the
        tenth only.
        """
        changed = self._changed(decisions)
        columns, after = (households_read(self.population, some) for some in (decisions, changed))
        # Policies can move the limits of a class, or make an aid depend on another column
        made = {name for decision in changed for name in decision.classes}
        classes = after.only({name for name in after.columns if name in made or name not in columns.columns})
        energies = [name for name in self.population.column_names if name.startswith("energy_")]
        about = {name: _about(of) if name in energies else of for name, of in columns.columns.items()}
        asked = [one for decision in (*decisions, *changed) for one in decision.conditions]
        limits = [part for one in asked for part in one.parts if part.columns & {*energies}]
        read = columns.with_columns_of(after)
        met = [
            limit.met(read.with_columns({YEAR: np.full(len(read), float(year))}))
            for limit in limits
            for year in (self.years if YEAR in limit.columns else self.years[:1])
        ]
        first, kind = alike([*(of[name] for of in (about, classes.columns) for name in sorted(of)), *met])
        weight = np.bincount(kind, columns.weight)
        burnt = {}
        for name in (name for name in energies if name in columns.columns):
            one = columns.columns[name][first]  # those that burn the same keep this amount exactly
            gap = np.bincount(kind, columns.weight * (columns.columns[name] - one[kind]))
            burnt[name] = one + gap / np.where(weight > 0, weight, 1)
        of_each_kind = replace(columns.where(first), household=np.arange(len(first)), weight=weight)
        model = Model(decisions, of_each_kind.with_columns(burnt), energies)
        added = {
            year: {column: price[first] for column, price in prices.items()}
            for year, prices in self._added_prices.items()
        }
        policies = Policies(added, changed, classes.where(first))
        return Followed(model, policies, kind, burnt, self._in_groups(kind), self._read)

    def _in_groups(self, kind: np.ndarray) -> np.ndarray:
        """Count the households of each kind (rows) in each group (columns), for every way to group."""
        weights, kinds, parts = household_weights(self.population), kind.max() + 1, []
        for by, (labels, group) in self._groupings.items():
            size = len(labels)
            count = np.bincount(kind * size + group, weights, kinds * size).reshape(kinds, size)
            if by == DECILE:
                count[:, 0] = count.sum(axis=1)
            parts.append(count)
        return np.hstack(parts)

    @cached_property
    def _read(self) -> set[str]:
        """The columns that the policies read, and the laws that they are compared with."""
        given = (*self.policies, *(self.reference or ()))
        return set().union(*(policy.columns for policy in given))

    def _choices(self, outcome: Outcome, path: str, year: int) -> Choices:
        """Return what each household of the population has become in a year."""
        of_year = [(one.kind, getattr(one, path)) for (when, _), one in outcome.items() if when == year]
        energies = {name: of[kind] for kind, one in of_year for name, of in one.energies.items()}
        became = [Became(kind, one.situations) for kind, one in of_year if one.situations.columns]
        fills = {name for one in self.decisions for name in one.changes if not name.startswith("energy_")} - {
            *self.population.column_names
        }
        shown = (item for decision in self.decisions for item in decision.shown.items())
        return Choices(energies, became, fills, {own_columns(name)[0]: one.who for name, one in shown})

    def adapters(self, adapter: ComputationAdapter) -> tuple[InvestmentAdapter, InvestmentAdapter]:
        """Return the adapter that computes the policies, then the one for today's law."""
        after, before = (partial(self._choices, self._central, path) for path in _PATHS)
        return InvestmentAdapter(adapter, after), InvestmentAdapter(adapter, before)

    def _effects(
        self,
        outcome: Outcome,
        variants: Sequence[Variant] = (),
        made_again: Mapping[str, pa.Table] = MappingProxyType({}),
    ) -> dict[int, list[VariantResult]]:
        """Compute the effects of each year of an outcome, then with variants of the data."""
        results = {}
        for year in self.years:
            effects = household_sensitivity(
                self.population,
                self.policies,
                [year],
                variants,
                reference=self.reference or (),
                choices=(self._choices(outcome, "policies", year), self._choices(outcome, "law", year)),
                made_again=made_again,
            )[year]
            aids = [aid for (when, _), one in outcome.items() if when == year for aid in one.added.values()]
            cost, more_tax = (sum(aid.cost.get(payer, 0.0) for aid in aids) for payer in (STATE, BUYERS))
            paid, tax = (sum(aid.paid.get(payer, 0.0) for aid in aids) for payer in (STATE, BUYERS))
            results[year] = [
                replace(
                    effect,
                    collected={**effect.collected, "purchase_aid": tax},
                    budget=effect.budget - cost + more_tax,
                    paid={**effect.paid, "purchase_aid": paid},
                )
                for effect in effects
            ]
        return results

    def sensitivity(
        self, variants: Sequence[Variant], made_again: Mapping[str, pa.Table] = MappingProxyType({})
    ) -> dict[int, list[VariantResult]]:
        """Compute the effects of each year with every variant of the data, then of the decisions.

        Other incomes, in ``made_again``, are those of the same households, in the same order. They change
        what the policies give, not what is chosen.
        """
        results = self._effects(self._central, variants, made_again)
        for year, found in results.items():
            found += [figures.effects[year] for figures in self._figures[1:]]
        return results

    def _every_year(self, path: str, kept: str, of: Any) -> np.ndarray:
        """Give each household what ``OnAPath`` keeps of its kind, one year after the other."""
        found = np.zeros((len(self.years), self.population.num_rows))
        for (year, _), one in self._central.items():
            amounts = getattr(getattr(one, path), kept)
            if of in amounts:
                found[self.years.index(year)] += amounts[of][one.kind]
        return found.ravel()

    def owned(self) -> dict[str, np.ndarray]:
        """Return what each household can expect to own on 1 January of each year: see ``own_columns``."""
        owned: dict[str, np.ndarray] = {}
        for decision in self.decisions:
            for name in decision.shown:
                after, by_law, out_of = own_columns(name)
                owned |= {after: self._every_year("policies", "own", name)}
                owned |= {by_law: self._every_year("law", "own", name)}
                if decision.count != ONE:
                    owned |= {out_of: self._every_year("law", "out_of", name)}
        return owned

    def aid_received(self) -> dict[str, np.ndarray]:
        """Return what each household receives each year, one year after the other: see ``AID_RECEIVED``.

        Only for those who pay something. It is what a household can expect: a chance of 1 % to receive
        3,000 EUR is 30 EUR and 0.01 aid. One that chooses twice in a year can receive two.
        """

        received: dict[str, np.ndarray] = {}
        for payer, names in AID_RECEIVED.items():
            columns = [
                self._every_year(path, "given", (what, payer)) for what in ("aid", "aided") for path in _PATHS
            ]
            if any(column.any() for column in columns):
                if payer == BUYERS:  # what the law gives is below 0 for a tax
                    columns[1] = 0.0 - columns[1]
                received |= dict(zip(names, columns, strict=True))
        return received

    def offers(self) -> list[Offer]:
        """Say what each option costs those who choose in the first year, today and with the policies."""
        offers: list[Offer] = []
        for of in map(self._followed, self._apart):
            offers += of.model.offers(*next(of.model.follow(self.years, of.changed)))
        return offers

    def choices_by_group(self) -> dict[str, pa.Table]:
        """Return ``choices`` with every kind of group: tenths, then the columns that can make groups."""
        return {by: self.choices(by) for by in self._groupings}

    def choices(self, by: str = DECILE) -> pa.Table:
        """Return how likely each option is in each group of households, before the policies and after.

        One row for each year, decision, way, option and group. ``weight`` is how many choose in the year.
        ``before`` and ``after`` are about the same households, those who have to choose under the law, and
        ``effect`` is the difference. ``more`` is how many more take the option in the year: it also counts
        those who have to choose, or have not, because of the policies of the years and the decisions before.
        ``_lowest`` and ``_highest`` are the range, with every documented variant of the decisions, and
        ``_lowest_with`` and ``_highest_with`` the variant that gives this end. Among the tenths, group 0
        stands for all households.

        Raises:
            GroupingRefused: If the column ``by`` does not make groups.
        """
        if by not in self._groupings:
            check_group_by(self.population, [by])
        labels, asked = self._groupings[by][0], [*self._groupings].index(by)
        sizes = [len(names) for names, _ in self._groupings.values()]
        columns = slice(sum(sizes[:asked]), sum(sizes[: asked + 1]))
        variants = [figures.variant.name for figures in self._figures]
        rows = []
        for year, i in sorted(self._central):
            for of_an_option in zip(*(one.chosen[year, i] for one in self._figures), strict=True):
                about = of_an_option[0][0]
                counts = np.stack([found[:, columns] for _, found in of_an_option])
                deciders, before, after, more = counts.transpose(1, 0, 2)
                with np.errstate(invalid="ignore"):  # with a variant, nobody may have to choose in a group
                    before, after = before / deciders, after / deciders
                effects = after - before
                for i in np.flatnonzero(deciders[0]):
                    rows.append(
                        {
                            "year": year,
                            **about,
                            "group": labels[i],
                            "before": before[0, i],
                            "after": after[0, i],
                            "effect": effects[0, i],
                            "effect_lowest": np.nanmin(effects[:, i]),
                            "effect_highest": np.nanmax(effects[:, i]),
                            "more": more[0, i],
                            "more_lowest": more[:, i].min(),
                            "more_highest": more[:, i].max(),
                            "more_lowest_with": variants[more[:, i].argmin()],
                            "more_highest_with": variants[more[:, i].argmax()],
                            "weight": deciders[0, i],
                        }
                    )
        return pa.Table.from_pylist(rows)

    def _by_tenth(self, path: OnAPath, name: str, kind: np.ndarray) -> list[float]:
        weights, both = household_weights(self.population), (path.own[name], path.out_of[name])
        own, out_of = (np.bincount(self._tenths, weights * of[kind], 11)[1:] for of in both)
        return [float(share) for share in own / out_of]

    def equipment(self) -> dict[str, Any]:
        """Return the share of households that own each thing followed: each year, in all and by tenth.

        ``lowest`` and ``highest`` are about the share with the policies. ``effect``, ``effect_lowest``
        and ``effect_highest`` are about its difference with the share under the law: a documented value
        that moves both shares alike does not make the effect uncertain.
        """
        equipment: dict[str, Any] = {str(year): {} for year in self.years}
        for (year, _), one in ((when, self._central[when]) for when in sorted(self._central)):
            for name in one.law.own:
                shares = [figures.shares[year, name] for figures in self._figures]
                effects = [after - before for after, before in shares]
                equipment[str(year)][name] = {
                    "policies": shares[0][0],
                    "current_law": shares[0][1],
                    "lowest": min(after for after, _ in shares),
                    "highest": max(after for after, _ in shares),
                    "effect": effects[0],
                    "effect_lowest": min(effects),
                    "effect_highest": max(effects),
                    "policies_by_tenth": self._by_tenth(one.policies, name, one.kind),
                    "current_law_by_tenth": self._by_tenth(one.law, name, one.kind),
                }
        return equipment

    @cached_property
    def entry(self) -> AssumptionEntry:
        """Return the manifest entry: the decisions with every value used, and what households then own."""
        return {
            "key": INVESTMENT_DECISIONS,
            "value": {
                "order": [in_both(decision.name) for decision in self.decisions],
                "decisions": [dict(decision.written) for decision in self.decisions],
                "changes": {name: dict(values) for name, values in self.changes.items()},
                "vat": VAT,
                "current_law_rate": self.law_rate,
                "current_law_source": CURRENT_LAW_SOURCE,
                "equipment": self.equipment(),
                "aid": aid_by_year([figures.added for figures in self._figures], self.decisions, self.years),
            },
            "source": Text(
                f"The files in {DECISIONS_FOLDER}/ of the population, then the decisions given with the run; "
                "each value has its own source",
                f"Les fichiers de {DECISIONS_FOLDER}/ de la population, puis les décisions données avec la "
                "simulation ; chaque valeur a sa propre source",
            ),
            "is_default": False,
        }


def _change(burnt: np.ndarray, before: np.ndarray) -> np.ndarray:
    """Return how many times more a household burns than before, or what it burns if it burnt none."""
    return np.asarray(np.divide(burnt, before, out=burnt.astype(float), where=before != 0))


def _with_none(rows: Situations, column: str, share: np.ndarray) -> Situations:
    """Split off the ``share`` of each row that owns nothing of a kind: its column is then empty."""
    rows, share = rows.with_words([(column, "")]), np.maximum(share, 0)
    nothing = np.full(len(rows), rows.position(column, ""))
    return joined([rows.with_chance(1 - share), rows.with_columns({column: nothing}).with_chance(share)])


def _about(burnt: np.ndarray) -> np.ndarray:
    """Round amounts to two digits: those of households followed as one are within 10 % of each other.

    In a table of 200,000 households, each one burns its own amount. Followed one by one, they take ten times
    the memory. The results are the same when no choice reads this energy, as for cars. When one counts a
    bill, as for heating, they are close: a total moves by less than 0.01 %, a tenth by 0.2 %, and the chance
    of one household by up to 2 points (``tests/investment/test_heating.py``).
    """
    unit = 10.0 ** (np.floor(np.log10(np.where(burnt > 0, burnt, 1))) - 1)
    return np.asarray(np.round(burnt / unit) * unit)


def households_read(population: pa.Table, decisions: Sequence[Decision]) -> Situations:
    """Return what the choices read of each household: columns of the population, then those that they add.

    It also knows the words that options write. A column where one does holds words, even if all are numbers.
    """
    written = {column for decision in decisions for option in decision.options for column in option.sets}
    read: set[str] = set().union(*(decision.columns | decision.for_classes for decision in decisions))
    columns = {
        name: _as_read(population.column(name).to_numpy(), name in written)
        for name in population.column_names
        if name in read
    }
    columns[TENTH] = household_tenths(population)
    households = Situations.of(columns, household_weights(population))
    for decision in decisions:
        absent = {name: value for name, value in decision.start.items() if name not in households.columns}
        of_all = {name: np.full(len(households), value) for name, value in absent.items()}
        households = households.with_read({name: _as_read(of_all[name], name in written) for name in of_all})
        for name, rules in decision.classes.items():
            with named(decision):
                households = households.with_read({name: class_of(rules, households)})
    given = [item for decision in decisions for option in decision.options for item in option.sets.items()]
    owned = [decision.owned for decision in decisions if decision.owned]
    given += [(one.column, thing) for one in owned for thing in one.states]
    return households.only({TENTH}.union(*(decision.columns for decision in decisions))).with_words(given)


def names_of_things(decisions: Sequence[Decision]) -> dict[str, Written]:
    """Return the name of each thing that the decisions follow, such as electric cars."""
    return {thing: shown.name for decision in decisions for thing, shown in decision.shown.items()}


def assumptions_of(
    decisions: Sequence[Decision], changes: Mapping[str, Mapping[str, Any]] = MappingProxyType({})
) -> list[Text]:
    """Return what the decisions leave out, with these ``changes`` of policies, then what the model does."""
    said = [text for decision in decisions for text in decision.assumptions]
    for name in (in_both(d.name) for d in decisions if not d.energies & ENERGY_COLUMN_TO_FACTOR.keys()):
        said.append(
            Text(
                f"No carbon tax changes '{name.en}': its options change no fuel that is taxed.",
                f"Aucune taxe carbone ne change « {name.fr} » : aucune option ne change un carburant taxé.",
            )
        )
    changed = [with_policy(decision, changes.get(decision.id, {})) for decision in decisions]
    options = [option for decision in (*decisions, *changed) for option in decision.options]
    bought = {column for option in options for column in option.sets}
    if any(aid.columns & bought for option in options for aid in option.aid.values()):
        said.append(ANOTHER_AID_OPENED)
    return [*dict.fromkeys(said), *LEFT_OUT]


def values_of(decisions: Sequence[Decision]) -> list[tuple[Mapping[str, Any], tuple[float, float] | None]]:
    """Return every documented value behind the decisions, with the range tested if there is one."""
    values = [
        (entry, decision.tested_range(entry["name"])) for decision in decisions for entry in decision.values
    ]
    return [*values, (VAT, None)]


def _as_read(column: np.ndarray, words: bool) -> np.ndarray:
    if column.dtype.kind in "OU":
        return column.astype(str)
    return np.array(names_of(column.tolist())) if words else column.astype(float)


def recorded_run(
    recorded: Mapping[str, Any],
    population: pa.Table,
    policies: Sequence[PolicyParameters],
    years: range,
    reference: tuple[PolicyParameters, ...] | None,
) -> InvestmentRun:
    """Rebuild the decisions of a run from its manifest: a run keeps the values it was made with."""
    decisions = tuple(read_decision(written) for written in recorded["decisions"])
    rate = float(recorded["current_law_rate"])
    changes = recorded.get("changes", {})
    return InvestmentRun(decisions, population, tuple(policies), years, rate, changes, reference)
