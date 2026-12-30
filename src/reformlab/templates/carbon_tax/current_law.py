# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The carbon tax in force in France, to which a reform is compared."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Literal

from reformlab.templates.schema import CarbonTaxParameters
from reformlab.text import Text

if TYPE_CHECKING:
    from reformlab.governance.manifest import AssumptionEntry

ComparisonPoint = Literal["current_law", "no_carbon_tax"]  # what the user chooses for a carbon tax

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


def comparison_entry(point: ComparisonPoint, rate: float = CURRENT_LAW_RATE) -> AssumptionEntry:
    """Return the manifest entry that says what the effects of a run are compared with."""
    if point == "no_carbon_tax":
        return {
            "key": COMPARISON_POINT,
            "value": {"point": point},
            "source": Text("choice of the user", "choix de l'utilisateur"),
            "is_default": False,
        }
    return {
        "key": COMPARISON_POINT,
        "value": {
            "point": point,
            "rate_eur_per_tonne": rate,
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
        },
        "source": CURRENT_LAW_SOURCE,
        "is_default": True,
    }


def comparison_point(assumptions: Sequence[AssumptionEntry]) -> str:
    """Read back from a manifest what the effects are compared with. Without an entry: no carbon tax."""
    found = [entry["value"]["point"] for entry in assumptions if entry["key"] == COMPARISON_POINT]
    return str(found[0]) if found else "no_carbon_tax"


def current_law_rate(assumptions: Sequence[AssumptionEntry]) -> float | None:
    """Read back from a manifest the rate that the effects of the run are compared with.

    None when they are compared with no carbon tax. The rate comes from the manifest, not from
    this module: a run keeps the law it was computed with.
    """
    for entry in assumptions:
        if entry["key"] == COMPARISON_POINT and entry["value"]["point"] == "current_law":
            return float(entry["value"]["rate_eur_per_tonne"])
    return None
