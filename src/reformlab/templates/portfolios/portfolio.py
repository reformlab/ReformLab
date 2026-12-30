# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A policy set: several policies simulated together."""

from __future__ import annotations

from dataclasses import dataclass

from reformlab.templates.exceptions import PolicyError
from reformlab.templates.schema import CustomPolicyType, PolicyParameters, PolicyType, infer_policy_type


@dataclass(frozen=True)
class PolicyConfig:
    """One policy of a set. Its type comes from the class of its parameters when it is left out."""

    policy: PolicyParameters
    policy_type: PolicyType | CustomPolicyType | None = None
    name: str = ""

    def __post_init__(self) -> None:
        inferred = infer_policy_type(self.policy)
        if self.policy_type is None:
            object.__setattr__(self, "policy_type", inferred)
        elif self.policy_type != inferred:
            raise PolicyError(
                summary=f"The type of policy '{self.name}' is wrong",
                reason=f"it is given as {self.policy_type.value}, with the parameters of a {inferred.value}",
                fix="Leave the type out, or correct it",
                invalid_fields=("policy_type",),
            )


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
