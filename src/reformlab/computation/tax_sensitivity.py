# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""How far the result of an income tax reform moves when the population is made with another assumption."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pyarrow as pa

from reformlab.computation.types import PopulationData
from reformlab.data.weights import household_tenths, household_weights, numbers
from reformlab.population.table import read_table
from reformlab.templates.current_law import CURRENT_LAW_INCOME
from reformlab.templates.sensitivity import CENTRAL, Variant, VariantResult, outcome

if TYPE_CHECKING:
    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.templates.schema import PolicyConfig


def tax_reform_sensitivity(
    adapter: ComputationAdapter,
    folder: Path,
    policy: PolicyConfig,
    year: int,
    variants: Sequence[Variant],
    of_run: pa.Table,
) -> list[VariantResult]:
    """Simulate the reform on each file that a variant names in the folder of the population.

    ``of_run`` holds the results of the run itself, added up by tenth.
    """
    households = numbers(of_run, "households")
    results = [
        outcome(
            CENTRAL,
            {policy.policy.policy_type: numbers(of_run, "income_tax") / households},
            _gain(of_run) / households,
            households,
            numbers(of_run, "decile").astype(int),
        )
    ]
    for variant in variants:
        table = read_table(folder / variant.data).households
        result = adapter.compute(PopulationData.from_table(table), policy, year).output_fields
        weights, tenths = household_weights(table), household_tenths(table)
        taxes = {policy.policy.policy_type: numbers(result, "income_tax")}
        results.append(outcome(variant, taxes, _gain(result), weights, tenths))
    return results


def _gain(results: pa.Table) -> np.ndarray:
    gain: np.ndarray = numbers(results, "disposable_income") - numbers(results, CURRENT_LAW_INCOME)
    return gain
