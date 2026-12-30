# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""An engine for the tests and the guides: it returns the table it was given."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pyarrow as pa

from reformlab.computation.types import ComputationResult, PopulationData
from reformlab.templates.schema import PolicyConfig

ComputeFn = Callable[[PopulationData, PolicyConfig, int], pa.Table]


class MockAdapter:
    """Return ``default_output``, or what ``compute_fn`` answers. ``call_log`` keeps every call."""

    def __init__(
        self,
        *,
        version_string: str = "mock-1.0.0",
        default_output: pa.Table | None = None,
        default_metadata: dict[str, Any] | None = None,
        compute_fn: ComputeFn | None = None,
    ) -> None:
        self._version = version_string
        self._default_output = default_output or pa.table(
            {
                "household_id": [1],
                "income": [50000.0],
                "disposable_income": [45000.0],
                "carbon_tax": [100.0],
            }
        )
        self._default_metadata = default_metadata or {}
        self._compute_fn = compute_fn
        self.call_log: list[dict[str, Any]] = []

    def version(self) -> str:
        return self._version

    def compute(self, population: PopulationData, policy: PolicyConfig, period: int) -> ComputationResult:
        self.call_log.append(
            {
                "population_row_count": population.row_count,
                "policy_name": str(policy.name),
                "period": period,
            }
        )
        output = self._compute_fn(population, policy, period) if self._compute_fn else self._default_output
        return ComputationResult(
            output_fields=output,
            adapter_version=self._version,
            period=period,
            metadata={**self._default_metadata, "source": "mock"},
        )
