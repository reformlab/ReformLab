# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""An aid for something that households buy, or for works at home: what a policy changes in a decision.

The decision says who chooses, between which options, and what each one costs today, with the aid that
already exists. The policy gives another value to some of these costs, or to a barrier. ``investment/``
computes what households then choose and what the aid costs. The effect is the difference with today.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from reformlab.templates.exceptions import PolicyError
from reformlab.templates.schema import PolicyParameters, PurchaseAidParameters
from reformlab.text import Text

STATE = "state"
PAYERS = {  # who pays an aid
    STATE: Text("the State", "l'État"),
    "energy_suppliers": Text("energy suppliers", "les fournisseurs d'énergie"),
}

# What a run says of each household, by payer: the aid that it receives in the year, in EUR, and how many
# aids, each with the policies then under today's law. It is not in its income: the choice costs much more.
AID_RECEIVED = {
    payer: tuple(f"{name}_{payer}{path}" for name in ("aid", "aided") for path in ("", "_by_law"))
    for payer in PAYERS
}


def changes_by_decision(policies: Iterable[PolicyParameters]) -> dict[str, dict[str, Any]]:
    """Return the new values that the policies give in each decision, all together.

    Raises:
        PolicyError: If two policies change the same value: none of them says which one holds.
    """
    changes: dict[str, dict[str, Any]] = {}
    for policy in policies:
        if isinstance(policy, PurchaseAidParameters):
            known = changes.setdefault(policy.decision, {})
            for name in policy.changes.keys() & known.keys():
                raise PolicyError(
                    Text(f"Two policies change '{name}'", f"Deux politiques changent « {name} »"),
                    Text(
                        f"Both give it a value in the decision '{policy.decision}'",
                        f"Toutes deux lui donnent une valeur dans la décision « {policy.decision} »",
                    ),
                    Text("Keep one of them", "N'en gardez qu'une"),
                    invalid_fields=("policies",),
                )
            known |= policy.changes
    return changes
