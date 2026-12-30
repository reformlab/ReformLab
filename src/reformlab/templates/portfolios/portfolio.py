# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A policy set: several policies simulated together."""

from __future__ import annotations

from dataclasses import dataclass

from reformlab.templates.exceptions import PolicyError
from reformlab.templates.schema import PolicyConfig, TaxBenefitParameters


@dataclass(frozen=True)
class PolicyPortfolio:
    """Policies simulated together, in this order. At least one, and a reform of the income tax alone."""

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
        types = [config.policy.policy_type for config in self.policies]
        if len(types) > 1 and TaxBenefitParameters.policy_type in types:
            raise PolicyError(
                summary="A reform of the income tax is simulated alone",
                reason="A policy set adds up what each policy changes, and two changes of the same tax act "
                "on each other: their effects do not add up",
                fix="Put all the changes of the income tax in one reform, and take the other policies out",
                invalid_fields=("policies",),
            )

    @property
    def policy_count(self) -> int:
        return len(self.policies)
