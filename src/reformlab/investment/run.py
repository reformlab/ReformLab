# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The purchases of households during one run, under its policies and under today's law."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cached_property
from typing import TYPE_CHECKING, Any

import numpy as np
import pyarrow as pa

from reformlab.data.weights import household_tenths, household_weights
from reformlab.investment.calibration import CALIBRATION_FILE, TENTHS, Calibration
from reformlab.investment.purchases import (
    DIESEL,
    GAS,
    OIL,
    PETROL,
    Scale,
    Shares,
    all_households,
    equipment,
    scale,
)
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


def added_rates(
    policies: Sequence[CarbonTaxParameters], years: Iterable[int], law_rate: float
) -> dict[int, Scale]:
    """Return what the policies add to the tax in force on one tonne of CO2, by fuel and tenth."""
    tenths = np.arange(1, TENTHS + 1)
    one_row_per_tenth = pa.table({"household_id": tenths})
    return {
        year: {
            column: rate_paid(one_row_per_tenth, policies, year, tenths, column)
            - rate_paid(one_row_per_tenth, [current_law([year], law_rate)], year, tenths, column)
            for column in (PETROL, DIESEL, GAS)
        }
        for year in years
    }


class InvestmentAdapter:
    """Run an adapter on the energy that the equipment of each year still burns."""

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
class InvestmentRun:
    """The purchases of households during one run, under its policies and under today's law."""

    calibration: Calibration
    population: pa.Table
    policies: tuple[CarbonTaxParameters, ...]
    years: range
    law_rate: float = CURRENT_LAW_RATE

    def __post_init__(self) -> None:
        if self.years[0] < self.calibration.first_year:
            first = self.calibration.first_year
            raise ValueError(
                Text(
                    f"Purchases are known from {first} on, and the run starts in {self.years[0]}",
                    f"Les achats sont connus à partir de {first}, et la simulation commence en "
                    f"{self.years[0]}",
                )
            )
        if missing := {PETROL, GAS, OIL, "income"} - set(self.population.column_names):
            names = listed(sorted(missing))
            raise ValueError(
                Text(f"The population has no {names.en}", f"La population n'a pas de colonne {names.fr}")
            )
        if not self._households.all():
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
    def _households(self) -> np.ndarray:
        """Number of households in each tenth."""
        return np.bincount(self._tenths, household_weights(self.population), TENTHS + 1)[1:]

    def equipment(
        self, calibration: Calibration | None = None
    ) -> tuple[dict[int, Shares], dict[int, Shares]]:
        """Return the equipment of each year under the policies, then under today's law."""
        model = calibration or self.calibration
        gas = np.asarray(self.population.column(GAS), dtype=float) * household_weights(self.population)
        gas_per_household = np.bincount(self._tenths, gas, TENTHS + 1)[1:] / self._households
        rates = added_rates(self.policies, self.years, self.law_rate)
        last = self.years[-1]
        return equipment(model, last, rates, gas_per_household), equipment(model, last)

    def scales(self, calibration: Calibration | None = None) -> tuple[dict[int, Scale], dict[int, Scale]]:
        """Return the scale of the energy use of each year, under the policies and under today's law."""
        model = calibration or self.calibration
        tenths = self._tenths
        policies, law = self.equipment(model)
        return (
            {year: scale(model, policies[year], tenths) for year in self.years},
            {year: scale(model, law[year], tenths) for year in self.years},
        )

    def adapters(self, adapter: ComputationAdapter) -> tuple[InvestmentAdapter, InvestmentAdapter]:
        """Return the adapter that computes the policies, then the one for today's law."""
        under_policies, under_law = self.scales()
        return InvestmentAdapter(adapter, under_policies), InvestmentAdapter(adapter, under_law)

    def sensitivity(
        self, variants: Sequence[Variant], reference: Sequence[CarbonTaxParameters]
    ) -> dict[int, list[VariantResult]]:
        """Compute the effects of each year with every variant of the data, then of the purchases."""
        results: dict[int, list[VariantResult]] = {year: [] for year in self.years}
        models: list[tuple[dict[str, Any] | None, Calibration]] = [(None, self.calibration)]
        models += [(entry, self.calibration.with_variant(entry)) for entry in self.calibration.variants]
        for entry, model in models:
            under_policies, under_law = self.scales(model)
            for year in self.years:
                outcomes = carbon_tax_sensitivity(
                    self.population,
                    self.policies,
                    year,
                    variants if entry is None else (),
                    reference=reference,
                    equipment=(under_policies[year], under_law[year]),
                )
                if entry is not None:
                    named = Variant(entry["name"], entry["label"], entry["source"])
                    outcomes = [replace(outcome, variant=named) for outcome in outcomes]
                results[year] += outcomes
        return results

    def entry(self) -> AssumptionEntry:
        """Return the manifest entry: every value used, and the equipment that follows."""
        models = [self.calibration, *(self.calibration.with_variant(v) for v in self.calibration.variants)]
        runs = [self.equipment(model) for model in models]
        owned: dict[str, Any] = {}
        for year in self.years:
            nation = [
                (all_households(model, policies[year]), all_households(model, law[year]))
                for model, (policies, law) in zip(models, runs, strict=True)
            ]
            policies, law = runs[0][0][year], runs[0][1][year]
            owned[str(year)] = {
                name: {
                    "policies": nation[0][0][name],
                    "current_law": nation[0][1][name],
                    "lowest": min(under_policies[name] for under_policies, _ in nation),
                    "highest": max(under_policies[name] for under_policies, _ in nation),
                    "policies_by_tenth": getattr(policies, name).tolist(),
                    "current_law_by_tenth": getattr(law, name).tolist(),
                }
                for name in ("electric_cars", "gas_homes", "oil_homes")
            }
        return {
            "key": INVESTMENT_DECISIONS,
            "value": {
                **self.calibration.to_dict(),
                "current_law_rate": self.law_rate,
                "current_law_source": CURRENT_LAW_SOURCE,
                "equipment": owned,
            },
            "source": Text(
                f"{CALIBRATION_FILE} of the population; each value has its own source",
                f"{CALIBRATION_FILE} de la population ; chaque valeur a sa propre source",
            ),
            "is_default": False,
        }


def recorded_investment(assumptions: Sequence[AssumptionEntry]) -> dict[str, Any] | None:
    """Read back the investment decisions of a run from its manifest, None if it had none."""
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
    """Rebuild the purchases of a run from its manifest: a run keeps the values it was made with."""
    law_rate = float(recorded["current_law_rate"])
    return InvestmentRun(Calibration.from_dict(recorded), population, tuple(policies), years, law_rate)

