# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What ReformLab knows of each type of policy: one record per type, read by all that follows a policy.

To add one: its parameters in ``schema.py``, its record here, and a first example in ``packs/``. The
comparison with the law, the revenue and the spending of the State, the ranges and the refusals follow.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Literal

import pyarrow as pa

from reformlab.templates.carbon_tax import simulate_household_carbon_tax
from reformlab.templates.current_law import (
    CURRENT_LAW_ASSUMPTION,
    CURRENT_LAW_SOURCE,
    current_law,
    given_by_law,
    voucher_in_force,
)
from reformlab.templates.energy_voucher import LAW_SOURCE, LAW_YEARS, simulate_energy_voucher
from reformlab.templates.purchase_aid import AID_RECEIVED, STATE
from reformlab.templates.schema import PolicyParameters
from reformlab.text import Text

# From the households, the policy and the year: their results, with ``income`` and ``disposable_income``,
# and the assumptions behind them for the manifest
Formula = Callable[[pa.Table, Any, int], tuple[pa.Table, dict[str, Any]]]


@dataclass(frozen=True)
class Law:
    """What a policy is compared with: the same type of policy, with the values in force.

    ``name`` goes after "today's law:". ``in_force`` gives the values for some years. ``assumption`` is what
    the manifest says of them.
    """

    name: Text
    in_force: Callable[[Iterable[int]], PolicyParameters]
    source: Text
    assumption: Text


@dataclass(frozen=True)
class Payment:
    """What a policy pays to households: a column of its results, and its name in a list of amounts."""

    column: str
    name: Text


@dataclass(frozen=True)
class HouseholdPolicy:
    """A type of policy.

    ``name`` has no article and no capital: sentences are composed from it.
    ``formula`` and ``law`` go together. Without them, the policy is computed elsewhere, with the law it is
    compared with: by OpenFisca for the income tax and family benefits, or from what households choose.
    ``replaces`` then names this law, and ``by_law`` is the column of what it gives, when it is not the usual
    one.
    ``collects`` is the column of the results that the State receives, ``gives`` what it pays.
    ``depends_on`` says which inputs of a ``sensitivity.json`` change its results: the energy that households
    use, or their incomes.
    """

    name: Text
    formula: Formula | None = None
    law: Law | None = None
    collects: str = ""
    gives: Payment | None = None
    replaces: Text | None = None
    by_law: str = ""
    depends_on: tuple[Literal["energy", "incomes"], ...] = ()

    def __post_init__(self) -> None:
        if (self.formula is None) != (self.law is None):
            raise ValueError(f"{self.name}: without a law, its effect would be compared with nothing")


POLICIES: dict[str, HouseholdPolicy] = {
    "carbon_tax": HouseholdPolicy(
        Text("carbon tax", "taxe carbone"),
        simulate_household_carbon_tax,
        Law(
            Text("the carbon tax already in fuel prices", "la taxe carbone déjà comprise dans les prix"),
            current_law,
            CURRENT_LAW_SOURCE,
            CURRENT_LAW_ASSUMPTION,
        ),
        collects="carbon_tax",
        gives=Payment(
            "redistribution",
            Text("Carbon tax given back to households", "Taxe carbone rendue aux ménages"),
        ),
        depends_on=("energy",),
    ),
    "energy_voucher": HouseholdPolicy(
        Text("energy voucher", "chèque énergie"),
        simulate_energy_voucher,
        Law(
            Text("the energy voucher of 2025", "le chèque énergie de 2025"),
            voucher_in_force,
            Text.same(LAW_SOURCE),
            LAW_YEARS,
        ),
        gives=Payment("energy_voucher", Text("Cost of the vouchers", "Coût des chèques")),
        depends_on=("incomes",),
    ),
    "purchase_aid": HouseholdPolicy(
        Text("aid for a purchase", "aide à l'achat"),
        gives=Payment(
            AID_RECEIVED[STATE][0], Text("Cost of the aid for purchases", "Coût des aides à l'achat")
        ),
        replaces=Text("the aid for purchases in force", "les aides à l'achat en vigueur"),
        by_law=AID_RECEIVED[STATE][1],
    ),
    "tax_benefit": HouseholdPolicy(
        Text("income tax", "impôt sur le revenu"),
        collects="income_tax",
        replaces=Text("the income tax before the reform", "l'impôt sur le revenu d'avant la réforme"),
    ),
    "family_benefits": HouseholdPolicy(
        Text("family benefits", "prestations familiales"),
        gives=Payment("family_benefits", Text("Family benefits paid", "Prestations familiales versées")),
        replaces=Text(
            "the family benefits before the reform", "les prestations familiales d'avant la réforme"
        ),
    ),
}


def state_columns(names: Iterable[str]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Return the columns of a table of results that the State receives, then those that it pays, by type.

    In a set of policies, ``add_up`` writes the type of the policy before the name of a column, and its rank
    when the set has two policies of the type.
    """
    names = [*names]
    received: dict[str, list[str]] = {}
    paid: dict[str, list[str]] = {}
    for type_, about in POLICIES.items():
        for column, found in ((about.collects, received), (about.gives and about.gives.column, paid)):
            pattern = rf"({type_}_(\d+_)?)?{column}"
            if columns := [name for name in names if column and re.fullmatch(pattern, name)]:
                found[type_] = columns
    return received, paid


def name_payments(types: Iterable[str]) -> list[dict[str, Any]]:
    """Say what these types of policy pay to households: the column of the answers, and its name."""
    return [
        {"column": f"paid_{type_}", "name": gives.name} for type_ in types if (gives := POLICIES[type_].gives)
    ]


def columns_by_law(names: Iterable[str]) -> dict[str, str]:
    """Return the columns of a table of results that say what each law in force gives, by type of policy."""
    names = [*names]
    columns = {type_: about.by_law or given_by_law(type_) for type_, about in POLICIES.items()}
    return {type_: column for type_, column in columns.items() if column in names}


def name_laws(columns: Iterable[str]) -> list[dict[str, Any]]:
    """Name what comes from today's law in ``state_budget``, and say whether it is a tax.

    ``replaced_<type>`` is what the policies replace, ``moved_<type>`` what new choices change in the rest.
    """
    laws = {type_: about.law.name if about.law else about.replaces for type_, about in POLICIES.items()}
    words = {
        "replaced_": Text("Replaced", "Remplacé"),
        "moved_": Text("Effect of new choices", "Effet des nouveaux choix"),
    }
    return [
        {
            "column": column,
            "name": Text(f"{word.en}: {law.en}", f"{word.fr} : {law.fr}"),
            "tax": bool(POLICIES[column.removeprefix(start)].collects),
        }
        for column in columns
        for start, word in words.items()
        if column.startswith(start) and (law := laws[column.removeprefix(start)])
    ]
