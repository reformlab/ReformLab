# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a reform can change in the French income tax: the only list of these parameters.

OpenFisca has thousands of parameters. Only those whose effect the population of tax households can
show are here. The law in force is the one of the incomes of 2019, before the changes that the
finance law for 2020 made for the next year.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from reformlab.templates.exceptions import PolicyError

INCOME_YEAR = 2019

_SCALE = "impot_revenu.bareme_ir_depuis_1945.bareme"
_OTHERS = "impot_revenu.calcul_impot_revenu.plaf_qf"


@dataclass(frozen=True)
class TaxParameter:
    """One amount or rate of the law.

    ``lowest`` and ``highest`` catch a typing mistake and keep the thresholds of the scale in
    order: they have no source. ``path`` is its place in OpenFisca-France.
    """

    name: str
    label: str
    unit: str
    in_force: float
    lowest: float
    highest: float
    path: str


_SHARE = "share, 0.11 for 11 %"
_PART = "EUR of taxable income per part"
_YEAR = "EUR per year"

_PARAMETERS = (
    TaxParameter("first_threshold", "Start of the first taxed band", _PART,
                 10064, 0, 20000, f"{_SCALE}[1].threshold"),
    TaxParameter("first_rate", "Rate of the first taxed band", _SHARE,
                 0.14, 0, 1, f"{_SCALE}[1].rate"),
    TaxParameter("second_threshold", "Start of the second band", _PART,
                 27794, 20000, 50000, f"{_SCALE}[2].threshold"),
    TaxParameter("second_rate", "Rate of the second band", _SHARE,
                 0.30, 0, 1, f"{_SCALE}[2].rate"),
    TaxParameter("third_threshold", "Start of the third band", _PART,
                 74517, 50000, 120000, f"{_SCALE}[3].threshold"),
    TaxParameter("third_rate", "Rate of the third band", _SHARE,
                 0.41, 0, 1, f"{_SCALE}[3].rate"),
    TaxParameter("fourth_threshold", "Start of the last band", _PART,
                 157806, 120000, 1000000, f"{_SCALE}[4].threshold"),
    TaxParameter("fourth_rate", "Rate of the last band", _SHARE,
                 0.45, 0, 1, f"{_SCALE}[4].rate"),
    TaxParameter("discount_single", "Highest discount on a low tax (décote), one person", _YEAR,
                 1208, 0, 5000, f"{_OTHERS}.decote.seuil_celib"),
    TaxParameter("discount_couple", "Highest discount on a low tax (décote), couple", _YEAR,
                 1990, 0, 5000, f"{_OTHERS}.decote.seuil_couple"),
    TaxParameter("discount_slope", "Discount lost for each euro of tax", _SHARE,
                 0.75, 0, 1, f"{_OTHERS}.decote.taux"),
    TaxParameter("modest_income_reduction", "Reduction of the tax for modest incomes", _SHARE,
                 0.20, 0, 1, f"{_OTHERS}.reduction_ss_condition_revenus.taux"),
)  # fmt: skip
TAX_PARAMETERS = {parameter.name: parameter for parameter in _PARAMETERS}


def check_changes(changes: Mapping[str, float]) -> None:
    """Refuse a parameter that is not in the list, or a value out of its bounds.

    Raises:
        PolicyError: With the names that exist, or the bounds.
    """
    for name, value in changes.items():
        parameter = TAX_PARAMETERS.get(name)
        if parameter is None:
            raise PolicyError(
                summary=f"'{name}' cannot be changed",
                reason="Only the scale of the income tax, its discount on low taxes and its reduction for "
                "modest incomes are simulated. The population does not say who receives benefits, nor how "
                "many children families with high incomes have",
                fix=f"Change one or more of these: {', '.join(TAX_PARAMETERS)}",
                invalid_fields=(f"policy.changes.{name}",),
            )
        if not parameter.lowest <= value <= parameter.highest:  # also refuses what is not a number
            raise PolicyError(
                summary=f"{parameter.label}: {value:g} is out of bounds",
                reason=f"The unit is: {parameter.unit}. The law in force says {parameter.in_force:g}",
                fix=f"Give {name} a value from {parameter.lowest:g} to {parameter.highest:g}",
                invalid_fields=(f"policy.changes.{name}",),
            )
