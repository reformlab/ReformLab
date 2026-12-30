# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a reform can change in the French income tax: the only list of these parameters.

OpenFisca has thousands of parameters. Only those whose effect the population of tax households can
show are here. The law in force is the one of the incomes of 2019, before the changes that the
finance law for 2020 made for the next year. The bounds also keep the thresholds of the scale in order.
"""

from __future__ import annotations

from dataclasses import dataclass

from reformlab.templates.parameters import SHARE, Parameter
from reformlab.text import Text

INCOME_YEAR = 2019
_LAW = (
    "Sénat, rapport général n° 140 (2019-2020), tome II, article 2, "
    "https://www.senat.fr/rap/l19-140-21-1/l19-140-21-1_mono.html"
)

_SCALE = "impot_revenu.bareme_ir_depuis_1945.bareme"
_OTHERS = "impot_revenu.calcul_impot_revenu.plaf_qf"


@dataclass(frozen=True)
class TaxParameter(Parameter):
    """An amount or a rate of the income tax. ``path`` is its place in OpenFisca-France."""

    path: str


_BANDS = Text("Scale", "Barème")
_LOW_TAXES = Text("Lower tax for modest incomes", "Allègements pour les revenus modestes")
_PART = Text("EUR of taxable income per part", "€ de revenu imposable par part")
_YEAR = Text("EUR per year", "€ par an")

_PARAMETERS = (
    TaxParameter("first_threshold", _BANDS,
                 Text("Start of the 1st taxed band", "Seuil de la 1re tranche imposée"),
                 _PART, 10064, 0, 20000, _LAW, f"{_SCALE}[1].threshold"),
    TaxParameter("first_rate", _BANDS,
                 Text("Rate of the 1st taxed band", "Taux de la 1re tranche imposée"),
                 SHARE, 0.14, 0, 1, _LAW, f"{_SCALE}[1].rate"),
    TaxParameter("second_threshold", _BANDS,
                 Text("Start of the 2nd taxed band", "Seuil de la 2e tranche imposée"),
                 _PART, 27794, 20000, 50000, _LAW, f"{_SCALE}[2].threshold"),
    TaxParameter("second_rate", _BANDS,
                 Text("Rate of the 2nd taxed band", "Taux de la 2e tranche imposée"),
                 SHARE, 0.30, 0, 1, _LAW, f"{_SCALE}[2].rate"),
    TaxParameter("third_threshold", _BANDS,
                 Text("Start of the 3rd taxed band", "Seuil de la 3e tranche imposée"),
                 _PART, 74517, 50000, 120000, _LAW, f"{_SCALE}[3].threshold"),
    TaxParameter("third_rate", _BANDS,
                 Text("Rate of the 3rd taxed band", "Taux de la 3e tranche imposée"),
                 SHARE, 0.41, 0, 1, _LAW, f"{_SCALE}[3].rate"),
    TaxParameter("fourth_threshold", _BANDS,
                 Text("Start of the 4th and last taxed band", "Seuil de la 4e et dernière tranche imposée"),
                 _PART, 157806, 120000, 1000000, _LAW, f"{_SCALE}[4].threshold"),
    TaxParameter("fourth_rate", _BANDS,
                 Text("Rate of the 4th and last taxed band", "Taux de la 4e et dernière tranche imposée"),
                 SHARE, 0.45, 0, 1, _LAW, f"{_SCALE}[4].rate"),
    TaxParameter("discount_single", _LOW_TAXES,
                 Text("Discount on low taxes (décote): highest amount, one person",
                      "Décote : montant maximal, personne seule"),
                 _YEAR, 1208, 0, 5000, _LAW, f"{_OTHERS}.decote.seuil_celib"),
    TaxParameter("discount_couple", _LOW_TAXES,
                 Text("Discount on low taxes (décote): highest amount, couple",
                      "Décote : montant maximal, couple marié ou pacsé"),
                 _YEAR, 1990, 0, 5000, _LAW, f"{_OTHERS}.decote.seuil_couple"),
    TaxParameter("discount_slope", _LOW_TAXES,
                 Text("Discount on low taxes (décote): share of the tax taken off the highest amount",
                      "Décote : part de l'impôt soustraite du montant maximal"),
                 SHARE, 0.75, 0, 1, _LAW, f"{_OTHERS}.decote.taux"),
    TaxParameter("modest_income_reduction", _LOW_TAXES,
                 Text("Rate of the tax reduction for modest incomes",
                      "Taux de la réduction d'impôt pour les revenus modestes"),
                 SHARE, 0.20, 0, 1, _LAW, f"{_OTHERS}.reduction_ss_condition_revenus.taux"),
)  # fmt: skip
TAX_PARAMETERS = {parameter.name: parameter for parameter in _PARAMETERS}


WHY_NO_OTHER = Text(
    "Only the scale of the income tax, its discount on low taxes and its reduction for modest incomes are "
    "simulated. The population does not say who receives benefits, nor how many children families with high "
    "incomes have",
    "Seuls sont simulés le barème de l'impôt sur le revenu, la décote et la réduction d'impôt pour les "
    "revenus modestes. La population ne dit ni qui reçoit des prestations, ni combien d'enfants ont les "
    "familles aux revenus élevés",
)
