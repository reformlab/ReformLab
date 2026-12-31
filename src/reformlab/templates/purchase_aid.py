# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""An aid or a tax on what households buy, or on works at home: what a policy changes in a decision.

The decision says who chooses, between which options, and what each one costs today, with the aid and the
tax that already exist. The policy gives another value to some of these costs or to a barrier, or adds an aid
or a tax to an option. ``investment/`` computes what households then choose, what the aid costs and what the
tax brings. The effect is the difference with today.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from reformlab.templates.exceptions import PolicyError
from reformlab.templates.schema import PolicyParameters, PurchaseAidParameters
from reformlab.templates.transfer import LAW
from reformlab.text import Text

STATE = "state"
PAYERS = {  # who pays an aid
    STATE: Text("the State", "l'État"),
    "energy_suppliers": Text("energy suppliers", "les fournisseurs d'énergie"),
}
# The tax on an option is counted as the aids are, one more payer: the State receives what the buyers pay
BUYERS = "buyers"
WHO_PAYS = PAYERS | {BUYERS: Text("the buyers, as a tax", "les acheteurs, par une taxe")}

# What a run says of each household, by payer: the aid that it receives in the year, in EUR, and how many
# aids, each with the policies then under today's law. It is not in its income: the choice costs much more.
# For the tax, what it pays, then what the law gives it: below 0, as for the other taxes.
AID_RECEIVED = {
    payer: tuple(f"{name}_{payer}{path}" for name in ("aid", "aided") for path in ("", "_by_law"))
    for payer in PAYERS
} | {BUYERS: ("purchase_tax", f"{LAW}purchase_tax", "taxed", "taxed_by_law")}


def adds_to_an_option(name: str) -> bool:
    """Say whether a change adds an aid or a tax to an option, such as "electric.aid"."""
    return name.endswith((".aid", ".tax"))


def rules_added(given: Any) -> list[Mapping[str, Any]]:
    """Return what a policy adds to an option as a list of rules, each with its ``amount`` and maybe ``who``.

    One amount for all can be written alone, and a list of ten amounts is one for each tenth of households.
    """
    several = given if isinstance(given, list) else [given]
    if all(isinstance(rule, Mapping) and "amount" in rule for rule in several):
        return several
    return [{"amount": given}]


def changes_by_decision(policies: Iterable[PolicyParameters]) -> dict[str, dict[str, Any]]:
    """Return what the policies change in each decision. What they add to the same option adds up.

    Raises:
        PolicyError: If two policies change the same value: none of them says which one holds.
    """
    changes: dict[str, dict[str, Any]] = {}
    for policy in policies:
        if not isinstance(policy, PurchaseAidParameters):
            continue
        known = changes.setdefault(policy.decision, {})
        for name, new in policy.changes.items():
            if adds_to_an_option(name):
                known[name] = [*known.get(name, []), *rules_added(new)]
            elif name not in known:
                known[name] = new
            else:
                raise PolicyError(
                    Text(f"Two policies change '{name}'", f"Deux politiques changent « {name} »"),
                    Text(
                        f"Both give it a value in the decision '{policy.decision}'",
                        f"Toutes deux lui donnent une valeur dans la décision « {policy.decision} »",
                    ),
                    Text("Keep one of them", "N'en gardez qu'une"),
                    invalid_fields=("policies",),
                )
    return changes
