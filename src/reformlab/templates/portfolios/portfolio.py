# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A policy set: several policies simulated together."""

from __future__ import annotations

from dataclasses import dataclass

from reformlab.templates.exceptions import PolicyError
from reformlab.templates.schema import EnergyVoucherParameters, PolicyConfig, TaxBenefitParameters
from reformlab.text import Refusal, Text


@dataclass(frozen=True)
class PolicyPortfolio:
    """Policies simulated together, in this order: at least one, and only those whose amounts add up."""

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
        if types.count(EnergyVoucherParameters.policy_type) > 1:
            raise Refusal(
                Text("A policy set holds one energy voucher", "Un ensemble ne contient qu'un chèque énergie"),
                Text(
                    "Each one is the whole scale of the voucher: together, they would pay it twice",
                    "Chacun est le barème complet du chèque : ensemble, ils le verseraient deux fois",
                ),
                Text(
                    "Keep one, and change its amounts and its ceilings",
                    "Gardez-en un, et changez ses montants et ses plafonds",
                ),
            )
        if len(types) > 1 and TaxBenefitParameters.policy_type in types:
            raise Refusal(
                Text(
                    "A reform of the income tax is simulated alone",
                    "Une réforme de l'impôt sur le revenu se simule seule",
                ),
                Text(
                    "It is computed on tax households, and the other policies on homes: two different "
                    "populations, whose results do not add up. And two changes of the same tax act on each "
                    "other",
                    "Elle se calcule sur des foyers fiscaux, et les autres politiques sur des logements : "
                    "deux populations différentes, dont les résultats ne s'additionnent pas. Et deux "
                    "changements du même impôt agissent l'un sur l'autre",
                ),
                Text(
                    "Put all the changes of the income tax in one reform, and simulate the other policies in "
                    "another run",
                    "Mettez tous les changements de l'impôt dans une seule réforme, et simulez les autres "
                    "politiques à part",
                ),
            )

    @property
    def policy_count(self) -> int:
        return len(self.policies)
