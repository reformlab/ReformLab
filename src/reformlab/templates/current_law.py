# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The law in force in France for each type of policy, to which a reform is compared.

The effect of a run is its result minus the one of the law in force for the same types of policy. A type
that is not in the run does not change, so it does not count.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import TYPE_CHECKING, Any, Literal

from reformlab.templates.energy_voucher import LAW_SOURCE, LAW_YEARS, scale
from reformlab.templates.schema import CarbonTaxParameters, EnergyVoucherParameters, PolicyParameters
from reformlab.text import Text

if TYPE_CHECKING:
    from reformlab.governance.manifest import AssumptionEntry

# What the user chooses. "none" is without any of the policies of the run, a voucher included
ComparisonPoint = Literal["current_law", "none"]

CURRENT_LAW_RATE = 44.6  # EUR per tonne of CO2
_GUIDE = "Ministère de la Transition écologique, Guide 2026 sur la fiscalité des énergies"
CURRENT_LAW_SOURCE = Text(f"{_GUIDE}, pages 8, 9, 17, 18 and 26", f"{_GUIDE}, pages 8, 9, 17, 18 et 26")
_CATEGORIES = ("transport_fuel", "heating_fuel", "natural_gas")

# Column that holds, in the result of a reform, the income of the same household under current law.
CURRENT_LAW_INCOME = "current_law_disposable_income"
# The one with the policies, if households decided as under current law
UNCHANGED_INCOME = "unchanged_disposable_income"

COMPARISON_POINT = "comparison_point"  # key of the manifest entry


def current_law(years: Iterable[int], rate: float = CURRENT_LAW_RATE) -> CarbonTaxParameters:
    """Return the carbon tax in force, for each of the years, without redistribution."""
    return CarbonTaxParameters(rate_schedule=dict.fromkeys(years, rate), covered_categories=_CATEGORIES)


def voucher_in_force(
    years: Iterable[int], recorded: Mapping[str, float] | None = None
) -> EnergyVoucherParameters:
    """Return the energy voucher in force, for each of the years. ``recorded`` is the scale of an old run."""
    return EnergyVoucherParameters(dict.fromkeys(years, 1.0), changes=dict(recorded or {}))


def law_in_force(types: Iterable[str], years: Iterable[int]) -> tuple[PolicyParameters, ...]:
    """Return the law in force for each of these types of policy. Without any known type: the carbon tax."""
    years = [*years]
    laws: dict[str, PolicyParameters] = {
        "carbon_tax": current_law(years),
        "energy_voucher": voucher_in_force(years),
    }
    return tuple(laws[type_] for type_ in dict.fromkeys(types) if type_ in laws) or (laws["carbon_tax"],)


def comparison_entry(laws: Sequence[PolicyParameters] = ()) -> AssumptionEntry:
    """Return the manifest entry that says what the effects of a run are compared with.

    Without ``laws``, the user chose to compare with none of the policies of the run.
    """
    if not laws:
        return {
            "key": COMPARISON_POINT,
            "value": {"point": "none"},
            "source": Text("choice of the user", "choix de l'utilisateur"),
            "is_default": False,
        }
    value: dict[str, Any] = {"point": "current_law"}
    sources: list[Text] = []
    for law in laws:
        if isinstance(law, CarbonTaxParameters):
            value |= {
                "rate_eur_per_tonne": next(iter(law.rate_schedule.values())),
                "covered_categories": list(_CATEGORIES),
                "redistribution": "none",
                "assumption": Text(
                    "The rate of 2018, kept since for most products, applies to every simulated year. "
                    "Not counted: the excise on heating gas went from 8.45 EUR/MWh in 2018 to 16.66 in "
                    "August 2026, and that on heating oil from 15.62 in 2024 to 16.66. The guide does "
                    "not present these rises as a price of carbon.",
                    "Le taux de 2018, gardé depuis pour la plupart des produits, s'applique à chaque année "
                    "simulée. Ce qui n'est pas compté : l'accise sur le gaz de chauffage est passée de 8,45 "
                    "€/MWh en 2018 à 16,66 en août 2026, et celle sur le fioul domestique de 15,62 en 2024 à "
                    "16,66. Le guide ne présente pas ces hausses comme un prix du carbone.",
                ),
            }
            sources.append(CURRENT_LAW_SOURCE)
        elif isinstance(law, EnergyVoucherParameters):
            value["energy_voucher"] = {"scale": scale(law.changes), "assumption": LAW_YEARS}
            sources.append(Text.same(LAW_SOURCE))
    return {
        "key": COMPARISON_POINT,
        "value": value,
        "source": Text("; ".join(one.en for one in sources), " ; ".join(one.fr for one in sources)),
        "is_default": True,
    }


def comparison_point(assumptions: Sequence[AssumptionEntry]) -> str:
    """Read back from a manifest what the effects are compared with. Without an entry: with none."""
    found = [entry["value"]["point"] for entry in assumptions if entry["key"] == COMPARISON_POINT]
    return str(found[0]) if found else "none"


def recorded_law(
    assumptions: Sequence[AssumptionEntry], years: Iterable[int]
) -> tuple[PolicyParameters, ...]:
    """Read back from a manifest the laws that the effects of the run are compared with, if any.

    They come from the manifest, not from this module: a run keeps the law it was computed with.
    """
    entries = [entry["value"] for entry in assumptions if entry["key"] == COMPARISON_POINT]
    value = entries[0] if entries else {}
    years = [*years]
    laws: list[PolicyParameters] = []
    if (rate := value.get("rate_eur_per_tonne")) is not None:
        laws.append(current_law(years, float(rate)))
    if voucher := value.get("energy_voucher"):
        laws.append(voucher_in_force(years, voucher["scale"]))
    return tuple(laws)


def current_law_rate(assumptions: Sequence[AssumptionEntry]) -> float | None:
    """Read back from a manifest the rate of the carbon tax that a run is compared with, None without one."""
    for law in recorded_law(assumptions, [0]):
        if isinstance(law, CarbonTaxParameters):
            return law.rate_schedule[0]
    return None
