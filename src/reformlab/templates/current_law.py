# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The law in force in France for each type of policy, to which a reform is compared.

The effect of a run is its result minus the one of the law in force for the same types of policy. A type
that is not in the run does not change, so it does not count.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import TYPE_CHECKING, Any, Literal

from reformlab.templates.energy_voucher import scale
from reformlab.templates.policy_format import policy_from_dict, policy_to_dict
from reformlab.templates.schema import (
    CarbonTaxParameters,
    EnergyVoucherParameters,
    PolicyParameters,
    TransferParameters,
)
from reformlab.templates.transfer import LAW
from reformlab.text import Refusal, Text

if TYPE_CHECKING:
    from reformlab.governance.manifest import AssumptionEntry

# What the user chooses. "none" is without any of the policies of the run, a voucher included
ComparisonPoint = Literal["current_law", "none"]

CURRENT_LAW_RATE = 44.6  # EUR per tonne of CO2
_GUIDE = "Ministère de la Transition écologique, Guide 2026 sur la fiscalité des énergies"
CURRENT_LAW_SOURCE = Text(f"{_GUIDE}, pages 8, 9, 17, 18 and 26", f"{_GUIDE}, pages 8, 9, 17, 18 et 26")
CURRENT_LAW_ASSUMPTION = Text(
    "The rate of 2018, kept since for most products, applies to every simulated year. "
    "Not counted: the excise on heating gas went from 8.45 EUR/MWh in 2018 to 16.66 in "
    "August 2026, and that on heating oil from 15.62 in 2024 to 16.66. The guide does "
    "not present these rises as a price of carbon.",
    "Le taux de 2018, gardé depuis pour la plupart des produits, s'applique à chaque année "
    "simulée. Ce qui n'est pas compté : l'accise sur le gaz de chauffage est passée de 8,45 "
    "€/MWh en 2018 à 16,66 en août 2026, et celle sur le fioul domestique de 15,62 en 2024 à "
    "16,66. Le guide ne présente pas ces hausses comme un prix du carbone.",
)
_CATEGORIES = ("transport_fuel", "heating_fuel", "natural_gas")

# Column that holds, in the result of a reform, the income of the same household under current law.
CURRENT_LAW_INCOME = "current_law_disposable_income"
# The one with the policies, if households decided as under current law
UNCHANGED_INCOME = "unchanged_disposable_income"


def given_by_law(type_: str) -> str:
    """Name the column of what today's law for a type of policy gives a household: below zero for a tax."""
    return f"{LAW}{type_}"


_CHOSEN = Text("choice of the user", "choix de l'utilisateur")
_REPLACED = Text(
    "The rules that a targeted aid or levy replaces are the ones that the user gives.",
    "Les règles qu'une aide ou un prélèvement ciblé remplace sont celles que donne l'utilisateur.",
)
COMPARISON_POINT = "comparison_point"  # key of the manifest entry


def current_law(years: Iterable[int], rate: float = CURRENT_LAW_RATE) -> CarbonTaxParameters:
    """Return the carbon tax in force, for each of the years, without redistribution."""
    return CarbonTaxParameters(rate_schedule=dict.fromkeys(years, rate), covered_categories=_CATEGORIES)


def voucher_in_force(years: Iterable[int]) -> EnergyVoucherParameters:
    """Return the energy voucher in force, for each of the years, with every number of its scale."""
    return EnergyVoucherParameters(dict.fromkeys(years, 1.0), changes=scale({}))


def law_in_force(types: Iterable[str], years: Iterable[int]) -> tuple[PolicyParameters, ...]:
    """Return the law in force for each of these types of policy.

    A type that comes with its own comparison, see ``household_policies.py``, has none here.

    Raises:
        Refusal: If ReformLab does not know the law of a type: its effect would be compared with another one.
    """
    from reformlab.templates.household_policies import POLICIES  # it reads the laws above

    years, laws = [*years], []
    for type_ in dict.fromkeys(types):
        if type_ not in POLICIES:
            raise Refusal(
                Text(
                    "The effects cannot be compared with current law",
                    "Les effets ne peuvent pas être comparés à la loi actuelle",
                ),
                Text(
                    f"ReformLab does not know the law in force for a policy of the type '{type_}'",
                    f"ReformLab ne connaît pas la loi en vigueur pour une politique de type « {type_} »",
                ),
                Text(
                    "Compare with the absence of these policies",
                    "Comparez avec l'absence de ces politiques",
                ),
            )
        if law := POLICIES[type_].law:
            laws.append(law.in_force(years))
    return tuple(laws)


def law_replaced(recorded: Sequence[Mapping[str, Any]], years: Iterable[int]) -> tuple[PolicyParameters, ...]:
    """Return what policies are compared with: the law for their types, and what they say that they replace.

    A targeted aid adds to the law, unless it names what it replaces: a law in force, or other rules.

    Args:
        recorded: The policies as a manifest has them, each with its ``policy_type`` and its ``policy``.
        years: Those that are simulated.
    """
    types, rules = [one["policy_type"] for one in recorded], []
    for one in recorded:
        if one["policy_type"] == TransferParameters.policy_type and one["policy"].get("replaces"):
            aid = policy_from_dict(one["policy"], TransferParameters.policy_type)
            replaced = aid.replaced if isinstance(aid, TransferParameters) else ""
            if isinstance(replaced, PolicyParameters):
                rules.append(replaced)
            else:
                types.append(replaced)
    return (*law_in_force(types, years), *rules)


def comparison_entry(laws: Sequence[PolicyParameters] | None = None) -> AssumptionEntry:
    """Return the manifest entry that says what the effects of a run are compared with.

    It keeps each law as a policy: a run keeps the law it was computed with. ``laws`` is None when the user
    chose to compare with none of the policies of the run.
    """
    from reformlab.templates.household_policies import POLICIES, payment_keys

    if laws is None:
        return {
            "key": COMPARISON_POINT,
            "value": {"point": "none"},
            "source": _CHOSEN,
            "is_default": False,
        }
    kept: dict[str, Any] = {}
    sources: list[Text] = []
    for law, key in zip(laws, payment_keys([law.policy_type for law in laws]), strict=True):
        about = POLICIES[law.policy_type].law
        kept[key] = {"policy": policy_to_dict(law), "assumption": about.assumption if about else _REPLACED}
        given = getattr(law, "source", "")
        sources.append(about.source if about else Text.same(given) if given else _CHOSEN)
    return {
        "key": COMPARISON_POINT,
        "value": {"point": "current_law", "laws": kept},
        "source": Text("; ".join(one.en for one in sources), " ; ".join(one.fr for one in sources))
        if sources
        else _CHOSEN,
        "is_default": True,
    }


def comparison_point(assumptions: Sequence[AssumptionEntry]) -> str:
    """Read back from a manifest what the effects are compared with. Without an entry: with none."""
    found = [entry["value"]["point"] for entry in assumptions if entry["key"] == COMPARISON_POINT]
    return str(found[0]) if found else "none"


def recorded_law(assumptions: Sequence[AssumptionEntry]) -> tuple[PolicyParameters, ...]:
    """Read back from a manifest the laws that the effects of the run are compared with, if any."""
    from reformlab.templates.household_policies import type_of

    entries = [entry["value"] for entry in assumptions if entry["key"] == COMPARISON_POINT]
    laws = entries[0].get("laws", {}) if entries else {}
    return tuple(policy_from_dict(law["policy"], type_of(key)) for key, law in laws.items())


def current_law_rate(assumptions: Sequence[AssumptionEntry]) -> float | None:
    """Read back from a manifest the rate of the carbon tax that a run is compared with, None without one."""
    for law in recorded_law(assumptions):
        if isinstance(law, CarbonTaxParameters):
            return next(iter(law.rate_schedule.values()))
    return None
