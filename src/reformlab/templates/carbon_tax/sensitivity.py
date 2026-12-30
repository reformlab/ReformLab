# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""How far the result of carbon taxes moves when a documented input changes.

A population folder may hold a ``sensitivity.json`` file: a list of variants, each
with its source. The same simulation is run once per variant. The lowest and the
highest results give a range of sensitivity. It is not a confidence interval: the
variants have no probability, and errors nobody documented are not in it.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.emission_factors import (
    HOUSEHOLD_FUEL_FACTORS,
    household_fuel_emission_index,
)
from reformlab.data.weights import household_weights
from reformlab.templates.carbon_tax.compute import (
    ENERGY_COLUMN_TO_FACTOR,
    assign_income_deciles,
    compute_tax_burden,
    simulate_household_carbon_tax,
)
from reformlab.templates.schema import CarbonTaxParameters

SENSITIVITY_FILE = "sensitivity.json"
CENTRAL = "central"


@dataclass(frozen=True)
class PriceResponse:
    """Households' reaction to the price of one fuel.

    Attributes:
        elasticity: Price elasticity of consumption, negative.
        price: Price per unit of the energy column, taxes included, in EUR.
    """

    elasticity: float
    price: float


@dataclass(frozen=True)
class Variant:
    """One documented change in the inputs.

    Attributes:
        name: Short identifier.
        label: What changes, in plain words.
        source: Where the alternative value comes from.
        scale: Factor applied to some energy columns: one number, or one per row of
            the population.
        price_response: Reaction by energy column, for a tax that differs from
            ``observed_rate``.
        observed_rate: Carbon tax rate already in the observed consumption, EUR/tCO2.
        vat: VAT rate added on top of the carbon tax in the consumer price.
    """

    name: str
    label: str
    source: str
    scale: Mapping[str, float | Sequence[float]] = field(default_factory=dict)
    price_response: Mapping[str, PriceResponse] = field(default_factory=dict)
    observed_rate: float = 0.0
    vat: float = 0.0


@dataclass(frozen=True)
class VariantResult:
    """Carbon tax paid by households under one variant, all policies together, EUR per year."""

    variant: Variant
    revenue: float
    mean_tax: float
    mean_tax_by_decile: tuple[float, ...]
    # What the State gains compared with the reference: what households lose
    budget: float
    # Income with the policies minus income under the reference
    mean_effect: float
    mean_effect_by_decile: tuple[float, ...]


def load_variants(path: Path) -> tuple[Variant, ...]:
    """Read the variants of a population from its ``sensitivity.json``.

    Raises:
        ValueError: If the file cannot be read, or if a variant has no source, no effect,
            or an unknown column.
    """
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
        return tuple(_read_variants(entries))
    except (TypeError, AttributeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path.name} is not a list of variants: {exc}") from exc


def _read_variants(entries: list[dict[str, Any]]) -> Iterator[Variant]:
    for entry in entries:
        responses = {
            column: PriceResponse(**response)
            for column, response in entry.pop("price_response", {}).items()
        }
        variant = Variant(**entry, price_response=responses)
        unknown = ({*variant.scale} | {*responses}) - set(ENERGY_COLUMN_TO_FACTOR)
        if unknown:
            raise ValueError(f"variant {variant.name!r} has unknown column(s) {sorted(unknown)}")
        if not variant.source.strip():
            raise ValueError(f"variant {variant.name!r} has no source")
        if not variant.scale and not responses:
            raise ValueError(f"variant {variant.name!r} changes nothing")
        for column, factor in variant.scale.items():
            if not np.all(np.isfinite(factors := np.asarray(factor, float))) or factors.min() < 0:
                raise ValueError(f"variant {variant.name!r} has a negative factor for {column!r}")
        for column, response in responses.items():
            if not response.price > 0:
                raise ValueError(f"variant {variant.name!r} needs a price above 0 for {column!r}")
        yield variant


def _kg_per_unit(column: str) -> float:
    """Return the CO2 released by one unit of an energy column."""
    factors = {category: value for category, value, _, _ in HOUSEHOLD_FUEL_FACTORS}
    return factors[ENERGY_COLUMN_TO_FACTOR[column]]


def scale_energy(population: pa.Table, factors: Mapping[str, np.ndarray]) -> pa.Table:
    """Multiply the energy columns that a population has, by one number or one per row."""
    for column, factor in factors.items():
        if column in population.column_names:
            quantity = pc.cast(population.column(column), pa.float64()).to_numpy()
            population = population.set_column(
                population.schema.get_field_index(column), column, pa.array(quantity * factor)
            )
    return population


def rate_paid(
    population: pa.Table,
    policies: Sequence[CarbonTaxParameters],
    year: int,
    deciles: pa.Array,
    column: str,
) -> np.ndarray:
    """Return what each row pays for one more tonne of CO2 from one fuel, in EUR.

    Coverage, exemptions and rates by tenth all count, and several taxes add up.
    """
    nothing = pa.array([0.0] * population.num_rows)
    one_tonne = pa.table(
        {
            "household_id": population.column("household_id"),
            **dict.fromkeys(ENERGY_COLUMN_TO_FACTOR, nothing),
            column: pa.array([1000 / _kg_per_unit(column)] * population.num_rows),
        }
    )
    emission_index = household_fuel_emission_index(year)
    rates = np.zeros(population.num_rows)
    for policy in policies:
        rates += np.asarray(
            compute_tax_burden(one_tonne, policy, emission_index, year, income_deciles=deciles),
            dtype=float,
        )
    return rates


def _apply(
    population: pa.Table,
    variant: Variant,
    policies: Sequence[CarbonTaxParameters],
    year: int,
    deciles: pa.Array,
) -> pa.Table:
    """Return the population with the energy use this variant implies under the policies."""
    factors = {column: np.asarray(factor, float) for column, factor in variant.scale.items()}
    for column, factor in factors.items():
        if factor.ndim and len(factor) != population.num_rows:
            raise ValueError(
                f"variant {variant.name!r} has {len(factor)} factors for {column!r}, "
                f"but the population has {population.num_rows} rows"
            )
    for column, response in variant.price_response.items():
        kg = _kg_per_unit(column)
        rate = rate_paid(population, policies, year, deciles, column)
        added_tax = (rate - variant.observed_rate) * kg / 1000 * (1 + variant.vat)
        reaction = (1 + added_tax / response.price) ** response.elasticity
        factors[column] = factors.get(column, np.asarray(1.0)) * reaction

    return scale_energy(population, factors)


def _simulate(
    population: pa.Table, policies: Sequence[CarbonTaxParameters], year: int
) -> tuple[np.ndarray, np.ndarray]:
    """Return the tax paid by each row, and its income after the taxes minus before."""
    tax = np.zeros(population.num_rows)
    effect = np.zeros(population.num_rows)
    for policy in policies:
        households, _ = simulate_household_carbon_tax(population, policy, year)
        paid, before, after = (
            np.asarray(households.column(name).to_numpy(), dtype=float)
            for name in ("carbon_tax", "income", "disposable_income")
        )
        tax += paid
        effect += after - before
    return tax, effect


def carbon_tax_sensitivity(
    population: pa.Table,
    policies: Sequence[CarbonTaxParameters],
    year: int,
    variants: Sequence[Variant],
    *,
    reference: Sequence[CarbonTaxParameters] = (),
    equipment: tuple[Mapping[str, np.ndarray], Mapping[str, np.ndarray]] = ({}, {}),
) -> list[VariantResult]:
    """Simulate one year of carbon taxes with the central inputs, then each variant.

    Several taxes add up, as in a run of a policy set. The effect is the difference with
    the taxes of ``reference``, computed with the same variant; by default, no carbon tax.
    ``equipment`` multiplies energy columns, under the policies then under the reference: it
    is how cars and heating systems bought over the years change what is taxed.
    """
    central = Variant(CENTRAL, "Inputs of the population, unchanged", "population file")
    weights = household_weights(population)
    income = population.column("income").combine_chunks()
    income_deciles = assign_income_deciles(income, weights)
    deciles = np.asarray(income_deciles)

    with_policies, with_reference = (scale_energy(population, factors) for factors in equipment)

    results = []
    for variant in (central, *variants):
        tax, effect = _simulate(
            _apply(with_policies, variant, policies, year, income_deciles), policies, year
        )
        _, effect_of_reference = _simulate(
            _apply(with_reference, variant, reference, year, income_deciles), reference, year
        )
        effect -= effect_of_reference

        def by_decile(amounts: np.ndarray) -> tuple[float, ...]:
            groups = [np.where(deciles == decile, weights, 0.0) for decile in range(1, 11)]
            return tuple(float(amounts @ g) / float(g.sum()) if g.sum() else 0.0 for g in groups)

        results.append(
            VariantResult(
                variant=variant,
                revenue=float(tax @ weights),
                mean_tax=float(np.average(tax, weights=weights)),
                mean_tax_by_decile=by_decile(tax),
                budget=-float(effect @ weights),
                mean_effect=float(np.average(effect, weights=weights)),
                mean_effect_by_decile=by_decile(effect),
            )
        )
    return results
