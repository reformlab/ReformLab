# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The carbon tax in force in France, to which a reform is compared."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Literal

from reformlab.templates.schema import CarbonTaxParameters

if TYPE_CHECKING:
    from reformlab.governance.manifest import AssumptionEntry

ComparisonPoint = Literal["current_law", "no_carbon_tax"]

CURRENT_LAW_RATE = 44.6  # EUR per tonne of CO2
CURRENT_LAW_SOURCE = (
    "Ministère de la Transition écologique, Guide 2026 sur la fiscalité des énergies, "
    "pages 8, 9, 17, 18 and 26"
)
_CATEGORIES = ("transport_fuel", "heating_fuel", "natural_gas")

# Column that holds, in the result of a reform, the income of the same household under current law.
CURRENT_LAW_INCOME = "current_law_disposable_income"

COMPARISON_POINT = "comparison_point"  # key of the manifest entry


def current_law(years: Iterable[int]) -> CarbonTaxParameters:
    """Return the carbon tax in force, for each of the years, without redistribution."""
    return CarbonTaxParameters(
        rate_schedule=dict.fromkeys(years, CURRENT_LAW_RATE), covered_categories=_CATEGORIES
    )


def comparison_entry(point: ComparisonPoint) -> AssumptionEntry:
    """Return the manifest entry that says what the effects of a run are compared with."""
    if point == "no_carbon_tax":
        return {
            "key": COMPARISON_POINT,
            "value": {"point": point},
            "source": "choice of the user",
            "is_default": False,
        }
    return {
        "key": COMPARISON_POINT,
        "value": {
            "point": point,
            "rate_eur_per_tonne": CURRENT_LAW_RATE,
            "covered_categories": list(_CATEGORIES),
            "redistribution": "none",
            "assumption": (
                "The rate of 2018, kept since for most products, applies to every simulated year. "
                "Not counted: the excise on heating gas went from 8.45 EUR/MWh in 2018 to 16.66 in "
                "August 2026, and that on heating oil from 15.62 in 2024 to 16.66. The guide does "
                "not present these rises as a price of carbon."
            ),
        },
        "source": CURRENT_LAW_SOURCE,
        "is_default": True,
    }


def comparison_point(assumptions: Sequence[AssumptionEntry]) -> ComparisonPoint:
    """Read back from a manifest what the effects of the run are compared with."""
    for entry in assumptions:
        if entry["key"] == COMPARISON_POINT and entry["value"]["point"] == "current_law":
            return "current_law"
    return "no_carbon_tax"
