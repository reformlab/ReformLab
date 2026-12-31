# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What ReformLab knows of each type of policy: one record per type, read by all that follows a policy.

To add one: its parameters in ``schema.py``, its record here, and a first example in ``packs/``. The
comparison with the law, the revenue and the spending of the State, the ranges and the refusals follow.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import pyarrow as pa

from reformlab.templates.carbon_tax import simulate_household_carbon_tax
from reformlab.templates.context import Context
from reformlab.templates.current_law import (
    CURRENT_LAW_ASSUMPTION,
    CURRENT_LAW_SOURCE,
    current_law,
    voucher_in_force,
)
from reformlab.templates.energy_voucher import LAW_SOURCE, LAW_YEARS, simulate_energy_voucher
from reformlab.templates.purchase_aid import AID_RECEIVED, BUYERS, STATE
from reformlab.templates.schema import PolicyParameters
from reformlab.templates.transfer import AID, CONCERNED, LAW, LEVY, RECEIVERS, simulate_transfer
from reformlab.text import Text, in_both

# From the households, the policy and the year: their results, with ``income`` and ``disposable_income``,
# and the assumptions behind them for the manifest. See ``HouseholdPolicy.compute``
Formula = Callable[..., tuple[pa.Table, dict[str, Any]]]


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
class Column:
    """A column of the results of a policy, and its name for a person: what it pays, or who it concerns."""

    column: str
    name: Text


@dataclass(frozen=True)
class HouseholdPolicy:
    """A type of policy.

    ``name`` has no article and no capital: sentences are composed from it.
    ``formula`` goes with ``law``, or with ``adds``: the policy adds to the law, unless it says by itself what
    it replaces. Without a formula, the policy is computed elsewhere, with the law it is compared with: by
    OpenFisca for the income tax, or from what households choose. ``replaces`` names what is replaced when
    ``law`` does not, and ``by_law`` is the pattern of the columns of what it gives, when they are not the
    usual ones.
    ``collects`` is the column of the results that the State receives, ``gives`` what it pays. ``apart``: each
    policy of the type has its own line in what is paid, instead of one for the type. ``counts``: the columns
    that count households, such as those who have a right to an aid.
    ``depends_on`` says which inputs of a ``sensitivity.json`` change its results: the energy that households
    use, or their incomes. ``in_context``: its formula reads what households have become, and not only the
    mean of what they burn.
    """

    name: Text
    formula: Formula | None = None
    law: Law | None = None
    adds: bool = False
    collects: str = ""
    gives: Column | None = None
    replaces: Text | None = None
    by_law: str = ""
    apart: bool = False
    counts: tuple[Column, ...] = ()
    depends_on: tuple[Literal["energy", "incomes"], ...] = ()
    in_context: bool = False

    def __post_init__(self) -> None:
        if (self.formula is None) == (self.law is not None or self.adds):
            raise ValueError(f"{self.name}: without a law, its effect would be compared with nothing")

    def compute(
        self, households: pa.Table, policy: PolicyParameters, year: int, context: Context = Context()
    ) -> tuple[pa.Table, dict[str, Any]]:
        """Compute a policy in a year, on a table that says what households burnt before any choice."""
        assert self.formula
        if self.in_context:
            return self.formula(households, policy, year, context)
        return self.formula(
            context.choices.burnt(households) if context.choices else households, policy, year
        )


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
        gives=Column(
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
        gives=Column("energy_voucher", Text("Cost of the vouchers", "Coût des chèques")),
        depends_on=("incomes",),
    ),
    "purchase_aid": HouseholdPolicy(
        Text("aid or tax on a purchase", "aide ou taxe à l'achat"),
        collects=AID_RECEIVED[BUYERS][0],
        gives=Column(
            AID_RECEIVED[STATE][0], Text("Cost of the aid for purchases", "Coût des aides à l'achat")
        ),
        replaces=Text(
            "the aid and the tax on purchases in force", "les aides et les taxes à l'achat en vigueur"
        ),
        by_law=f"{AID_RECEIVED[STATE][1]}|{AID_RECEIVED[BUYERS][1]}",
    ),
    "tax_benefit": HouseholdPolicy(
        Text("income tax", "impôt sur le revenu"),
        collects="income_tax",
        replaces=Text("the income tax before the reform", "l'impôt sur le revenu d'avant la réforme"),
    ),
    "transfer": HouseholdPolicy(
        Text("targeted aid or levy", "aide ou prélèvement ciblé"),
        simulate_transfer,
        adds=True,
        collects=LEVY,
        gives=Column(AID, Text("Cost of the targeted aid", "Coût de l'aide ciblée")),
        replaces=Text("the rules that it replaces", "les règles qu'elle remplace"),
        apart=True,
        counts=(
            Column(
                CONCERNED,
                Text(
                    "Who have a right to the aid, or owe the levy", "Qui ont droit à l'aide, ou doivent payer"
                ),
            ),
            Column(RECEIVERS, Text("Who claim the aid or pay the levy", "Qui demandent l'aide ou paient")),
        ),
        depends_on=("energy", "incomes"),
        in_context=True,
    ),
}


def _columns_of(type_: str, column: str, names: Iterable[str]) -> dict[str, str]:
    """Find a column of a type of policy in a table of results, once for each policy of the type.

    In a set of policies, ``add_up`` writes the type before the name of a column, and the rank of the policy
    when the set has several of the type. The key is then ``<type>_1`` for the first of them, else the type.
    """
    names = [*names]
    ranks = {int(match[1]) for name in names if (match := re.match(rf"{type_}_(\d+)_", name))}
    starts = {type_: ["", f"{type_}_"]}
    starts |= {f"{type_}_{i}": [f"{type_}_{rank}_"] for i, rank in enumerate(sorted(ranks), start=1)}
    return {
        key: start + column for key, those in starts.items() for start in those if start + column in names
    }


def state_columns(names: Iterable[str]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Return the columns of a table of results that the State receives, then those that it pays, by type."""
    names = [*names]
    received: dict[str, list[str]] = {}
    paid: dict[str, list[str]] = {}
    for type_, about in POLICIES.items():
        for column, found in ((about.collects, received), (about.gives and about.gives.column, paid)):
            if column and (columns := _columns_of(type_, column, names)):
                found[type_] = [*columns.values()]
    return received, paid


def payment_columns(names: Iterable[str]) -> dict[str, list[str]]:
    """Return the columns of what households receive: by policy for a type counted ``apart``, else by type."""
    names = [*names]
    paid: dict[str, list[str]] = {}
    for type_, about in POLICIES.items():
        for key, column in _columns_of(type_, about.gives.column, names).items() if about.gives else ():
            paid.setdefault(key if about.apart else type_, []).append(column)
    return paid


def payment_keys(types: Sequence[str]) -> list[str]:
    """Return the key that ``payment_columns`` gives to each policy of a set."""
    return [
        f"{type_}_{types[: i + 1].count(type_)}"
        if POLICIES[type_].apart and types.count(type_) > 1
        else type_
        for i, type_ in enumerate(types)
    ]


def type_of(key: str) -> str:
    """Return the type of policy of a key of ``payment_columns``."""
    return key if key in POLICIES else key.rpartition("_")[0]


def name_payments(names: Iterable[str], policies: Sequence[Mapping[str, Any]]) -> dict[str, Text]:
    """Name each key of ``payment_columns``. ``policies`` are those of the run, for the names they have."""
    return {
        key: _of_the_policy(gives.name, key, policies)
        for key in payment_columns(names)
        if (gives := POLICIES[type_of(key)].gives)
    }


def name_counts(names: Iterable[str], policies: Sequence[Mapping[str, Any]] = ()) -> dict[str, Text]:
    """Return the columns of a table of results that count households, with their names."""
    names = [*names]
    return {
        column: _of_the_policy(count.name, key, policies)
        for type_, about in POLICIES.items()
        for count in about.counts
        for key, column in _columns_of(type_, count.column, names).items()
    }


def _of_the_policy(words: Text, key: str, policies: Sequence[Mapping[str, Any]]) -> Text:
    """Add its name to what is said of a policy, when the run has several of its type."""
    of_type = [policy["name"] for policy in policies if policy["policy_type"] == type_of(key)]
    if key in POLICIES or not of_type:
        return words
    name = in_both(of_type[int(key.rpartition("_")[2]) - 1])
    return Text(f"{words.en}: {name.en}", f"{words.fr} : {name.fr}")


def as_columns(names: Mapping[str, Text], start: str = "") -> list[dict[str, Any]]:
    """Write columns and their names for an answer of the server."""
    return [{"column": f"{start}{column}", "name": name} for column, name in names.items()]


def types_asked(policies: Iterable[Mapping[str, Any]]) -> set[str]:
    """Return the types of policy that a run is about: those of its policies, and of what they replace."""
    asked = set()
    for policy in policies:
        replaced = policy["parameters"].get("replaces")  # a law in force, or rules of the same type
        asked |= {policy["policy_type"], replaced if isinstance(replaced, str) else ""} & POLICIES.keys()
    return asked


def columns_by_law(names: Iterable[str]) -> dict[str, list[str]]:
    """Return the columns of a table of results that say what each law gives, by type of policy."""
    names = [*names]
    found = {}
    for type_, about in POLICIES.items():
        pattern = about.by_law or rf"{LAW}({type_}_\d+_)?{type_}"
        if columns := [name for name in names if re.fullmatch(pattern, name)]:
            found[type_] = columns
    return found


def name_laws(columns: Mapping[str, Sequence[float]]) -> list[dict[str, Any]]:
    """Name what comes from today's law in ``state_budget``, and say whether it is a tax.

    ``replaced_<type>`` is what the policies replace, ``moved_<type>`` what new choices change in the rest.
    ``columns`` has the amounts of each year. For a type that can give or take, their sign says what it does.
    """

    def is_a_tax(type_: str, amounts: Sequence[float]) -> bool:
        about = POLICIES[type_]
        return bool(about.collects) and (bool(about.law) or not about.gives or sum(amounts) < 0)

    laws = {type_: about.law.name if about.law else about.replaces for type_, about in POLICIES.items()}
    words = {
        "replaced_": Text("Replaced", "Remplacé"),
        "moved_": Text("Effect of new choices", "Effet des nouveaux choix"),
    }
    return [
        {
            "column": column,
            "name": Text(f"{word.en}: {law.en}", f"{word.fr} : {law.fr}"),
            "tax": is_a_tax(column.removeprefix(start), amounts),
        }
        for column, amounts in columns.items()
        for start, word in words.items()
        if column.startswith(start) and (law := laws[column.removeprefix(start)])
    ]
