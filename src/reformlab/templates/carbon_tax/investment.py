# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Cars and heating systems that households buy over the years, with and without a change of tax.

Each tenth of households owns a share of electric cars, and lives in homes of which a share is
heated with gas or oil. These shares follow published statistics, then go on as in the last year
observed. A carbon tax above or below the one in force changes what is chosen at each purchase:
a logit model starts from the observed shares and moves them with the cost the tax adds. The
taxed energy of a population then follows the equipment that still burns fuel.

Every value comes from the ``investment.json`` file of the population, with its source, and with
a range when it is an assumption. A population without this file has no investment decisions.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pyarrow as pa

from reformlab.data.emission_factors import HOUSEHOLD_FUEL_FACTORS
from reformlab.data.weights import household_weights
from reformlab.templates.carbon_tax.compute import (
    ENERGY_COLUMN_TO_FACTOR,
    assign_income_deciles,
)
from reformlab.templates.carbon_tax.current_law import (
    CURRENT_LAW_RATE,
    CURRENT_LAW_SOURCE,
    current_law,
)
from reformlab.templates.carbon_tax.sensitivity import (
    Variant,
    VariantResult,
    carbon_tax_sensitivity,
    rate_paid,
    scale_energy,
)
from reformlab.templates.schema import CarbonTaxParameters

if TYPE_CHECKING:
    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.computation.types import ComputationResult, PolicyConfig, PopulationData
    from reformlab.governance.manifest import AssumptionEntry

INVESTMENT_FILE = "investment.json"
INVESTMENT_DECISIONS = "investment_decisions"  # key of the manifest entry
TARGET_YEAR = 2035
TENTHS = 10
_PETROL, _DIESEL = "energy_transport_fuel", "energy_transport_diesel"
_GAS, _OIL = "energy_natural_gas", "energy_heating_fuel"
_TONNES_PER_UNIT = {
    column: next(kg for category, kg, _, _ in HOUSEHOLD_FUEL_FACTORS if category == factor) / 1000
    for column, factor in ENERGY_COLUMN_TO_FACTOR.items()
}

# What each energy column is multiplied by, for each row of a population
Scale = Mapping[str, np.ndarray]


@dataclass(frozen=True)
class Shares:
    """Equipment of each tenth on 1 January of a year, as shares between 0 and 1."""

    electric_cars: np.ndarray
    gas_homes: np.ndarray
    oil_homes: np.ndarray


@dataclass(frozen=True)
class Investment:
    """The documented values of a population, and what follows from them.

    Attributes:
        base_year: Year of the energy use written in the population.
        first_year: First year that can be simulated.
        parameters: One entry per value: name, label, unit, value, source, and the assumption
            made when the source does not measure exactly that.
        variants: Documented changes of some values, each with its source.
        assumptions: What the model leaves out, in plain words.
    """

    base_year: int
    first_year: int
    parameters: tuple[dict[str, Any], ...]
    variants: tuple[dict[str, Any], ...]
    assumptions: tuple[str, ...]

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Investment:
        """Read the content of an ``investment.json`` file, or of a manifest.

        Raises:
            ValueError: If a value has no source, or if an entry is missing or unknown.
        """
        try:
            investment = cls(
                base_year=int(data["base_year"]),
                first_year=int(data["first_year"]),
                parameters=tuple(dict(entry) for entry in data["parameters"]),
                variants=tuple(dict(entry) for entry in data["variants"]),
                assumptions=tuple(data["assumptions"]),
            )
            names = {str(entry["name"]) for entry in investment.parameters}
            for entry in (*investment.parameters, *investment.variants):
                if not str(entry["source"]).strip():
                    raise ValueError(f"{entry['name']!r} has no source")
            for variant in investment.variants:
                if unknown := set(variant["set"]) - names:
                    raise ValueError(f"variant {variant['name']!r} changes unknown {sorted(unknown)}")
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"investment decisions are not described correctly: {exc!r}") from exc
        return investment

    def to_dict(self) -> dict[str, Any]:
        """Return the content of the file, for the manifest."""
        return {
            "base_year": self.base_year,
            "first_year": self.first_year,
            "parameters": [dict(entry) for entry in self.parameters],
            "variants": [dict(entry) for entry in self.variants],
            "assumptions": list(self.assumptions),
        }

    def with_variant(self, variant: Mapping[str, Any]) -> Investment:
        """Return the same model with the values of one variant."""
        changed: Mapping[str, Any] = variant["set"]
        return replace(
            self,
            parameters=tuple(
                {**entry, "value": changed.get(entry["name"], entry["value"])} for entry in self.parameters
            ),
        )

    def tested_range(self, name: str) -> tuple[float, float] | None:
        """Return the lowest and the highest value a parameter takes, None if it never changes."""
        tested = [variant["set"][name] for variant in self.variants if name in variant["set"]]
        if not tested:
            return None
        central = next(entry["value"] for entry in self.parameters if entry["name"] == name)
        numbers: list[float] = []
        for value in (central, *tested):
            numbers += value.values() if isinstance(value, dict) else np.ravel(value).tolist()
        return min(numbers), max(numbers)

    def _by_tenth(self, name: str) -> np.ndarray:
        value = next(entry["value"] for entry in self.parameters if entry["name"] == name)
        return np.broadcast_to(np.asarray(value, dtype=float), (TENTHS,))

    def _number(self, name: str) -> float:
        return float(self._by_tenth(name)[0])

    def _by_year(self, name: str) -> dict[int, float]:
        """Return a yearly percentage as shares. Years are text in a JSON file."""
        value = next(entry["value"] for entry in self.parameters if entry["name"] == name)
        return {int(year): float(share) / 100 for year, share in value.items()}

    def equipment(
        self,
        last_year: int,
        added_rates: Mapping[int, Scale] | None = None,
        gas_per_household: np.ndarray | None = None,
    ) -> dict[int, Shares]:
        """Return the equipment of each tenth, for each year from ``first_year``.

        Args:
            last_year: Last year returned.
            added_rates: For each year with a tax other than the one in force, what a tonne of
                CO2 costs more, in EUR, by energy column and tenth. None: the law of today.
            gas_per_household: Gas burnt by the average household of each tenth in the base
                year, in m3. Needed with ``added_rates``.
        """
        added = added_rates or {}
        cars = self._cars(last_year, added)
        gas = self._gas_homes(last_year, added, gas_per_household)
        oil = _go_on(self._by_year("oil_homes"), self._number("oil_homes_change"), last_year)
        return {
            year: Shares(cars[year], gas[year], np.full(TENTHS, oil[year]))
            for year in range(self.first_year, last_year + 1)
        }

    def _cars(self, last_year: int, added: Mapping[int, Scale]) -> dict[int, np.ndarray]:
        """Share of electric cars: some cars are replaced each year, by new or used ones."""
        owned = self._by_tenth("cars_2023")
        new, used = self._by_tenth("new_cars_2022"), self._by_tenth("used_cars_2022")
        new_2022 = self._by_tenth("new_electric_cars_2022") / new
        used_2022 = self._by_tenth("used_electric_cars_2022") / used
        new_rate, used_rate = new / owned, used / owned
        new_share, used_share = self._by_year("new_electric_share"), self._by_year("used_electric_share")
        observed = max(new_share)
        target = self._number("new_electric_share_2035") / 100

        def path(end: int, added: Mapping[int, Scale], used_per_owned: float) -> dict[int, np.ndarray]:
            share = self._by_tenth("electric_cars_2023") / owned
            shares = {self.first_year: share}
            for year in range(self.first_year, end):
                if year <= observed:
                    new_now, used_now = new_share[year], used_share[year]
                else:
                    done = min(1.0, (year - observed) / (TARGET_YEAR - observed))
                    new_now = new_share[observed] + (target - new_share[observed]) * done
                    used_now = min(1.0, used_per_owned * float(np.average(share, weights=owned)))
                bought_new = _shift(new_2022, _log_odds(new_now) - _log_odds(new_share[2022]))
                bought_used = _shift(used_2022, _log_odds(used_now) - _log_odds(used_share[2022]))
                if year in added:
                    bought_new = _shift(bought_new, self._car_response(added[year]))
                share = share * (1 - new_rate - used_rate) + new_rate * bought_new + used_rate * bought_used
                shares[year + 1] = share
            return shares

        # Used cars come from the cars on the road: their electric share follows it.
        fleet = float(np.average(path(observed, {}, 0.0)[observed], weights=owned))
        return path(last_year, added, used_share[observed] / fleet)

    def _car_response(self, added: Scale) -> np.ndarray:
        """Change of the log-odds of buying electric, for the tax a car that burns fuel pays."""
        tonnes_per_100_km = {
            _PETROL: self._number("petrol_per_100_km") * _TONNES_PER_UNIT[_PETROL],
            _DIESEL: self._number("diesel_per_100_km") * _TONNES_PER_UNIT[_DIESEL],
        }
        per_100_km = sum((added[c] * t for c, t in tonnes_per_100_km.items()), start=np.zeros(TENTHS))
        a_year = self._by_tenth("km_per_car") / 100 * per_100_km
        years = _present_value(self._by_tenth("car_interest_rate"), self._number("car_years"))
        cost = a_year * (1 + self._number("vat") / 100) * years * self._number("fuel_cost_weight")
        return np.asarray(-self._by_tenth("car_sensitivity") * cost / 1000)

    def _gas_homes(
        self, last_year: int, added: Mapping[int, Scale], gas_per_household: np.ndarray | None
    ) -> dict[int, np.ndarray]:
        """Share of homes heated with gas: some owners replace their system, and may leave gas."""
        observed = self._by_year("gas_homes")
        today = _go_on(observed, self._number("gas_homes_change"), last_year)
        kept_today = self._number("gas_kept") / 100
        replaced = self._number("gas_replaced") / 100
        still = np.ones(TENTHS)
        shares = {}
        for year in range(self.first_year, last_year + 1):
            shares[year] = today[year] * still
            if year in added:
                if gas_per_household is None:
                    raise ValueError("the gas burnt by each tenth is needed to simulate its choices")
                # Only homes heated with gas burn it, about the same share of each tenth
                tonnes = gas_per_household / observed[self.base_year] * _TONNES_PER_UNIT[_GAS]
                years = _present_value(self._by_tenth("heating_interest_rate"), self._number("heating_years"))
                cost = added[year][_GAS] * tonnes * (1 + self._number("vat") / 100) * years
                response = self._by_tenth("heating_sensitivity") * cost / 1000
                kept = _shift(np.full(TENTHS, kept_today), response)
                still = still * (1 - replaced * (kept_today - kept))
        return shares

    def scale(self, shares: Shares, tenths: np.ndarray) -> Scale:
        """Return what the energy of each row is multiplied by, for the equipment of its tenth."""
        electric_then = self._number("electric_cars_2017") / 100
        cars = ((1 - shares.electric_cars) / (1 - electric_then))[tenths - 1]
        gas = (shares.gas_homes / self._by_year("gas_homes")[self.base_year])[tenths - 1]
        oil = (shares.oil_homes / self._by_year("oil_homes")[self.base_year])[tenths - 1]
        return {_PETROL: cars, _DIESEL: cars, _GAS: gas, _OIL: oil}

    def all_households(self, shares: Shares) -> dict[str, float]:
        """Return the shares for all households together. Tenths have as many homes each."""
        return {
            "electric_cars": float(np.average(shares.electric_cars, weights=self._by_tenth("cars_2023"))),
            "gas_homes": float(shares.gas_homes.mean()),
            "oil_homes": float(shares.oil_homes.mean()),
        }


def _log_odds(share: float) -> float:
    share = min(max(share, 1e-12), 1 - 1e-12)
    return float(np.log(share / (1 - share)))


def _shift(shares: np.ndarray, change: float | np.ndarray) -> np.ndarray:
    """Move shares by a change of their log-odds: they stay between 0 and 1."""
    odds = shares * np.exp(np.clip(change, -500, 500))  # beyond, the exponential overflows
    return np.asarray(odds / (1 - shares + odds))


def _present_value(interest: np.ndarray, years: float) -> np.ndarray:
    """Return what one euro a year for some years is worth on the day of the purchase."""
    rate = interest / 100
    return np.asarray((1 - (1 + rate) ** -years) / rate)


def _go_on(observed: Mapping[int, float], change: float, last_year: int) -> dict[int, float]:
    """Continue a yearly series by the same change in % each year."""
    last = max(observed)
    after = {y: observed[last] * (1 + change / 100) ** (y - last) for y in range(last + 1, last_year + 1)}
    return {**observed, **after}


def load_investment(path: Path) -> Investment:
    """Read an ``investment.json`` file.

    Raises:
        ValueError: If the file cannot be read or misses a source.
    """
    try:
        return Investment.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path.name} cannot be read: {exc}") from exc


def added_rates(
    policies: Sequence[CarbonTaxParameters], years: Iterable[int], law_rate: float
) -> dict[int, Scale]:
    """Return what the policies add to the tax in force on one tonne of CO2, by fuel and tenth."""
    tenths = pa.array(range(1, TENTHS + 1), type=pa.int64())
    one_row_per_tenth = pa.table({"household_id": tenths})
    return {
        year: {
            column: rate_paid(one_row_per_tenth, policies, year, tenths, column)
            - rate_paid(one_row_per_tenth, [current_law([year], law_rate)], year, tenths, column)
            for column in (_PETROL, _DIESEL, _GAS)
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

    investment: Investment
    population: pa.Table
    policies: tuple[CarbonTaxParameters, ...]
    years: range
    law_rate: float = CURRENT_LAW_RATE

    def __post_init__(self) -> None:
        if self.years[0] < self.investment.first_year:
            first = self.investment.first_year
            raise ValueError(f"purchases are known from {first} on, and the run starts in {self.years[0]}")
        if missing := {_PETROL, _GAS, _OIL, "income"} - set(self.population.column_names):
            raise ValueError(f"the population is missing column(s) {', '.join(sorted(missing))}")
        if not self._households.all():
            raise ValueError("the population has no household in some tenths")

    @property
    def _tenths(self) -> np.ndarray:
        incomes = self.population.column("income").combine_chunks()
        return np.asarray(assign_income_deciles(incomes, household_weights(self.population)))

    @property
    def _households(self) -> np.ndarray:
        """Number of households in each tenth."""
        return np.bincount(self._tenths, household_weights(self.population), TENTHS + 1)[1:]

    def equipment(self, investment: Investment | None = None) -> tuple[dict[int, Shares], dict[int, Shares]]:
        """Return the equipment of each year under the policies, then under today's law."""
        model = investment or self.investment
        gas = np.asarray(self.population.column(_GAS), dtype=float) * household_weights(self.population)
        gas_per_household = np.bincount(self._tenths, gas, TENTHS + 1)[1:] / self._households
        rates = added_rates(self.policies, self.years, self.law_rate)
        last = self.years[-1]
        return model.equipment(last, rates, gas_per_household), model.equipment(last)

    def scales(self, investment: Investment | None = None) -> tuple[dict[int, Scale], dict[int, Scale]]:
        """Return the scale of the energy use of each year, under the policies and under today's law."""
        model = investment or self.investment
        tenths = self._tenths
        policies, law = self.equipment(model)
        return (
            {year: model.scale(policies[year], tenths) for year in self.years},
            {year: model.scale(law[year], tenths) for year in self.years},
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
        models: list[tuple[dict[str, Any] | None, Investment]] = [(None, self.investment)]
        models += [(entry, self.investment.with_variant(entry)) for entry in self.investment.variants]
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
        models = [self.investment, *(self.investment.with_variant(v) for v in self.investment.variants)]
        runs = [self.equipment(model) for model in models]
        equipment: dict[str, Any] = {}
        for year in self.years:
            nation = [
                (model.all_households(policies[year]), model.all_households(law[year]))
                for model, (policies, law) in zip(models, runs, strict=True)
            ]
            policies, law = runs[0][0][year], runs[0][1][year]
            equipment[str(year)] = {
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
                **self.investment.to_dict(),
                "current_law_rate": self.law_rate,
                "current_law_source": CURRENT_LAW_SOURCE,
                "equipment": equipment,
            },
            "source": f"{INVESTMENT_FILE} of the population; each value has its own source",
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
    return InvestmentRun(Investment.from_dict(recorded), population, tuple(policies), years, law_rate)

