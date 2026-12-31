# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A policy set: several policies simulated together."""

from __future__ import annotations

from dataclasses import dataclass

from reformlab.templates.exceptions import PolicyError
from reformlab.templates.purchase_aid import changes_by_decision
from reformlab.templates.schema import EnergyVoucherParameters, LawReform, PolicyConfig
from reformlab.text import Text, Written, in_both


@dataclass(frozen=True)
class PolicyPortfolio:
    """Policies simulated together, in this order: at least one, and only those whose amounts add up."""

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
        if types.count(EnergyVoucherParameters.policy_type) > 1:
            raise PolicyError(
                Text("A policy set holds one energy voucher", "Un ensemble ne contient qu'un chèque énergie"),
                Text(
                    "Each one is the whole scale of the voucher: together, they would pay it twice",
                    "Chacun est le barème complet du chèque : ensemble, ils le verseraient deux fois",
                ),
                Text(
                    "Keep one, and change its amounts and its ceilings",
                    "Gardez-en un, et changez ses montants et ses plafonds",
                ),
                invalid_fields=("policies",),
            )
        changes_by_decision([config.policy for config in self.policies])  # refuses two for the same value
        reforms = [config.policy for config in self.policies if isinstance(config.policy, LawReform)]
        if len(types) > 1 and reforms:
            reform = reforms[0].reform
            raise PolicyError(
                Text(f"{reform.en} is simulated alone", f"{reform.fr} se simule seule"),
                Text(
                    "It is computed on tax households, or on families with children for their benefits, and "
                    "the other policies on households: the effects on two different populations do not add "
                    "up. And two changes of the same law act on each other",
                    "Elle se calcule sur des foyers fiscaux, ou sur des familles avec enfants pour leurs "
                    "prestations, et les autres politiques sur des ménages : les effets sur deux populations "
                    "différentes ne s'additionnent pas. Et deux changements de la même loi jouent l'un sur "
                    "l'autre",
                ),
                Text(
                    "Put all the changes of this law in one reform, and simulate the other policies without "
                    "it",
                    "Réunissez tous les changements de cette loi dans une seule réforme, et simulez les "
                    "autres politiques sans elle",
                ),
                invalid_fields=("policies",),
            )

    @property
    def policy_count(self) -> int:
        return len(self.policies)
