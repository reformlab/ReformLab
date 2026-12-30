# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""How far the result of an income tax reform moves when the population is made with another assumption."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from reformlab.computation.types import PopulationData
from reformlab.data.weights import household_tenths, household_weights, numbers
from reformlab.population.table import read_table
from reformlab.templates.carbon_tax.current_law import CURRENT_LAW_INCOME
from reformlab.templates.carbon_tax.sensitivity import CENTRAL, Variant, VariantResult, outcome

if TYPE_CHECKING:
    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.templates.schema import PolicyConfig


def tax_reform_sensitivity(
    adapter: ComputationAdapter,
    data_path: Path,
    policy: PolicyConfig,
    year: int,
    variants: Sequence[Variant],
) -> list[VariantResult]:
    """Simulate the reform on the population, then on each file that a variant names beside it."""
    results = []
    for variant in (replace(CENTRAL, data=data_path.name), *variants):
        households = read_table(data_path.parent / variant.data).households
        result = adapter.compute(PopulationData.from_table(households), policy, year).output_fields
        gain = numbers(result, "disposable_income") - numbers(result, CURRENT_LAW_INCOME)
        weights, tenths = household_weights(households), household_tenths(households)
        results.append(outcome(variant, numbers(result, "income_tax"), gain, weights, tenths))
    return results
