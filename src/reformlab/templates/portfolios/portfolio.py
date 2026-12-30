# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A policy set: several policies simulated together."""

from __future__ import annotations

from dataclasses import dataclass

from reformlab.templates.exceptions import PolicyError
from reformlab.templates.schema import PolicyConfig
from reformlab.text import Text, Written, in_both


@dataclass(frozen=True)
class PolicyPortfolio:
    """Policies simulated together, in this order. At least one."""

    name: Written
    policies: tuple[PolicyConfig, ...]
    description: Written = ""

    def __post_init__(self) -> None:
        if not self.policies:
            name = in_both(self.name)
            raise PolicyError(
                Text(f"Policy set '{name.en}' is empty", f"« {name.fr} » n'a aucune politique"),
                Text("There is nothing to simulate", "Il n'y a rien à simuler"),
                Text("Add at least one policy", "Ajoutez au moins une politique"),
                invalid_fields=("policies",),
            )

    @property
    def policy_count(self) -> int:
        return len(self.policies)
