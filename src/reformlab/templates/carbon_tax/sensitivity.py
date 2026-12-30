# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""How far the result of a policy moves when a documented input changes.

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

from reformlab.data.emission_factors import KG_CO2_PER_UNIT
from reformlab.data.weights import household_tenths, household_weights, numbers
from reformlab.templates.carbon_tax.compute import (
    ENERGY_COLUMN_TO_FACTOR,
    simulate_household_carbon_tax,
    tax_by_row,
)
from reformlab.templates.schema import CarbonTaxParameters
from reformlab.text import Text, read_text, said

SENSITIVITY_FILE = "sensitivity.json"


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
        scale: Factor applied to some energy columns: one number, or ten, one per tenth
            of households from the poorest.
        price_response: Reaction by energy column, for a tax that differs from
            ``observed_rate``.
        observed_rate: Carbon tax rate already in the observed consumption, EUR/tCO2.
        vat: VAT rate added on top of the carbon tax in the consumer price.
        data: Another file of the same folder: the population made again with this change. For a
            population of tax households, whose weights must be computed again.
    """

    name: str
    label: Text
    source: Text
    scale: Mapping[str, float | Sequence[float]] = field(default_factory=dict)
    price_response: Mapping[str, PriceResponse] = field(default_factory=dict)
    observed_rate: float = 0.0
    vat: float = 0.0
    data: str = ""


@dataclass(frozen=True)
class VariantResult:
    """What households pay under one variant, all policies together, EUR per year."""

    variant: Variant
    revenue: float
    mean_tax: float
    mean_tax_by_decile: tuple[float, ...]
    # What the State gains compared with the reference: what households lose
    budget: float
    # Income with the policies minus income under the reference
    mean_effect: float
    mean_effect_by_decile: tuple[float, ...]


CENTRAL = Variant(
    "central",
    Text("Inputs of the population, unchanged", "Données de la population, sans changement"),
    Text("population file", "fichier de la population"),
)


def load_variants(path: Path) -> tuple[Variant, ...]:
    """Read the variants of a population from its ``sensitivity.json``.

    Raises:
        ValueError: If the file cannot be read, or if a variant has no source, no effect,
            or an unknown column. These files come with ReformLab: the message is in English only.
    """
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
        return tuple(_read_variants(entries))
    except (TypeError, AttributeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path.name} is not a list of variants: {said(exc)}") from exc


def _read_variants(entries: list[dict[str, Any]]) -> Iterator[Variant]:
    for entry in entries:
        responses = {
            column: PriceResponse(**response)
            for column, response in entry.pop("price_response", {}).items()
        }
        label, source = (read_text(entry.pop(name, None), name) for name in ("label", "source"))
        variant = Variant(label=label, source=source, price_response=responses, **entry)
        unknown = ({*variant.scale} | {*responses}) - set(ENERGY_COLUMN_TO_FACTOR)
        if unknown:
            raise ValueError(f"variant {variant.name!r} has unknown column(s) {sorted(unknown)}")
        if not variant.scale and not responses and not variant.data:
            raise ValueError(f"variant {variant.name!r} changes nothing")
        for column, factor in variant.scale.items():
            if np.shape(factor) not in ((), (10,)):
                raise ValueError(f"variant {variant.name!r} needs 1 or 10 factors for {column!r}")
            if not np.all(np.isfinite(factors := np.asarray(factor, float))) or factors.min() < 0:
                raise ValueError(f"variant {variant.name!r} has a negative factor for {column!r}")
        for column, response in responses.items():
            if not response.price > 0:
                raise ValueError(f"variant {variant.name!r} needs a price above 0 for {column!r}")
        yield variant


def _kg_per_unit(column: str) -> float:
    """Return the CO2 released by one unit of an energy column."""
    return KG_CO2_PER_UNIT[ENERGY_COLUMN_TO_FACTOR[column]]


def scale_energy(population: pa.Table, factors: Mapping[str, np.ndarray]) -> pa.Table:
    """Multiply the energy columns that a population has, by one number or one per row."""
    for column, factor in factors.items():
        if column in population.column_names:
            scaled = pa.array(numbers(population, column) * factor)
            population = population.set_column(population.schema.get_field_index(column), column, scaled)
    return population


def rate_paid(
    population: pa.Table,
    policies: Sequence[CarbonTaxParameters],
    year: int,
    deciles: np.ndarray,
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
    rates = np.zeros(population.num_rows)
    for policy in policies:
        rates += tax_by_row(one_tonne, policy, year, deciles)
    return rates


def _apply(
    population: pa.Table,
    variant: Variant,
    policies: Sequence[CarbonTaxParameters],
    year: int,
    deciles: np.ndarray,
) -> pa.Table:
    """Return the population with the energy use this variant implies under the policies."""
    factors = {}
    for column, factor in variant.scale.items():
        amounts = np.asarray(factor, float)
        factors[column] = amounts[deciles - 1] if amounts.ndim else amounts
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
    weights = household_weights(population)
    deciles = household_tenths(population)

    with_policies, with_reference = (scale_energy(population, factors) for factors in equipment)

    results = []
    for variant in (CENTRAL, *variants):
        tax, effect = _simulate(
            _apply(with_policies, variant, policies, year, deciles), policies, year
        )
        _, effect_of_reference = _simulate(
            _apply(with_reference, variant, reference, year, deciles), reference, year
        )
        results.append(outcome(variant, tax, effect - effect_of_reference, weights, deciles))
    return results


def outcome(
    variant: Variant, tax: np.ndarray, effect: np.ndarray, weights: np.ndarray, deciles: np.ndarray
) -> VariantResult:
    """Add up what each row pays, and what the policy changes for it."""

    def by_decile(amounts: np.ndarray) -> tuple[float, ...]:
        groups = [np.where(deciles == decile, weights, 0.0) for decile in range(1, 11)]
        return tuple(float(amounts @ g) / float(g.sum()) if g.sum() else 0.0 for g in groups)

    return VariantResult(
        variant=variant,
        revenue=float(tax @ weights),
        mean_tax=float(np.average(tax, weights=weights)),
        mean_tax_by_decile=by_decile(tax),
        budget=-float(effect @ weights),
        mean_effect=float(np.average(effect, weights=weights)),
        mean_effect_by_decile=by_decile(effect),
    )
