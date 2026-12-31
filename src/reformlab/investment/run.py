# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The decisions of households during one run, under its policies and under today's law."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import TYPE_CHECKING, Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.emission_factors import KG_CO2_PER_UNIT
from reformlab.data.weights import household_tenths, household_weights
from reformlab.indicators.groups import DECILE, check_group_by
from reformlab.investment.decision import Condition, Decision, named, refusal
from reformlab.investment.model import Model, Path, Policies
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
from reformlab.templates.carbon_tax.current_law import CURRENT_LAW_RATE, CURRENT_LAW_SOURCE, current_law
from reformlab.templates.carbon_tax.sensitivity import (
    Variant,
    VariantResult,
    carbon_tax_sensitivity,
    rate_paid,
    scale_energy,
)
from reformlab.templates.schema import CarbonTaxParameters
from reformlab.text import Refusal, Text, in_both

if TYPE_CHECKING:
    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.computation.types import ComputationResult, PopulationData
    from reformlab.governance.manifest import AssumptionEntry
    from reformlab.templates.schema import PolicyConfig

INVESTMENT_DECISIONS = "investment_decisions"  # key of the manifest entry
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
        "The public budget counts the tax and the aid. Everyone who takes an option receives its aid, and "
        "the State pays all of it.",
        "Le budget public compte la taxe et l'aide. Tous ceux qui prennent une option reçoivent son aide, et "
        "l'État la paie en entier.",
    ),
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
class Outcome:
    """What some decisions give over the years: the model, its two paths, and the kind of each household.

    ``changed`` is what the policies change. The model follows one household of each kind: see
    ``InvestmentRun._outcome``.
    """

    model: Model
    changed: Policies
    policies: Path
    law: Path
    kind: np.ndarray

    def more_aid(self, year: int) -> float:
        """Return what the policies add to the aid that the State pays in a year, in EUR."""
        return self.policies.aid[year] - self.law.aid[year]

    def energy(self, path: Path, year: int) -> dict[str, np.ndarray]:
        """Return the energy that each household of the population can expect to burn in a year."""
        return {name: burnt[self.kind] for name, burnt in self.model.energy(path.situations[year]).items()}


@dataclass(frozen=True)
class InvestmentRun:
    """The decisions of households during one run, under its policies and under today's law.

    ``policies`` are the carbon taxes. ``changes`` are the other policies: for each decision, the new value of
    some of its costs or barriers, such as an aid, in all the years simulated.
    """

    decisions: tuple[Decision, ...]
    population: pa.Table
    policies: tuple[CarbonTaxParameters, ...]
    years: range
    law_rate: float = CURRENT_LAW_RATE
    changes: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        check_together(self.decisions, self.changes, [*self.population.column_names, TENTH])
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
        if not set(TENTHS) <= set(self._tenths):
            raise Refusal(
                Text("Households cannot decide", "Les ménages ne peuvent pas décider"),
                Text(
                    "The population has no household in some tenths",
                    "La population n'a aucun ménage dans certains dixièmes",
                ),
                Text("Choose another population", "Choisissez une autre population"),
            )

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
        paid, in_force = (
            rate_paid(self.population, taxes, year, self._tenths, column)
            for taxes in (self.policies, [current_law([year], self.law_rate)])
        )
        tonnes = KG_CO2_PER_UNIT[ENERGY_COLUMN_TO_FACTOR[column]] / 1000
        return np.asarray((paid - in_force) * tonnes * (1 + VAT["value"] / 100))

    @cached_property
    def _central(self) -> Outcome:
        return self._outcome(self.decisions)

    def _outcome(self, decisions: Sequence[Decision]) -> Outcome:
        """Follow the households under the law, then under the policies.

        Those that the decisions cannot tell apart are followed as one, with the sum of their weights. The
        carbon tax cannot tell them apart either: what it adds to a price depends on the tenth only.
        """
        changed = [with_policy(decision, self.changes.get(decision.id, {})) for decision in decisions]
        columns, after = (columns_read(self.population, some) for some in (decisions, changed))
        classes = {name: after[name] for decision in changed for name in decision.classes if name in after}
        first, kind = alike([of[name] for of in (columns, classes) for name in sorted(of)])
        weight = np.bincount(kind, household_weights(self.population))
        energies = [name for name in self.population.column_names if name.startswith("energy_")]
        of_each_kind = {name: column[first] for name, column in columns.items()}
        model = Model(decisions, of_each_kind, weight, energies)
        added = {
            year: {column: price[first] for column, price in prices.items()}
            for year, prices in self._added_prices.items()
        }
        policies = Policies(added, changed, {name: of[first] for name, of in classes.items()})
        law = model.follow(self.years)
        return Outcome(model, policies, model.follow(self.years, policies, law), law, kind)

    @cached_property
    def _variants(self) -> list[tuple[Mapping[str, Any], Outcome]]:
        """What each documented variant of a decision gives, the other decisions being unchanged."""
        found = []
        for i, decision in enumerate(self.decisions):
            for variant in decision.variants:
                changed = [*self.decisions[:i], with_variant(decision, variant), *self.decisions[i + 1 :]]
                found.append((variant, self._outcome(changed)))
        return found

    def _scales(self, outcome: Outcome, path: Path) -> dict[int, Scale]:
        """Return what the energy of each household is multiplied by, each year."""

        def scale(column: str, burnt: np.ndarray) -> np.ndarray:
            before = self.population.column(column).to_numpy()
            return np.asarray(np.divide(burnt, before, out=np.ones(len(burnt)), where=before != 0))

        return {
            year: {
                column: scale(column, burnt)
                for column, burnt in outcome.energy(path, year).items()
                if column in self.population.column_names
            }
            for year in self.years
        }

    def adapters(self, adapter: ComputationAdapter) -> tuple[InvestmentAdapter, InvestmentAdapter]:
        """Return the adapter that computes the policies, then the one for today's law."""
        central = self._central
        return (
            InvestmentAdapter(adapter, self._scales(central, central.policies)),
            InvestmentAdapter(adapter, self._scales(central, central.law)),
        )

    def sensitivity(
        self, variants: Sequence[Variant], reference: Sequence[CarbonTaxParameters]
    ) -> dict[int, list[VariantResult]]:
        """Compute the effects of each year with every variant of the data, then of the decisions."""
        results: dict[int, list[VariantResult]] = {year: [] for year in self.years}
        for entry, outcome in [(None, self._central), *self._variants]:
            policies, law = (self._scales(outcome, path) for path in (outcome.policies, outcome.law))
            for year in self.years:
                effects = carbon_tax_sensitivity(
                    self.population,
                    self.policies,
                    year,
                    variants if entry is None else (),
                    reference=reference,
                    equipment=(policies[year], law[year]),
                )
                if entry is not None:
                    named = Variant(entry["name"], entry["label"], entry["source"])
                    effects = [replace(effect, variant=named) for effect in effects]
                results[year] += [
                    replace(effect, budget=effect.budget - outcome.more_aid(year)) for effect in effects
                ]
        return results

    def choices(self, by: str = DECILE) -> pa.Table:
        """Return how likely each option is in each group of households, before the policies and after.

        One row for each year, decision, way, option and group. ``weight`` is how many choose in the year.
        ``before`` and ``after`` are about the same households, those who have to choose under the law.
        ``effect`` is the difference, and ``effect_lowest`` and ``effect_highest`` its range, with every
        documented variant of the decisions. Among the tenths, group 0 stands for all households.

        Raises:
            GroupingRefused: If the column ``by`` does not make groups.
        """
        labels, group = self._grouped(by)
        weights = household_weights(self.population)

        def in_groups(of_each_kind: np.ndarray, outcome: Outcome) -> np.ndarray:
            total = np.bincount(group, weights * of_each_kind[outcome.kind], minlength=len(labels))
            return np.append(total.sum(), total[1:]) if by == DECILE else total

        def chosen(outcome: Outcome, year: int) -> Iterator[tuple[dict[str, str], list[np.ndarray]]]:
            """Yield how many choose, then how many take each option without the policies, and with them."""
            for choice in outcome.model.choices(year, outcome.law, outcome.changed):
                for option, *taken in zip(choice.way.options, choice.before, choice.after, strict=True):
                    about = {"decision": choice.decision.id, "way": choice.way.id, "option": option.id}
                    yield about, [in_groups(counts, outcome) for counts in (choice.deciders, *taken)]

        outcomes = [self._central, *(outcome for _, outcome in self._variants)]
        rows = []
        for year in self.years:
            for of_an_option in zip(*(chosen(outcome, year) for outcome in outcomes), strict=True):
                about, (deciders, before, after) = of_an_option[0]
                with np.errstate(invalid="ignore"):  # with a variant, nobody may have to choose in a group
                    effects = np.array([(then - now) / count for _, (count, now, then) in of_an_option])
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
                            "weight": deciders[i],
                        }
                    )
        return pa.Table.from_pylist(rows)

    def aid(self) -> dict[str, dict[str, float]]:
        """Return what the policies add each year to the aid that the State pays, in EUR.

        ``windfall`` is the part of those who would take the same option without the policies.
        """
        central, outcomes = self._central, [self._central, *(outcome for _, outcome in self._variants)]
        costs = {}
        for year in self.years:
            added = [outcome.more_aid(year) for outcome in outcomes]
            choices = central.model.choices(year, central.law, central.changed) if self.changes else ()
            costs[str(year)] = {
                "cost": added[0],
                "cost_lowest": min(added),
                "cost_highest": max(added),
                "windfall": sum(float(central.model.start.weight @ choice.windfall) for choice in choices),
            }
        return costs

    def _grouped(self, by: str) -> tuple[list[Any], np.ndarray]:
        """Return the name of each group, and the position of the group of each household."""
        if by == DECILE:
            return [0, *TENTHS], self._tenths
        check_group_by(self.population, [by])
        column = self.population[kinds_of_household(self.population)[by]]
        labels = values_of_column(column)
        return labels, pc.index_in(column, pa.array(labels, column.type)).to_numpy()

    def equipment(self) -> dict[str, Any]:
        """Return the share of households that own each thing followed: each year, in all and by tenth.

        ``lowest`` and ``highest`` are about the share with the policies. ``effect``, ``effect_lowest``
        and ``effect_highest`` are about its difference with the share under the law: a documented value
        that moves both shares alike does not make the effect uncertain.
        """
        outcomes = [self._central, *(outcome for _, outcome in self._variants)]
        policies, law = self._central.policies, self._central.law
        followed = {
            name: _share(decision, shown.who)
            for decision in self.decisions
            for name, shown in decision.shown.items()
        }
        equipment: dict[str, Any] = {}
        for year in self.years:
            equipment[str(year)] = {}
            for name, owned in followed.items():
                shares = [owned(outcome.policies.situations[year]) for outcome in outcomes]
                effects = [
                    share - owned(outcome.law.situations[year])
                    for share, outcome in zip(shares, outcomes, strict=True)
                ]
                equipment[str(year)][name] = {
                    "policies": shares[0],
                    "current_law": owned(law.situations[year]),
                    "lowest": min(shares),
                    "highest": max(shares),
                    "effect": effects[0],
                    "effect_lowest": min(effects),
                    "effect_highest": max(effects),
                    "policies_by_tenth": _by_tenth(owned, policies.situations[year]),
                    "current_law_by_tenth": _by_tenth(owned, law.situations[year]),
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
                "aid": self.aid(),
            },
            "source": Text(
                f"The files in {DECISIONS_FOLDER}/ of the population, then the decisions given with the run; "
                "each value has its own source",
                f"Les fichiers de {DECISIONS_FOLDER}/ de la population, puis les décisions données avec la "
                "simulation ; chaque valeur a sa propre source",
            ),
            "is_default": False,
        }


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


def assumptions_of(decisions: Sequence[Decision]) -> list[Text]:
    """Return what the decisions leave out, then what the model does."""
    said = [text for decision in decisions for text in decision.assumptions]
    for name in (in_both(d.name) for d in decisions if not d.energies & ENERGY_COLUMN_TO_FACTOR.keys()):
        said.append(
            Text(
                f"No carbon tax changes '{name.en}': its options change no fuel that is taxed.",
                f"Aucune taxe carbone ne change « {name.fr} » : aucune option ne change un carburant taxé.",
            )
        )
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


def recorded_investment(assumptions: Sequence[AssumptionEntry]) -> dict[str, Any] | None:
    """Read back the decisions of a run from its manifest, None if it had none."""
    for entry in assumptions:
        if entry["key"] == INVESTMENT_DECISIONS:
            return dict(entry["value"])
    return None


def recorded_run(
    recorded: Mapping[str, Any],
    population: pa.Table,
    policies: Sequence[CarbonTaxParameters],
    years: range,
) -> InvestmentRun:
    """Rebuild the decisions of a run from its manifest: a run keeps the values it was made with."""
    decisions = tuple(read_decision(written) for written in recorded["decisions"])
    rate = float(recorded["current_law_rate"])
    return InvestmentRun(decisions, population, tuple(policies), years, rate, recorded.get("changes", {}))
