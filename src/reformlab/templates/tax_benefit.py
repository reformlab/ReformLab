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
from reformlab.text import Text, number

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
    label: Text
    unit: Text
    in_force: float
    lowest: float
    highest: float
    path: str


_SHARE = Text("share, 0.11 for 11 %", "part, 0.11 pour 11 %")
_PART = Text("EUR of taxable income per part", "€ de revenu imposable par part")
_YEAR = Text("EUR per year", "€ par an")

_PARAMETERS = (
    TaxParameter("first_threshold",
                 Text("Start of the first taxed band", "Seuil de la première tranche imposée"),
                 _PART, 10064, 0, 20000, f"{_SCALE}[1].threshold"),
    TaxParameter("first_rate",
                 Text("Rate of the first taxed band", "Taux de la première tranche imposée"),
                 _SHARE, 0.14, 0, 1, f"{_SCALE}[1].rate"),
    TaxParameter("second_threshold",
                 Text("Start of the second band", "Seuil de la deuxième tranche"),
                 _PART, 27794, 20000, 50000, f"{_SCALE}[2].threshold"),
    TaxParameter("second_rate",
                 Text("Rate of the second band", "Taux de la deuxième tranche"),
                 _SHARE, 0.30, 0, 1, f"{_SCALE}[2].rate"),
    TaxParameter("third_threshold",
                 Text("Start of the third band", "Seuil de la troisième tranche"),
                 _PART, 74517, 50000, 120000, f"{_SCALE}[3].threshold"),
    TaxParameter("third_rate",
                 Text("Rate of the third band", "Taux de la troisième tranche"),
                 _SHARE, 0.41, 0, 1, f"{_SCALE}[3].rate"),
    TaxParameter("fourth_threshold",
                 Text("Start of the last band", "Seuil de la dernière tranche"),
                 _PART, 157806, 120000, 1000000, f"{_SCALE}[4].threshold"),
    TaxParameter("fourth_rate",
                 Text("Rate of the last band", "Taux de la dernière tranche"),
                 _SHARE, 0.45, 0, 1, f"{_SCALE}[4].rate"),
    TaxParameter("discount_single",
                 Text("Highest discount on a low tax (décote), one person",
                      "Décote maximale, personne seule"),
                 _YEAR, 1208, 0, 5000, f"{_OTHERS}.decote.seuil_celib"),
    TaxParameter("discount_couple",
                 Text("Highest discount on a low tax (décote), couple", "Décote maximale, couple"),
                 _YEAR, 1990, 0, 5000, f"{_OTHERS}.decote.seuil_couple"),
    TaxParameter("discount_slope",
                 Text("Discount lost for each euro of tax", "Baisse de la décote pour chaque euro d'impôt"),
                 _SHARE, 0.75, 0, 1, f"{_OTHERS}.decote.taux"),
    TaxParameter("modest_income_reduction",
                 Text("Reduction of the tax for modest incomes",
                      "Réduction d'impôt pour les revenus modestes"),
                 _SHARE, 0.20, 0, 1, f"{_OTHERS}.reduction_ss_condition_revenus.taux"),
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
                Text(f"'{name}' cannot be changed", f"« {name} » ne peut pas être modifié"),
                Text(
                    "Only the scale of the income tax, its discount on low taxes and its reduction for "
                    "modest incomes are simulated. The population does not say who receives benefits, nor "
                    "how many children families with high incomes have",
                    "Seuls le barème de l'impôt sur le revenu, sa décote et sa réduction pour les revenus "
                    "modestes sont simulés. La population ne dit ni qui reçoit des prestations, ni combien "
                    "d'enfants ont les familles aux revenus élevés",
                ),
                Text(
                    f"Change one or more of these: {', '.join(TAX_PARAMETERS)}",
                    f"Modifiez un ou plusieurs de ces paramètres : {', '.join(TAX_PARAMETERS)}",
                ),
                invalid_fields=(f"policy.changes.{name}",),
            )
        if not parameter.lowest <= value <= parameter.highest:  # also refuses what is not a number
            label, unit = parameter.label, parameter.unit
            given, now, low, high = (
                number(one, "g") for one in (value, parameter.in_force, parameter.lowest, parameter.highest)
            )
            raise PolicyError(
                Text(f"{label.en}: {given.en} is out of bounds", f"{label.fr} : {given.fr} est hors limites"),
                Text(
                    f"The unit is: {unit.en}. The law in force says {now.en}",
                    f"L'unité est : {unit.fr}. La loi en vigueur dit {now.fr}",
                ),
                Text(
                    f"Give {name} a value from {low.en} to {high.en}",
                    f"Donnez à {name} une valeur de {low.fr} à {high.fr}",
                ),
                invalid_fields=(f"policy.changes.{name}",),
            )
