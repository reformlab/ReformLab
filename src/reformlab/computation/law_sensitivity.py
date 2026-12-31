# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""How far the result of a reform of a law moves when the population is made with another assumption."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pyarrow as pa

from reformlab.computation.types import PopulationData
from reformlab.data.weights import household_tenths, household_weights, numbers
from reformlab.templates.current_law import CURRENT_LAW_INCOME
from reformlab.templates.household_policies import POLICIES
from reformlab.templates.sensitivity import CENTRAL, Variant, VariantResult, made_again, outcome

if TYPE_CHECKING:
    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.templates.schema import PolicyConfig


def reform_sensitivity(
    adapter: ComputationAdapter,
    population: pa.Table,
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
    means = pa.table({name: numbers(of_run, name) / households for name in of_run.column_names})
    results = [_outcome(CENTRAL, policy, means, households, numbers(of_run, "decile").astype(int))]
    for variant in variants:
        table = made_again(population, folder / variant.data)
        result = adapter.compute(PopulationData.from_table(table), policy, year).output_fields
        weights, tenths = household_weights(table), household_tenths(table)
        results.append(_outcome(variant, policy, result, weights, tenths))
    return results


def _outcome(
    variant: Variant, policy: PolicyConfig, results: pa.Table, weights: np.ndarray, tenths: np.ndarray
) -> VariantResult:
    type_ = policy.policy.policy_type
    about = POLICIES[type_]
    gain = numbers(results, "disposable_income") - numbers(results, CURRENT_LAW_INCOME)
    tax = numbers(results, about.collects) if about.collects else np.zeros(len(gain))
    given = {type_: numbers(results, about.gives.column)} if about.gives else {}
    return outcome(variant, tax, gain, weights, tenths, given=given)
