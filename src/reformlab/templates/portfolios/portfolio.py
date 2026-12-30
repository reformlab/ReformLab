# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A policy set: several policies simulated together."""

from __future__ import annotations

from dataclasses import dataclass

from reformlab.templates.exceptions import PolicyError
from reformlab.templates.schema import PolicyConfig, TaxBenefitParameters
from reformlab.text import Text, Written, in_both


@dataclass(frozen=True)
class PolicyPortfolio:
    """Policies simulated together, in this order. At least one, and a reform of the income tax alone."""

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
        types = [config.policy.policy_type for config in self.policies]
        if len(types) > 1 and TaxBenefitParameters.policy_type in types:
            raise PolicyError(
                Text(
                    "A reform of the income tax is simulated alone",
                    "Une réforme de l'impôt sur le revenu se simule seule",
                ),
                Text(
                    "A policy set adds up what each policy changes, and two changes of the same tax act on "
                    "each other: their effects do not add up",
                    "Des politiques simulées ensemble additionnent leurs effets. Or deux changements du même "
                    "impôt jouent l'un sur l'autre : leurs effets ne s'additionnent pas",
                ),
                Text(
                    "Put all the changes of the income tax in one reform, and take the other policies out",
                    "Réunissez tous les changements de l'impôt sur le revenu dans une seule réforme, et "
                    "retirez les autres politiques",
                ),
                invalid_fields=("policies",),
            )

    @property
    def policy_count(self) -> int:
        return len(self.policies)
