# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a reform can change in French family benefits: the only list of these parameters.

Four benefits, with the law of 2019: allocations familiales, complément familial, allocation de rentrée
scolaire and the allocation de base of the Paje. An amount is a share of one monthly base, as in the law:
0.32 x 413.16 EUR a month for two children. The bounds also keep the two ceilings of the first benefit in
order.
"""

from __future__ import annotations

from dataclasses import dataclass

from reformlab.templates.parameters import SHARE, LawParameter
from reformlab.text import Text

BENEFITS_YEAR = 2019
_AMOUNTS = (
    "Instruction interministérielle n° DSS/SD2B/2019/65 du 25 mars 2019 relative à la revalorisation au "
    "1er avril 2019 des prestations familiales servies en métropole"
)
_SHARES_PAID = f"{_AMOUNTS}: montants intermédiaire et minimal"
# Not read in the official text, which no program can open: OpenFisca-France gives these values and names it
_CEILINGS = (
    "Arrêté du 21 décembre 2018, JORFTEXT000037864986, articles 1 à 4: valeurs lues dans OpenFisca-France, "
    "et non dans le texte officiel"
)
_GENERAL = "prestations_sociales.prestations_familiales.prestations_generales"
_AF, _CF = f"{_GENERAL}.af", f"{_GENERAL}.cf"
_ARS = "prestations_sociales.prestations_familiales.education_presence_parentale.ars"
_PAJE = "prestations_sociales.prestations_familiales.petite_enfance.paje"
_BORN_SINCE_2018 = f"{_PAJE}.paje_plaf.ne_adopte_apres_04_2018"



@dataclass(frozen=True)
class Benefit:
    """A family benefit: its column in the results, and its variable in OpenFisca, before the CRDS."""

    column: str
    name: Text
    variable: str


BENEFITS = (
    Benefit("family_allowances", Text.same("Allocations familiales"), "af"),
    Benefit("family_supplement", Text.same("Complément familial"), "cf"),
    Benefit("school_allowance", Text.same("Allocation de rentrée scolaire"), "ars"),
    Benefit(
        "baby_allowance",
        Text("Allocation de base of the Paje", "Allocation de base de la Paje"),
        "paje_base",
    ),
)

# But for a child born before April 2018, whose allocation de base does not follow it
_ALL = Text("Base of the amounts", "Base des montants")
_ALLOWANCES = Text(
    "Allocations familiales, for two children or more", "Allocations familiales, dès deux enfants"
)
_SUPPLEMENT = Text(
    "Complément familial, for three children or more over 3",
    "Complément familial, dès trois enfants de plus de 3 ans",
)
_SCHOOL = Text(
    "Allocation de rentrée scolaire, once a year", "Allocation de rentrée scolaire, une fois par an"
)
_BABY = Text(
    "Allocation de base of the Paje, for a child under 3 born since April 2018",
    "Allocation de base de la Paje, pour un enfant de moins de 3 ans né depuis avril 2018",
)
_MONTH, _INCOME = Text("EUR per month", "€ par mois"), Text("EUR of income per year", "€ de revenu par an")

_PARAMETERS = (
    LawParameter("monthly_base", _ALL,
                 Text("Monthly base (BMAF), from April", "Base mensuelle (BMAF), à partir d'avril"),
                 _MONTH, 413.16, 200, 800, _AMOUNTS,
                 "prestations_sociales.prestations_familiales.bmaf.bmaf", since=4),
    LawParameter("allowance_two_children", _ALLOWANCES,
                 Text("Two children, share of the monthly base", "Deux enfants, part de la base mensuelle"),
                 SHARE, 0.32, 0, 2, _AMOUNTS, f"{_AF}.af_cm.taux.enf2"),
    LawParameter("allowance_next_child", _ALLOWANCES,
                 Text("Each child from the third one, share of the monthly base",
                      "Chaque enfant à partir du troisième, part de la base mensuelle"),
                 SHARE, 0.41, 0, 2, _AMOUNTS, f"{_AF}.af_cm.taux.enf3"),
    LawParameter("allowance_from_14", _ALLOWANCES,
                 Text("More for a child of 14 or over, but not for the older of two, share of the base",
                      "Majoration à partir de 14 ans, sauf pour l'aîné de deux enfants, part de la base"),
                 SHARE, 0.16, 0, 2, _AMOUNTS, f"{_AF}.af_maj.maj_age_deux_enfants.taux1"),
    LawParameter("allowance_at_20", _ALLOWANCES,
                 Text("Flat amount for a child of 20, from three children, share of the base",
                      "Forfait pour un enfant de 20 ans, dès trois enfants, part de la base"),
                 SHARE, 0.20234, 0, 2, _AMOUNTS,
                 f"{_AF}.af_maj.majoration_enfants.allocation_forfaitaire.taux"),
    LawParameter("allowance_ceiling_1", _ALLOWANCES,
                 Text("1st ceiling, before what is added for each child",
                      "1er plafond, avant ce qui s'ajoute par enfant"),
                 _INCOME, 56849, 0, 68000, _CEILINGS, f"{_AF}.af_cond_ress.plafond_tranche_1_base"),
    LawParameter("allowance_ceiling_2", _ALLOWANCES,
                 Text("2nd ceiling, before what is added for each child",
                      "2e plafond, avant ce qui s'ajoute par enfant"),
                 _INCOME, 79558, 68000, 1000000, _CEILINGS, f"{_AF}.af_cond_ress.plafond_tranche_2_base"),
    LawParameter("allowance_ceiling_per_child", _ALLOWANCES,
                 Text("Added to both ceilings for each child",
                      "Ce qui s'ajoute aux deux plafonds par enfant"),
                 _INCOME, 5684, 0, 50000, _CEILINGS,
                 f"{_AF}.af_cond_ress.majoration_plafond_par_enfant_supplementaire"),
    LawParameter("allowance_over_1", _ALLOWANCES,
                 Text("Share paid over the 1st ceiling", "Part versée au-dessus du 1er plafond"),
                 SHARE, 0.50, 0, 1, _SHARES_PAID, f"{_AF}.af_cm.modulation.taux_tranche_2"),
    LawParameter("allowance_over_2", _ALLOWANCES,
                 Text("Share paid over the 2nd ceiling", "Part versée au-dessus du 2e plafond"),
                 SHARE, 0.25, 0, 1, _SHARES_PAID, f"{_AF}.af_cm.modulation.taux_tranche_3"),
    LawParameter("supplement", _SUPPLEMENT,
                 Text("Amount, share of the monthly base", "Montant, part de la base mensuelle"),
                 SHARE, 0.4165, 0, 2, _AMOUNTS, f"{_CF}.cf_cm.complement_familial.taux_cf_base"),
    LawParameter("supplement_high", _SUPPLEMENT,
                 Text("Higher amount for the lowest incomes, share of the monthly base",
                      "Montant majoré pour les plus bas revenus, part de la base mensuelle"),
                 SHARE, 0.6248, 0, 2, _AMOUNTS, f"{_CF}.cf_cm.complement_familial.taux_cf_majore"),
    LawParameter("supplement_ceiling", _SUPPLEMENT,
                 Text("Ceiling, before what is added for children",
                      "Plafond, avant ce qui s'ajoute pour les enfants"),
                 _INCOME, 21199, 0, 200000, _CEILINGS, f"{_CF}.cf_plaf.plafond_ressources_0_enfant"),
    LawParameter("supplement_ceiling_two_incomes", _SUPPLEMENT,
                 Text("Added to the ceiling with two incomes, or one parent",
                      "Ce qui s'ajoute au plafond avec deux revenus, ou un seul parent"),
                 _INCOME, 8521, 0, 100000, _CEILINGS, f"{_CF}.cf_plaf.majoration.biactifs_isoles"),
    LawParameter("supplement_ceiling_high", _SUPPLEMENT,
                 Text("Ceiling of the higher amount, share of the other ceiling",
                      "Plafond du montant majoré, part de l'autre plafond"),
                 SHARE, 0.50, 0, 1, _CEILINGS, f"{_CF}.cf_plaf.plafond_cf_majore"),
    LawParameter("school_6_to_10", _SCHOOL,
                 Text("6 to 10 years, share of the monthly base", "6 à 10 ans, part de la base mensuelle"),
                 SHARE, 0.8972, 0, 5, _AMOUNTS, f"{_ARS}.ars_m.taux_primaire"),
    LawParameter("school_11_to_14", _SCHOOL,
                 Text("11 to 14 years, share of the monthly base", "11 à 14 ans, part de la base mensuelle"),
                 SHARE, 0.9467, 0, 5, _AMOUNTS, f"{_ARS}.ars_m.taux_college"),
    LawParameter("school_15_to_18", _SCHOOL,
                 Text("15 to 18 years, share of the monthly base", "15 à 18 ans, part de la base mensuelle"),
                 SHARE, 0.9795, 0, 5, _AMOUNTS, f"{_ARS}.ars_m.taux_lycee"),
    LawParameter("school_ceiling", _SCHOOL,
                 Text("Ceiling, before what is added for each child",
                      "Plafond, avant ce qui s'ajoute par enfant"),
                 _INCOME, 18998, 0, 200000, _CEILINGS, f"{_ARS}.ars_plaf.plafond_ressources"),
    LawParameter("school_ceiling_per_child", _SCHOOL,
                 Text("Added for each child, share of the ceiling",
                      "Ce qui s'ajoute par enfant, part du plafond"),
                 SHARE, 0.30, 0, 1, _CEILINGS, f"{_ARS}.ars_plaf.majoration_par_enf_supp"),
    LawParameter("baby", _BABY,
                 Text("Full amount, share of the monthly base. The other one is half of it",
                      "Taux plein, part de la base mensuelle. Le taux partiel en est la moitié"),
                 SHARE, 0.4165, 0, 2, _AMOUNTS,
                 f"{_PAJE}.paje_cm.montant.allocation_base_taux_plein.apres_2018.taux"),
    LawParameter("baby_ceiling_full", _BABY,
                 Text("Ceiling of the full amount, before what is added for children",
                      "Plafond du taux plein, avant ce qui s'ajoute pour les enfants"),
                 _INCOME, 21199, 0, 200000, _CEILINGS,
                 f"{_BORN_SINCE_2018}.taux_plein.plafond_ressources_0_enfant"),
    LawParameter("baby_ceiling_half", _BABY,
                 Text("Ceiling of half of it, before what is added for children",
                      "Plafond du taux partiel, avant ce qui s'ajoute pour les enfants"),
                 _INCOME, 25327, 0, 200000, _CEILINGS,
                 f"{_BORN_SINCE_2018}.taux_partiel.plafond_ressources_0_enfant"),
)  # fmt: skip
FAMILY_PARAMETERS = {parameter.name: parameter for parameter in _PARAMETERS}

WHY_NO_OTHER = Text(
    "Only the amounts and the ceilings of four benefits are simulated. The others, such as the aid for "
    "childcare (CMG) or for a child whose other parent does not pay (ASF), depend on what the population "
    "does not say",
    "Seuls les montants et les plafonds de quatre prestations sont simulés. Les autres, comme l'aide à la "
    "garde d'enfants (CMG) ou l'allocation de soutien familial (ASF), dépendent de ce que la population ne "
    "dit pas",
)
