# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A policy set: several policies simulated together."""

from __future__ import annotations

from dataclasses import dataclass

from reformlab.templates.exceptions import PolicyError
from reformlab.templates.schema import PolicyConfig


@dataclass(frozen=True)
class PolicyPortfolio:
    """Policies simulated together, in this order. At least one."""

    name: str
    policies: tuple[PolicyConfig, ...]
    description: str = ""

    def __post_init__(self) -> None:
        if not self.policies:
            raise PolicyError(
                summary=f"Policy set '{self.name}' is empty",
                reason="there is nothing to simulate",
                fix="Add at least one policy",
                invalid_fields=("policies",),
            )

    @property
    def policy_count(self) -> int:
        return len(self.policies)
