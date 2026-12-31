# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The decisions of households during one run, under its policies and under today's law."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cached_property
from typing import TYPE_CHECKING, Any

import numpy as np
import pyarrow as pa

from reformlab.data.emission_factors import KG_CO2_PER_UNIT
from reformlab.data.weights import household_tenths, household_weights
from reformlab.investment.decision import DECISIONS_FOLDER, Condition, Decision, read_decision
from reformlab.investment.model import Model, Path
from reformlab.investment.situations import TENTH, Situations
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
from reformlab.text import Text, listed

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
    """What some decisions give over the years: the model, then its two paths."""

    model: Model
    policies: Path
    law: Path


@dataclass(frozen=True)
class InvestmentRun:
    """The decisions of households during one run, under its policies and under today's law."""

    decisions: tuple[Decision, ...]
    population: pa.Table
    policies: tuple[CarbonTaxParameters, ...]
    years: range
    law_rate: float = CURRENT_LAW_RATE

    def __post_init__(self) -> None:
        first = max(decision.first_year or self.years[0] for decision in self.decisions)
        if self.years[0] < first:
            raise ValueError(
                Text(
                    f"Purchases are known from {first} on, and the run starts in {self.years[0]}",
                    f"Les achats sont connus à partir de {first}, et la simulation commence en "
                    f"{self.years[0]}",
                )
            )
        needed = {"income"}.union(*(decision.columns for decision in self.decisions)) - {TENTH}
        if missing := needed - set(self.population.column_names):
            names = listed(sorted(missing))
            raise ValueError(
                Text(f"The population has no {names.en}", f"La population n'a pas de colonne {names.fr}")
            )
        if not set(TENTHS) <= set(self._tenths):
            raise ValueError(
                Text(
                    "The population has no household in some tenths",
                    "La population n'a aucun ménage dans certains dixièmes",
                )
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
        """Follow the households under the law, then under the policies."""
        columns = {column for decision in decisions for column in decision.columns} - {TENTH}
        table = {column: self.population.column(column).to_numpy() for column in sorted(columns)}
        model = Model(
            decisions,
            {**table, TENTH: self._tenths},
            household_weights(self.population),
        )
        law = model.follow(self.years[-1], {})
        return Outcome(model, model.follow(self.years[-1], self._added_prices, law), law)

    @cached_property
    def _variants(self) -> list[tuple[Mapping[str, Any], Outcome]]:
        """What each documented variant of a decision gives, the other decisions being unchanged."""
        found = []
        for i, decision in enumerate(self.decisions):
            for variant in decision.variants:
                changed = [*self.decisions[:i], decision.with_variant(variant), *self.decisions[i + 1 :]]
                found.append((variant, self._outcome(changed)))
        return found

    def _scales(self, model: Model, path: Path) -> dict[int, Scale]:
        """Return what the energy of each household is multiplied by, each year."""

        def scale(column: str, burnt: np.ndarray) -> np.ndarray:
            before = self.population.column(column).to_numpy()
            return np.asarray(np.divide(burnt, before, out=np.ones(len(burnt)), where=before != 0))

        energies = {year: model.energy(path.situations[year]) for year in self.years}
        return {
            year: {column: scale(column, burnt) for column, burnt in energy.items()}
            for year, energy in energies.items()
        }

    def adapters(self, adapter: ComputationAdapter) -> tuple[InvestmentAdapter, InvestmentAdapter]:
        """Return the adapter that computes the policies, then the one for today's law."""
        model, policies, law = self._central.model, self._central.policies, self._central.law
        return (
            InvestmentAdapter(adapter, self._scales(model, policies)),
            InvestmentAdapter(adapter, self._scales(model, law)),
        )

    def sensitivity(
        self, variants: Sequence[Variant], reference: Sequence[CarbonTaxParameters]
    ) -> dict[int, list[VariantResult]]:
        """Compute the effects of each year with every variant of the data, then of the decisions."""
        results: dict[int, list[VariantResult]] = {year: [] for year in self.years}
        for entry, outcome in [(None, self._central), *self._variants]:
            policies, law = (self._scales(outcome.model, path) for path in (outcome.policies, outcome.law))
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
                results[year] += effects
        return results

    def equipment(self) -> dict[str, Any]:
        """Return the share of households that own each thing followed: each year, in all and by tenth.

        ``lowest`` and ``highest`` are about the share with the policies. ``effect``, ``effect_lowest``
        and ``effect_highest`` are about its difference with the share under the law: a documented value
        that moves both shares alike does not make the effect uncertain.
        """
        outcomes = [self._central, *(outcome for _, outcome in self._variants)]
        policies, law = self._central.policies, self._central.law
        followed = {
            name: _share(decision, condition)
            for decision in self.decisions
            for name, condition in decision.shown.items()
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

    def entry(self) -> AssumptionEntry:
        """Return the manifest entry: the decisions with every value used, and what households then own."""
        return {
            "key": INVESTMENT_DECISIONS,
            "value": {
                "decisions": [dict(decision.written) for decision in self.decisions],
                "vat": VAT,
                "current_law_rate": self.law_rate,
                "current_law_source": CURRENT_LAW_SOURCE,
                "equipment": self.equipment(),
            },
            "source": Text(
                f"The files in {DECISIONS_FOLDER}/ of the population; each value has its own source",
                f"Les fichiers de {DECISIONS_FOLDER}/ de la population ; chaque valeur a sa propre source",
            ),
            "is_default": False,
        }


def values_of(decisions: Sequence[Decision]) -> list[tuple[Mapping[str, Any], tuple[float, float] | None]]:
    """Return every documented value behind the decisions, with the range tested if there is one."""
    values = [
        (entry, decision.tested_range(entry["name"])) for decision in decisions for entry in decision.values
    ]
    return [*values, (VAT, None)]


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
    return InvestmentRun(decisions, population, tuple(policies), years, float(recorded["current_law_rate"]))
