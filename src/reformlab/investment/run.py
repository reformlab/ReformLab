# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The decisions of households during one run, under its policies and under today's law."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property
from itertools import product
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.emission_factors import KG_CO2_PER_UNIT
from reformlab.data.weights import household_tenths, household_weights
from reformlab.indicators.groups import DECILE, check_group_by
from reformlab.investment.aid import INVESTMENT_DECISIONS, AidTotals, TwoPaths, aid_by_year, aid_totals
from reformlab.investment.decision import Condition, Decision, named, refusal
from reformlab.investment.model import Model, Offer, Path, Policies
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
from reformlab.templates.purchase_aid import AID_RECEIVED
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


class InvestmentAdapter:
    """Run an adapter on the energy that households still burn each year."""

    def __init__(self, adapter: ComputationAdapter, scales: Mapping[int, Scale]) -> None:
        self._adapter = adapter
        self._scales = scales

    def version(self) -> str:
        """Return the version of the adapter that computes the taxes."""
        return self._adapter.version()

    def compute(self, population: PopulationData, policy: PolicyConfig, period: int) -> ComputationResult:
        """Compute one year of a policy."""
        table = scale_energy(population.tables["default"], self._scales[period])
        tables = {**population.tables, "default": table}
        return self._adapter.compute(replace(population, tables=tables), policy, period)


@dataclass(frozen=True)
class Outcome(TwoPaths):
    """What some decisions give over the years: the two paths, the model that gives them, and ``kind``.

    ``changed`` is what the policies change. The model follows one household of each kind: ``kind`` is the one
    of each household of the population, and ``burnt`` the energy of each kind before any choice, see
    ``InvestmentRun._outcome``.
    """

    model: Model
    changed: Policies
    kind: np.ndarray
    burnt: Mapping[str, np.ndarray]

    def scales(self, path: Path, year: int) -> Scale:
        """Return what the energy of each household of the population is multiplied by in a year."""
        now = self.model.energy(path.situations[year])
        return {
            name: np.divide(now[name], before, out=np.ones(len(before)), where=before != 0)[self.kind]
            for name, before in self.burnt.items()
            if name in now
        }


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

    @cached_property
    def _central(self) -> tuple[Outcome, ...]:
        """What each group of decisions gives: see ``_apart``."""
        return tuple(self._outcome(group) for group in self._apart)

    def _outcome(self, decisions: Sequence[Decision]) -> Outcome:
        """Follow the households under the law, then under the policies.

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
        first, kind = alike(
            [of[name] for of in (about, classes) for name in sorted(of)]
            + [limit.met(everyone) for limit in limits]
        )
        weight = np.bincount(kind, households)
        burnt = {}
        for name in (name for name in energies if name in columns):
            one = columns[name][first]  # the gap to one of them: those that burn the same keep it exactly
            gap = np.bincount(kind, households * (columns[name] - one[kind]))
            burnt[name] = one + gap / np.where(weight > 0, weight, 1)
        of_each_kind = {name: burnt.get(name, column[first]) for name, column in columns.items()}
        model = Model(decisions, of_each_kind, weight, energies)
        added = {
            year: {column: price[first] for column, price in prices.items()}
            for year, prices in self._added_prices.items()
        }
        policies = Policies(added, changed, {name: of[first] for name, of in classes.items()})
        law = model.follow(self.years, policies)
        return Outcome(law, model.follow(self.years, policies, law), weight, model, policies, kind, burnt)

    def _outcomes(self) -> Iterator[tuple[Mapping[str, Any] | None, tuple[Outcome, ...]]]:
        """Yield the result, then what each documented variant of a decision gives, the others unchanged.

        Together, they make the range. Take what you need from one before the next, and keep none: what
        200,000 households have over the years, fifteen times, fills the memory.
        """
        yield None, self._central
        for decision in self.decisions:
            i, group = next((i, group) for i, group in enumerate(self._apart) if decision in group)
            for variant in decision.variants:
                changed = [with_variant(one, variant) if one is decision else one for one in group]
                yield variant, (*self._central[:i], self._outcome(changed), *self._central[i + 1 :])

    def _scales(self, outcomes: Sequence[Outcome], path: str) -> dict[int, Scale]:
        """Return what the energy of each household is multiplied by, each year, on one of the two paths."""
        return {
            year: {name: of for one in outcomes for name, of in one.scales(getattr(one, path), year).items()}
            for year in self.years
        }

    def adapters(self, adapter: ComputationAdapter) -> tuple[InvestmentAdapter, InvestmentAdapter]:
        """Return the adapter that computes the policies, then the one for today's law."""
        after, before = (self._scales(self._central, path) for path in ("policies", "law"))
        return InvestmentAdapter(adapter, after), InvestmentAdapter(adapter, before)

    def sensitivity(
        self, variants: Sequence[Variant], reference: Sequence[PolicyParameters]
    ) -> dict[int, list[VariantResult]]:
        """Compute the effects of each year with every variant of the data, then of the decisions."""
        results: dict[int, list[VariantResult]] = {year: [] for year in self.years}
        for entry, outcomes in self._outcomes():
            policies, law = (self._scales(outcomes, path) for path in ("policies", "law"))
            for year in self.years:
                effects = household_sensitivity(
                    self.population,
                    self.policies,
                    [year],
                    variants if entry is None else (),
                    reference=reference,
                    equipment=(policies[year], law[year]),
                )[year]
                if entry is not None:
                    named = Variant(entry["name"], entry["label"], entry["source"])
                    effects = [replace(effect, variant=named) for effect in effects]
                paid = {"purchase_aid": sum(one.paid_with_policies(year) for one in outcomes)}
                cost = sum(one.cost(year) for one in outcomes)
                results[year] += [
                    replace(effect, budget=effect.budget - cost, paid={**effect.paid, **paid})
                    for effect in effects
                ]
        return results

    def aid_received(self) -> dict[str, np.ndarray]:
        """Return what each household receives each year, one year after the other: see ``AID_RECEIVED``.

        Only for those who pay something. It is what a household can expect: a chance of 1 % to receive
        3,000 EUR is 30 EUR and 0.01 aid. One that chooses twice in a year can receive two.
        """

        def every_year(path: str, what: str, payer: str) -> np.ndarray:
            of_years = np.zeros((len(self.years), self.population.num_rows))
            for one in self._central:
                for i, year in enumerate(self.years):
                    for given in (getattr(taken, what) for taken in getattr(one, path).taken[year]):
                        of_years[i] += given[payer][one.kind] if payer in given else 0
            return of_years.ravel()

        received: dict[str, np.ndarray] = {}
        for payer, names in AID_RECEIVED.items():
            paths = ("policies", "law")
            columns = [every_year(path, what, payer) for what in ("aid", "aided") for path in paths]
            if any(column.any() for column in columns):
                received |= dict(zip(names, columns, strict=True))
        return received

    def offers(self) -> list[Offer]:
        """Say what each option costs those who choose in the first year, today and with the policies."""
        first = self.years[0]
        return [offer for one in self._central for offer in one.model.offers(first, one.law, one.changed)]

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

        def in_groups(of_each_kind: np.ndarray, outcome: Outcome) -> np.ndarray:
            total = np.bincount(group, weights * of_each_kind[outcome.kind], minlength=len(labels))
            return np.append(total.sum(), total[1:]) if by == DECILE else total

        def chosen(outcomes: Sequence[Outcome]) -> Iterator[tuple[dict[str, Any], list[np.ndarray]]]:
            """Yield how many choose, take each option without the policies, with them, and how many more."""
            for year, outcome in product(self.years, outcomes):
                choices = outcome.model.choices(year, outcome.law, outcome.changed)
                for choice, (law, policies) in zip(choices, outcome.taken(year), strict=True):
                    taken = (choice.before, choice.after, policies.number - law.number)
                    for option, *counts in zip(choice.way.options, *taken, strict=True):
                        about = {"decision": choice.decision.id, "way": choice.way.id, "option": option.id}
                        in_all = [in_groups(count, outcome) for count in (choice.deciders, *counts)]
                        yield {"year": year, **about}, in_all

        rows = []
        for of_an_option in zip(*(list(chosen(outcomes)) for _, outcomes in self._outcomes()), strict=True):
            about, (deciders, before, after, _) = of_an_option[0]
            with np.errstate(invalid="ignore"):  # with a variant, nobody may have to choose in a group
                effects = np.array([(then - now) / count for _, (count, now, then, _) in of_an_option])
            more = np.array([counts[-1] for _, counts in of_an_option])
            for i in np.flatnonzero(deciders):
                rows.append(
                    {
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

    def _followed(
        self, outcomes: Sequence[Outcome]
    ) -> Iterator[tuple[int, str, Callable[[Situations], float], Situations, Situations]]:
        """Yield each share to follow: its year, its name, how to read it, then the rows of the two paths."""
        for year in self.years:
            for one, group in zip(outcomes, self._apart, strict=True):
                paths = (one.policies.situations[year], one.law.situations[year])
                for decision, name in ((decision, name) for decision in group for name in decision.shown):
                    yield year, name, _share(decision, decision.shown[name].who), *paths

    @cached_property
    def _totals(self) -> list[tuple[list[list[float]], AidTotals]]:
        """What the manifest says of the result, then of each variant: the shares followed, and the aid."""
        return [
            (
                [[owned(rows) for rows in paths] for _, _, owned, *paths in self._followed(outcomes)],
                aid_totals(outcomes, self.decisions, self.years),
            )
            for _, outcomes in self._outcomes()
        ]

    def equipment(self) -> dict[str, Any]:
        """Return the share of households that own each thing followed: each year, in all and by tenth.

        ``lowest`` and ``highest`` are about the share with the policies. ``effect``, ``effect_lowest``
        and ``effect_highest`` are about its difference with the share under the law: a documented value
        that moves both shares alike does not make the effect uncertain.
        """
        equipment: dict[str, Any] = {str(year): {} for year in self.years}
        shares = np.array([shares for shares, _ in self._totals])
        for i, (year, name, owned, policies, law) in enumerate(self._followed(self._central)):
            with_policies, current_law = shares[:, i].T.tolist()
            effects = [after - before for after, before in zip(with_policies, current_law, strict=True)]
            equipment[str(year)][name] = {
                "policies": with_policies[0],
                "current_law": current_law[0],
                "lowest": min(with_policies),
                "highest": max(with_policies),
                "effect": effects[0],
                "effect_lowest": min(effects),
                "effect_highest": max(effects),
                "policies_by_tenth": _by_tenth(owned, policies),
                "current_law_by_tenth": _by_tenth(owned, law),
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
                "aid": aid_by_year(
                    self._central, [aid for _, aid in self._totals], self.decisions, self.years
                ),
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


def _share(decision: Decision, condition: Condition) -> Callable[[Situations], float]:
    """Return what gives the share of the things decided on, among some households, that meet a condition."""
    return lambda rows: rows.share(condition.met(rows), decision.count.read(rows))


def _by_tenth(share: Callable[[Situations], float], situations: Situations) -> list[float]:
    return [share(situations.where(situations.columns[TENTH] == tenth)) for tenth in TENTHS]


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
