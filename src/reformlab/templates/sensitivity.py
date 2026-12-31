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
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from reformlab.data.emission_factors import KG_CO2_PER_UNIT
from reformlab.data.weights import WEIGHT_COLUMN, household_tenths, household_weights, numbers
from reformlab.templates.carbon_tax.compute import ENERGY_COLUMN_TO_FACTOR, tax_by_row
from reformlab.templates.energy_voucher import ENTITLED
from reformlab.templates.household_policies import POLICIES, payment_keys
from reformlab.templates.schema import CarbonTaxParameters, PolicyParameters
from reformlab.text import Text, in_both, read_text, read_written, said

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
        data: Another file of the same folder: the population made again with this change, or only the
            columns that it changes. For an input that changes the incomes or the weights, so who pays
            the income tax or is entitled to the energy voucher. It does not change the energy.
        policies: The policies of the run, when one of them gives another value to its own assumption.
    """

    name: str
    label: Text
    source: Text
    scale: Mapping[str, float | Sequence[float]] = field(default_factory=dict)
    price_response: Mapping[str, PriceResponse] = field(default_factory=dict)
    observed_rate: float = 0.0
    vat: float = 0.0
    data: str = ""
    policies: Sequence[PolicyParameters] = ()


@dataclass(frozen=True)
class VariantResult:
    """What households pay under one variant, all policies together, EUR per year."""

    variant: Variant
    collected: Mapping[str, float]  # from households, by type of policy
    mean_tax: float
    mean_tax_by_decile: tuple[float, ...]
    # What the State gains compared with the reference: what households lose
    budget: float
    # Income with the policies minus income under the reference
    mean_effect: float
    mean_effect_by_decile: tuple[float, ...]
    paid: Mapping[str, float] = field(default_factory=dict)  # to households, by ``payment_keys``
    entitled_households: float | None = None  # to the energy voucher, None without one

    @property
    def revenue(self) -> float:
        """What households pay for all policies together."""
        return sum(self.collected.values())

    def with_change(self, before: VariantResult, after: VariantResult) -> VariantResult:
        """Return this result with what a variant changes in some policies, computed apart: before, after."""

        def by_decile(name: str) -> tuple[float, ...]:
            each = zip(*(getattr(one, name) for one in (self, before, after)), strict=True)
            return tuple(own + new - old for own, old, new in each)

        return replace(
            self,
            variant=after.variant,
            collected={**self.collected, **after.collected},
            mean_tax=self.mean_tax + after.mean_tax - before.mean_tax,
            mean_tax_by_decile=by_decile("mean_tax_by_decile"),
            budget=self.budget + after.budget - before.budget,
            mean_effect=self.mean_effect + after.mean_effect - before.mean_effect,
            mean_effect_by_decile=by_decile("mean_effect_by_decile"),
            paid={**self.paid, **after.paid},
            entitled_households=after.entitled_households,
        )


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
            column: PriceResponse(**response) for column, response in entry.pop("price_response", {}).items()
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


def made_again(population: pa.Table, path: Path) -> pa.Table:
    """Return the population of a variant, from its file.

    A file without weights holds only the columns that change, for the same rows in the same order.
    """
    changed = pq.read_table(path)
    if WEIGHT_COLUMN in changed.column_names:
        return changed
    for name in changed.column_names:
        population = population.set_column(population.schema.get_field_index(name), name, changed[name])
    return population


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
    policies: Sequence[PolicyParameters],
    year: int,
    deciles: np.ndarray,
) -> pa.Table:
    """Return the population with the energy use this variant implies under the policies."""
    taxes = [policy for policy in policies if isinstance(policy, CarbonTaxParameters)]
    factors = {}
    for column, factor in variant.scale.items():
        amounts = np.asarray(factor, float)
        factors[column] = amounts[deciles - 1] if amounts.ndim else amounts
    for column, response in variant.price_response.items():
        kg = _kg_per_unit(column)
        rate = rate_paid(population, taxes, year, deciles, column)
        added_tax = (rate - variant.observed_rate) * kg / 1000 * (1 + variant.vat)
        reaction = (1 + added_tax / response.price) ** response.elasticity
        factors[column] = factors.get(column, np.asarray(1.0)) * reaction

    return scale_energy(population, factors)


@dataclass(frozen=True)
class _Amounts:
    """What policies do to each row in a year: what it pays, what it receives, the change in its income."""

    taxes: Mapping[str, np.ndarray]  # by type of policy
    given: Mapping[str, np.ndarray]  # by ``payment_keys``
    effect: np.ndarray
    entitled: np.ndarray | None  # to an energy voucher


def _simulate(population: pa.Table, policies: Sequence[PolicyParameters], year: int) -> _Amounts:
    effect = np.zeros(population.num_rows)
    taxes: dict[str, np.ndarray] = {}
    given: dict[str, np.ndarray] = {}
    entitled = None
    keys = payment_keys([policy.policy_type for policy in policies])
    for policy, key in zip(policies, keys, strict=True):
        about = POLICIES[policy.policy_type]
        if about.formula is None:
            raise ValueError(f"{about.name} is not computed on a table of households")
        households, _ = about.formula(population, policy, year)
        effect += numbers(households, "disposable_income") - numbers(households, "income")
        if about.collects in households.column_names:
            type_ = policy.policy_type
            taxes[type_] = taxes.get(type_, 0.0) + numbers(households, about.collects)
        if about.gives and about.gives.column in households.column_names:
            given[key] = given.get(key, 0.0) + numbers(households, about.gives.column)
        if ENTITLED in households.column_names:
            entitled = numbers(households, ENTITLED)
    return _Amounts(taxes, given, effect, entitled)


def concerning(variants: Sequence[Variant], policies: Sequence[PolicyParameters]) -> tuple[Variant, ...]:
    """Keep the variants that change the results of one of the policies, such as the energy for a tax.

    Then come the other values that the policies themselves give to their assumptions.
    """
    inputs = {
        name
        for policy in policies
        for name in POLICIES[policy.policy_type].depends_on
        if policy.reads(name)
    }
    kept = [variant for variant in variants if ("incomes" if variant.data else "energy") in inputs]
    for i, policy in enumerate(policies):
        for said_of, changed in policy.with_variants:
            label, source = (in_both(read_written(said_of[name], name)) for name in ("label", "source"))
            others = (*policies[:i], changed, *policies[i + 1 :])
            kept.append(Variant(said_of["name"], label, source, policies=others))
    return tuple(kept)


def household_sensitivity(
    population: pa.Table,
    policies: Sequence[PolicyParameters],
    years: Sequence[int],
    variants: Sequence[Variant],
    *,
    reference: Sequence[PolicyParameters] = (),
    equipment: tuple[Mapping[str, np.ndarray], Mapping[str, np.ndarray]] = ({}, {}),
    made_again: Mapping[str, pa.Table] | None = None,
) -> dict[int, list[VariantResult]]:
    """Simulate each year of the policies with the central inputs, then each variant.

    Several policies add up, as in a run of a policy set. The effect is the difference with
    the policies of ``reference``, computed with the same variant; by default, none.
    ``equipment`` multiplies energy columns, under the policies then under the reference: it
    is how cars and heating systems bought over the years change what is taxed. ``made_again``
    holds the populations that the variants name in ``data``.
    """
    results: dict[int, list[VariantResult]] = {year: [] for year in years}
    for variant in (CENTRAL, *variants):
        table = (made_again or {})[variant.data] if variant.data else population
        deciles, weights = household_tenths(table), household_weights(table)
        sides = []
        for given, factors in zip((variant.policies or policies, reference), equipment, strict=True):
            equipped = scale_energy(table, factors)
            # A year only chooses the rates: two years with the same ones have the same results
            years_of: dict[tuple[float | None, ...], list[int]] = {}
            for year in years:
                years_of.setdefault(tuple(one.of_year(year) for one in given), []).append(year)
            side = {}
            for first, *others in years_of.values():
                side[first] = _simulate(_apply(equipped, variant, given, first, deciles), given, first)
                side.update(dict.fromkeys(others, side[first]))
            sides.append(side)
        for year in years:
            after, before = (side[year] for side in sides)
            effect = after.effect - before.effect
            results[year].append(
                outcome(variant, after.taxes, effect, weights, deciles, after.entitled, after.given)
            )
    return results


def outcome(
    variant: Variant,
    taxes: Mapping[str, np.ndarray],
    effect: np.ndarray,
    weights: np.ndarray,
    deciles: np.ndarray,
    entitled: np.ndarray | None = None,
    given: Mapping[str, np.ndarray] | None = None,
) -> VariantResult:
    """Add up what each row pays and receives, what the policy changes for it, and who has a voucher."""
    tax = sum(taxes.values(), np.zeros(len(effect)))
    households = np.bincount(deciles, weights, 11)[1:]

    def by_decile(amounts: np.ndarray) -> tuple[float, ...]:
        totals = np.bincount(deciles, amounts * weights, 11)[1:]
        return tuple((totals / np.where(households > 0, households, 1)).tolist())

    return VariantResult(
        variant=variant,
        collected={type_: float(amounts @ weights) for type_, amounts in taxes.items()},
        mean_tax=float(np.average(tax, weights=weights)),
        mean_tax_by_decile=by_decile(tax),
        budget=-float(effect @ weights),
        mean_effect=float(np.average(effect, weights=weights)),
        mean_effect_by_decile=by_decile(effect),
        paid={type_: float(amounts @ weights) for type_, amounts in (given or {}).items()},
        entitled_households=None if entitled is None else float(entitled @ weights),
    )
