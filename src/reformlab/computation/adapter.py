# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What the yearly simulation asks from an engine, so that another one can replace OpenFisca."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from reformlab.computation.types import ComputationResult, PopulationData
from reformlab.templates.schema import PolicyConfig


@runtime_checkable
class ComputationAdapter(Protocol):
    """Any class with these two methods is an engine: there is nothing to inherit from."""

    def compute(self, population: PopulationData, policy: PolicyConfig, period: int) -> ComputationResult:
        """Compute the effect of the policy on the population during this year."""
        ...

    def version(self) -> str:
        """Return the version of the engine, for the manifest."""
        ...
