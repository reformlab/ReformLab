# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The steps that compute one policy, or several together."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import TYPE_CHECKING, Any

import pyarrow as pa
import pyarrow.compute as pc

from reformlab.computation.types import ComputationResult
from reformlab.data.weights import WEIGHT_COLUMN
from reformlab.templates.schema import PolicyConfig

if TYPE_CHECKING:
    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.computation.types import PopulationData
    from reformlab.orchestrator.runner import Step, YearState
    from reformlab.templates.portfolios.portfolio import PolicyPortfolio

# Where the result of the year is, in ``YearState.data``.
COMPUTATION_RESULT_KEY = "computation_result"

# They describe the household, not the policy: every result has the same ones.
_HOUSEHOLD_COLUMNS = ("household_id", "year", "income", WEIGHT_COLUMN)


def policy_step(adapter: ComputationAdapter, population: PopulationData, policy: PolicyConfig) -> Step:
    """Return the step that computes one policy."""

    def computation(year: int, state: YearState) -> YearState:
        result = adapter.compute(population=population, policy=policy, period=year)
        return replace(state, data={**state.data, COMPUTATION_RESULT_KEY: result})

    return computation


def policy_set_step(
    adapter: ComputationAdapter, population: PopulationData, policy_set: PolicyPortfolio
) -> Step:
    """Return the step that computes each policy alone, then adds up their effects on income."""
    types = [config.policy.policy_type for config in policy_set.policies]
    policies = [
        PolicyConfig(policy=config.policy, name=config.name or type_)
        for config, type_ in zip(policy_set.policies, types, strict=True)
    ]

    def computation(year: int, state: YearState) -> YearState:
        results = [adapter.compute(population=population, policy=policy, period=year) for policy in policies]
        assumptions: dict[str, Any] = {}
        for result in results:
            assumptions |= result.metadata.get("assumptions") or {}
        together = ComputationResult(
            output_fields=add_up([result.output_fields for result in results], types),
            adapter_version=results[0].adapter_version,
            period=year,
            metadata={"assumptions": assumptions},
        )
        return replace(state, data={**state.data, COMPUTATION_RESULT_KEY: together})

    return computation


def starts_of_columns(types: Sequence[str]) -> list[str]:
    """Return what ``add_up`` writes before the columns of each policy of a set."""
    return [
        f"{type_}_{rank}_" if types.count(type_) > 1 else f"{type_}_" if rank else ""
        for rank, type_ in enumerate(types)
    ]


def add_up(tables: Sequence[pa.Table], types: Sequence[str]) -> pa.Table:
    """Put the results of several policies on the same households in one table.

    The columns of the first policy keep their names; those of the others start with their type,
    as in ``carbon_tax_redistribution``. The columns of a type that is there twice start with
    its rank too, as in ``carbon_tax_1_carbon_tax``. ``disposable_income`` is the income plus what
    every policy gives, minus what it takes; the one of each policy alone also starts with its type.
    """
    first = tables[0]
    several = len(tables) > 1 and all(
        {"income", "disposable_income"} <= set(table.column_names) for table in tables
    )
    columns: dict[str, pa.ChunkedArray] = {}
    effects = []
    for table, type_, prefix in zip(tables, types, starts_of_columns(types), strict=True):
        numbered = types.count(type_) > 1
        for name in table.column_names:
            values = table[name]
            if name in _HOUSEHOLD_COLUMNS:
                if not columns.setdefault(name, values).equals(values):
                    raise ValueError(f"policies {types[0]} and {type_} do not have the same '{name}'")
            elif several and name == "disposable_income":
                columns[f"{prefix or f'{type_}_'}{name}"] = values
                effects.append(pc.subtract(values, table["income"]))
            else:
                columns[name if name.startswith(type_) and not numbered else f"{prefix}{name}"] = values
    if several:
        total = first["income"]
        for effect in effects:
            total = pc.add(total, effect)
        columns["disposable_income"] = total
    return pa.table(columns)
