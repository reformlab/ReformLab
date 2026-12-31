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
from reformlab.investment.decision import Condition, Decision, named, refusal
from reformlab.investment.model import Model, Offer, Policies, Year
from reformlab.investment.reader import (
    DECISIONS_FOLDER,
    check_together,
    read_decision,
    with_policy,
    with_variant,
)
from reformlab.investment.situations import TENTH, Situations, alike
from reformlab.orchestrator.panel import kinds_of_household
from reformlab.orchestrator.panel import values_of as values_of_column
from reformlab.templates.carbon_tax.compute import ENERGY_COLUMN_TO_FACTOR
from reformlab.templates.current_law import CURRENT_LAW_RATE, CURRENT_LAW_SOURCE, current_law
from reformlab.templates.household_policies import POLICIES
from reformlab.templates.purchase_aid import AID_RECEIVED, STATE
from reformlab.templates.schema import CarbonTaxParameters, PolicyParameters
from reformlab.templates.sensitivity import (
    Variant,
    VariantResult,
    household_sensitivity,
    rate_paid,
    scale_energy,
)
from reformlab.text import Refusal, Text, in_both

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
        "The effect on incomes counts the carbon tax only: neither the price of what is chosen, nor the aid "
        "received, nor the energy that is not taxed.",
        "L'effet sur les revenus ne compte que la taxe carbone : ni le prix de ce qui est choisi, ni l'aide "
        "reçue, ni l'énergie non taxée.",
    ),
    Text(
        "The public budget counts the tax and the aid that the State pays. Everyone who takes an option "
        "receives its aid, unless the decision gives the share of those who do.",
        "Le budget public compte la taxe et les aides que verse l'État. Tous ceux qui prennent une option "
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

# What the energy of each household is multiplied by, for each energy column
Scale = Mapping[str, np.ndarray]


_PATHS = ("policies", "law")


class InvestmentAdapter:
    """Run an adapter on the energy that households still burn each year."""

    def __init__(self, adapter: ComputationAdapter, scales: Callable[[int], Scale]) -> None:
        self._adapter = adapter
        self._scales = scales

    def version(self) -> str:
        """Return the version of the adapter that computes the taxes."""
        return self._adapter.version()

    def compute(self, population: PopulationData, policy: PolicyConfig, period: int) -> ComputationResult:
        """Compute one year of a policy."""
        table = scale_energy(population.tables["default"], self._scales(period))
        tables = {**population.tables, "default": table}
        return self._adapter.compute(replace(population, tables=tables), policy, period)


@dataclass(frozen=True)
class OnAPath:
    """What is kept of a year on one path, for each kind of household.

    Attributes:
        scales: What its energy is multiplied by.
        things: For each share to follow, how many of these things it has, then out of how many: its electric
            cars and its cars. ``shares``: this share among all households.
        given: What each payer gives it (``aid``), and for how many of the options taken (``aided``).
    """

    scales: Scale
    things: Mapping[str, tuple[np.ndarray, np.ndarray]]
    shares: Mapping[str, float]
    given: Mapping[tuple[str, str], np.ndarray]


@dataclass(frozen=True)
class OfAYear:
    """What is kept of a year, for one group of decisions.

    ``kind`` is the one of each household of the population, and ``added`` what the policies change in each
    market, by decision and way.
    """

    kind: np.ndarray
    law: OnAPath
    policies: OnAPath
    added: Mapping[tuple[str, str], Added]


# By year, and by group of decisions: see ``InvestmentRun._apart``
Outcome = Mapping[tuple[int, int], OfAYear]


@dataclass(frozen=True)
class Followed:
    """The households that some decisions follow, one of each kind: see ``InvestmentRun._followed``.

    ``kind`` is the one of each household of the population, and ``burnt`` the energy of each kind before any
    choice. ``changed`` is what the policies change.
    """

    model: Model
    changed: Policies
    kind: np.ndarray
    burnt: Mapping[str, np.ndarray]

    def years(self, years: range) -> Iterator[tuple[Year, Year]]:
        """Follow them year by year: under the law, and with the policies."""
        return self.model.follow(years, self.changed)

    def keep(self, law: Year, policies: Year) -> OfAYear:
        """Take from a year all that the results need."""
        markets = zip(law.taken, policies.taken, strict=True)
        changes = {(a.decision.id, a.way.id): added(self.model.weight, a, b) for a, b in markets}
        return OfAYear(self.kind, self._on_a_path(law), self._on_a_path(policies), changes)

    def _on_a_path(self, now: Year) -> OnAPath:
        burnt, rows, weight = self.model.energy(now.january), now.january, self.model.weight
        things = {}
        for decision in self.model.decisions:
            count = decision.count.read(rows)
            for name, shown in decision.shown.items():
                has = rows.by_household(count * shown.who.met(rows))
                things[name] = has, rows.by_household(count)
        given: dict[tuple[str, str], np.ndarray] = {}
        for one in now.taken:
            for what, by_payer in (("aid", one.aid), ("aided", one.aided)):
                for payer, amounts in by_payer.items():
                    given[what, payer] = given.get((what, payer), 0) + amounts
        return OnAPath(
            {
                name: np.divide(burnt[name], before, out=np.ones(len(before)), where=before != 0)
                for name, before in self.burnt.items()
                if name in burnt
            },
            things,
            {name: float(weight @ has / (weight @ out_of)) for name, (has, out_of) in things.items()},
            given,
        )


@dataclass(frozen=True)
class InvestmentRun:
    """The decisions of households during one run, under its policies and under today's law.

    ``policies`` are those computed on the table of households, such as a carbon tax. ``changes`` are what the
    others do, those of ``purchase_aid``: for each decision, the new value of some of its costs or barriers,
    in all the years.
    """

    decisions: tuple[Decision, ...]
    population: pa.Table
    policies: tuple[PolicyParameters, ...]
    years: range
    law_rate: float = CURRENT_LAW_RATE
    changes: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        check_together(self.decisions, self.changes, [*self.population.column_names, TENTH])
        check_together(self._changed(self.decisions), (), [*self.population.column_names, TENTH])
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

    def _follow[T](
        self, group: int, decisions: Sequence[Decision], read: Callable[[Followed, Year, Year], T]
    ) -> dict[tuple[int, int], T]:
        """Follow the decisions of a group, and keep of each year what ``read`` takes: law, then policies.

        Nothing else stays: what 200,000 households have each year, for each variant, fills the memory.
        """
        of = self._followed(decisions)
        years = zip(self.years, of.years(self.years), strict=True)
        return {(year, group): read(of, *paths) for year, paths in years}

    def _result[T](self, read: Callable[[Followed, Year, Year], T]) -> dict[tuple[int, int], T]:
        """Follow all the decisions as they are given."""
        groups = [self._follow(i, group, read) for i, group in enumerate(self._apart)]
        return {when: one for group in groups for when, one in group.items()}

    def _variants[T](
        self, read: Callable[[Followed, Year, Year], T], result: Mapping[tuple[int, int], T]
    ) -> Iterator[tuple[Mapping[str, Any], Mapping[tuple[int, int], T]]]:
        """Yield what each documented variant of a decision gives, the others unchanged.

        With ``result``, they make the range. Take what you need from one before the next.
        """
        for decision in self.decisions:
            i, group = next((i, group) for i, group in enumerate(self._apart) if decision in group)
            for variant in decision.variants:
                changed = [with_variant(one, variant) if one is decision else one for one in group]
                yield variant, {**result, **self._follow(i, changed, read)}

    @cached_property
    def _central(self) -> Outcome:
        return self._result(Followed.keep)

    def _followed(self, decisions: Sequence[Decision]) -> Followed:
        """Prepare the households to follow.

        Those that the decisions cannot tell apart are followed as one, with the sum of their weights and
        the mean of their energy: see ``_about``. Two households on each side of a limit on an energy are
        never one. The carbon tax cannot tell them apart either: what it adds to a price depends on the
        tenth only.
        """
        changed = self._changed(decisions)
        columns, after = (columns_read(self.population, some) for some in (decisions, changed))
        # Policies can move the limits of a class, or make an aid depend on another column
        made = {name for decision in changed for name in decision.classes}
        classes = {name: of for name, of in after.items() if name in made or name not in columns}
        energies = [name for name in self.population.column_names if name.startswith("energy_")]
        households = household_weights(self.population)
        about = {name: _about(of) if name in energies else of for name, of in columns.items()}
        everyone = Situations.of({**columns, **after}, households)
        asked = [one.accepted for decision in (*decisions, *changed) for one in decision.conditions]
        limits = [Condition({name: of}) for one in asked for name, of in one.items() if name in energies]
        told_apart = [of[name] for of in (about, classes) for name in sorted(of)]
        first, kind = alike([*told_apart, *(limit.met(everyone) for limit in limits)])
        weight = np.bincount(kind, households)
        burnt = {}
        for name in (name for name in energies if name in columns):
            one = columns[name][first]  # those that burn the same keep this amount exactly
            gap = np.bincount(kind, households * (columns[name] - one[kind]))
            burnt[name] = one + gap / np.where(weight > 0, weight, 1)
        of_each_kind = {name: burnt.get(name, column[first]) for name, column in columns.items()}
        model = Model(decisions, of_each_kind, weight, energies)
        added = {
            year: {column: price[first] for column, price in prices.items()}
            for year, prices in self._added_prices.items()
        }
        policies = Policies(added, changed, {name: of[first] for name, of in classes.items()})
        return Followed(model, policies, kind, burnt)

    def _scale(self, outcome: Outcome, path: str, year: int) -> Scale:
        """Return what the energy of each household of the population is multiplied by in a year."""
        of_year = [one for (when, _), one in outcome.items() if when == year]
        return {name: of[one.kind] for one in of_year for name, of in getattr(one, path).scales.items()}

    def adapters(self, adapter: ComputationAdapter) -> tuple[InvestmentAdapter, InvestmentAdapter]:
        """Return the adapter that computes the policies, then the one for today's law."""
        after, before = (partial(self._scale, self._central, path) for path in _PATHS)
        return InvestmentAdapter(adapter, after), InvestmentAdapter(adapter, before)

    def sensitivity(
        self,
        variants: Sequence[Variant],
        reference: Sequence[PolicyParameters],
        made_again: Mapping[str, pa.Table] = MappingProxyType({}),
    ) -> dict[int, list[VariantResult]]:
        """Compute the effects of each year with every variant of the data, then of the decisions.

        Another file of incomes, in ``made_again``, has other households. It only changes the vouchers,
        which change no choice: they are computed apart.
        """
        incomes = [variant for variant in variants if variant.data]
        variants = [variant for variant in variants if not variant.data]
        results: dict[int, list[VariantResult]] = {year: [] for year in self.years}
        for entry, outcome in chain([(None, self._central)], self._variants(Followed.keep, self._central)):
            for year in self.years:
                effects = household_sensitivity(
                    self.population,
                    self.policies,
                    [year],
                    variants if entry is None else (),
                    reference=reference,
                    equipment=(
                        self._scale(outcome, "policies", year),
                        self._scale(outcome, "law", year),
                    ),
                )[year]
                if entry is not None:
                    named = Variant(entry["name"], entry["label"], entry["source"])
                    effects = [replace(effect, variant=named) for effect in effects]
                markets = [market for (when, *_), market in _added(outcome).items() if when == year]
                cost = sum(market.cost.get(STATE, 0.0) for market in markets)
                paid = sum(market.paid.get(STATE, 0.0) for market in markets)
                results[year] += [
                    replace(effect, budget=effect.budget - cost, paid={**effect.paid, "purchase_aid": paid})
                    for effect in effects
                ]

        vouchers, in_force = (
            [one for one in given if "incomes" in POLICIES[one.policy_type].depends_on]
            for given in (self.policies, reference)
        )
        apart = household_sensitivity(
            self.population, vouchers, self.years, incomes, reference=in_force, made_again=made_again
        )
        for year, (before, *others) in apart.items():
            results[year] += [results[year][0].with_change(before, after) for after in others]
        return results

    def aid_received(self) -> dict[str, np.ndarray]:
        """Return what each household receives each year, one year after the other: see ``AID_RECEIVED``.

        Only for those who pay something. It is what a household can expect: a chance of 1 % to receive
        3,000 EUR is 30 EUR and 0.01 aid. One that chooses twice in a year can receive two.
        """

        def every_year(path: str, given: tuple[str, str]) -> np.ndarray:
            found = np.zeros((len(self.years), self.population.num_rows))
            for (year, _), one in self._central.items():
                amounts = getattr(one, path).given.get(given)
                found[self.years.index(year)] += 0 if amounts is None else amounts[one.kind]
            return found.ravel()

        received: dict[str, np.ndarray] = {}
        for payer, names in AID_RECEIVED.items():
            columns = [every_year(path, (what, payer)) for what in ("aid", "aided") for path in _PATHS]
            if any(column.any() for column in columns):
                received |= dict(zip(names, columns, strict=True))
        return received

    def offers(self) -> list[Offer]:
        """Say what each option costs those who choose in the first year, today and with the policies."""
        groups = [self._followed(group) for group in self._apart]
        return [offer for of in groups for offer in of.model.offers(*next(of.years(self.years)))]

    def choices(self, by: str = DECILE) -> pa.Table:
        """Return how likely each option is in each group of households, before the policies and after.

        One row for each year, decision, way, option and group. ``weight`` is how many choose in the year.
        ``before`` and ``after`` are about the same households, those who have to choose under the law, and
        ``effect`` is the difference. ``more`` is how many more take the option in the year: it also counts
        those who have to choose, or have not, because of the policies of the years and the decisions before.
        ``_lowest`` and ``_highest`` are the range, with every documented variant of the decisions. Among the
        tenths, group 0 stands for all households.

        Raises:
            GroupingRefused: If the column ``by`` does not make groups.
        """
        labels, group = self._grouped(by)
        weights = household_weights(self.population)

        def in_groups(amounts: np.ndarray) -> np.ndarray:
            total = np.bincount(group, weights * amounts, minlength=len(labels))
            return np.append(total.sum(), total[1:]) if by == DECILE else total

        def chosen(of: Followed, law: Year, policies: Year) -> list[tuple[dict[str, str], list[np.ndarray]]]:
            """Return how many choose, take each option without the policies, with them, and how many more."""
            found = []
            markets = zip(of.model.choices(law, policies), law.taken, policies.taken, strict=True)
            for choice, before, after in markets:
                taken = (choice.before, choice.after, after.number - before.number)
                for option, *counts in zip(choice.way.options, *taken, strict=True):
                    about = {"decision": choice.decision.id, "way": choice.way.id, "option": option.id}
                    found.append((about, [in_groups(one[of.kind]) for one in (choice.deciders, *counts)]))
            return found

        result = self._result(chosen)
        outcomes = [result, *(outcome for _, outcome in self._variants(chosen, result))]
        rows = []
        for year, i in sorted(result):
            for of_an_option in zip(*(outcome[year, i] for outcome in outcomes), strict=True):
                about, (deciders, before, after, _) = of_an_option[0]
                with np.errstate(invalid="ignore"):  # with a variant, nobody may have to choose in a group
                    effects = np.array([(then - now) / count for _, (count, now, then, _) in of_an_option])
                more = np.array([counts[-1] for _, counts in of_an_option])
                for i in np.flatnonzero(deciders):
                    rows.append(
                        {
                            "year": year,
                            **about,
                            "group": labels[i],
                            "before": before[i] / deciders[i],
                            "after": after[i] / deciders[i],
                            "effect": effects[0, i],
                            "effect_lowest": np.nanmin(effects[:, i]),
                            "effect_highest": np.nanmax(effects[:, i]),
                            "more": more[0, i],
                            "more_lowest": more[:, i].min(),
                            "more_highest": more[:, i].max(),
                            "weight": deciders[i],
                        }
                    )
        return pa.Table.from_pylist(rows)

    def _grouped(self, by: str) -> tuple[list[Any], np.ndarray]:
        """Return the name of each group, and the position of the group of each household."""
        if by == DECILE:
            return [0, *TENTHS], self._tenths
        check_group_by(self.population, [by])
        column = self.population[kinds_of_household(self.population)[by]]
        labels = values_of_column(column)
        return labels, pc.index_in(column, pa.array(labels, column.type)).to_numpy()

    def _by_tenth(self, things: tuple[np.ndarray, np.ndarray], kind: np.ndarray) -> list[float]:
        weights = household_weights(self.population)
        has, out_of = (np.bincount(self._tenths, weights * of[kind], 11)[1:] for of in things)
        return [float(share) for share in has / out_of]

    @cached_property
    def _figures(self) -> list[tuple[dict[tuple[int, str], tuple[float, float]], AddedByYear]]:
        """The figures of the result, then of each variant: each share, on the two paths, and the aid."""
        variants = (outcome for _, outcome in self._variants(Followed.keep, self._central))
        return [
            (
                {
                    (year, name): (share, one.law.shares[name])
                    for (year, _), one in outcome.items()
                    for name, share in one.policies.shares.items()
                },
                _added(outcome),
            )
            for outcome in chain([self._central], variants)
        ]

    def equipment(self) -> dict[str, Any]:
        """Return the share of households that own each thing followed: each year, in all and by tenth.

        ``lowest`` and ``highest`` are about the share with the policies. ``effect``, ``effect_lowest``
        and ``effect_highest`` are about its difference with the share under the law: a documented value
        that moves both shares alike does not make the effect uncertain.
        """
        equipment: dict[str, Any] = {str(year): {} for year in self.years}
        for (year, _), one in ((when, self._central[when]) for when in sorted(self._central)):
            for name in one.law.things:
                shares = [shares[year, name] for shares, _ in self._figures]
                effects = [after - before for after, before in shares]
                equipment[str(year)][name] = {
                    "policies": shares[0][0],
                    "current_law": shares[0][1],
                    "lowest": min(after for after, _ in shares),
                    "highest": max(after for after, _ in shares),
                    "effect": effects[0],
                    "effect_lowest": min(effects),
                    "effect_highest": max(effects),
                    "policies_by_tenth": self._by_tenth(one.policies.things[name], one.kind),
                    "current_law_by_tenth": self._by_tenth(one.law.things[name], one.kind),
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
                "aid": aid_by_year([aid for _, aid in self._figures], self.decisions, self.years),
            },
            "source": Text(
                f"The files in {DECISIONS_FOLDER}/ of the population, then the decisions given with the run; "
                "each value has its own source",
                f"Les fichiers de {DECISIONS_FOLDER}/ de la population, puis les décisions données avec la "
                "simulation ; chaque valeur a sa propre source",
            ),
            "is_default": False,
        }


def _about(burnt: np.ndarray) -> np.ndarray:
    """Round amounts to two digits: those of households followed as one are within 10 % of each other.

    In a table of 200,000 households, each one burns its own amount. Followed one by one, they take ten times
    the memory for the same results.
    """
    unit = 10.0 ** (np.floor(np.log10(np.where(burnt > 0, burnt, 1))) - 1)
    return np.asarray(np.round(burnt / unit) * unit)


def columns_read(population: pa.Table, decisions: Sequence[Decision]) -> dict[str, np.ndarray]:
    """Return what the choices read of each household: columns of the population, then those that they add."""
    read: set[str] = set().union(*(decision.columns | decision.for_classes for decision in decisions))
    columns = {
        name: _as_numbers_or_words(population.column(name).to_numpy())
        for name in population.column_names
        if name in read
    }
    households = Situations.of(
        {**columns, TENTH: household_tenths(population)}, household_weights(population)
    )
    for decision in decisions:
        absent = {name: value for name, value in decision.start.items() if name not in households.columns}
        households = households.with_columns({k: np.full(len(households), v) for k, v in absent.items()})
        for name, rules in decision.classes.items():
            with named(decision):
                met = np.stack([who.met(households) for _, who in rules])
            classes = np.array([label for label, _ in rules])
            households = households.with_columns({name: classes[met.argmax(axis=0)]})  # the first one met
    chosen_on = {TENTH}.union(*(decision.columns for decision in decisions))
    return {name: column for name, column in households.columns.items() if name in chosen_on}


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


def _as_numbers_or_words(column: np.ndarray) -> np.ndarray:
    return column.astype(str if column.dtype == object else float)


def _added(outcome: Outcome) -> AddedByYear:
    return {(year, *market): one for (year, _), of in outcome.items() for market, one in of.added.items()}


def recorded_run(
    recorded: Mapping[str, Any],
    population: pa.Table,
    policies: Sequence[PolicyParameters],
    years: range,
) -> InvestmentRun:
    """Rebuild the decisions of a run from its manifest: a run keeps the values it was made with."""
    decisions = tuple(read_decision(written) for written in recorded["decisions"])
    rate = float(recorded["current_law_rate"])
    return InvestmentRun(decisions, population, tuple(policies), years, rate, recorded.get("changes", {}))
