# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The benefits of 2026 that OpenFisca holds, against the official texts: see ``design/benefits-2026.md``.

A new version of OpenFisca that changes one of these amounts fails here. Every official value was read
in the text named in ``SOURCES``. The family cases (``-m integration``) are computed by hand from the
official scale, or printed by an official page; where OpenFisca differs, both figures are kept, with the
reason. If a version corrects a gap, the case fails: correct the page with it.
"""

from __future__ import annotations

from functools import reduce
from typing import Any, NamedTuple

import pytest
from openfisca_core.simulation_builder import SimulationBuilder
from openfisca_france import FranceTaxBenefitSystem


class Source(NamedTuple):
    title: str
    date: str
    address: str


_LEGI = "https://echanges.dila.gouv.fr/OPENDATA/LEGI/"  # the codes in force on 8 November 2026
_JORF = "https://echanges.dila.gouv.fr/OPENDATA/JORF/"  # the Journal officiel
_SHEETS = "https://www.service-public.gouv.fr/particuliers/vosdroits/"
_BULLETIN = "https://bulletins-officiels.social.gouv.fr/sites/textes-officiels/files/"
SOURCES = {
    "ceilings": Source(
        "Instruction interministérielle n° DSS/2B/2025/177 relative à la revalorisation, au 1er janvier "
        "2026, des plafonds de ressources d'attribution de certaines prestations familiales",
        "2025-12-18",
        f"{_BULLETIN}2025-12/SFHS2535630J_0.pdf",
    ),
    "family": Source(
        "Instruction interministérielle n° DSS/2B/2026/46 relative à la revalorisation au 1er avril 2026 "
        "des prestations familiales",
        "2026-03-20",
        f"{_BULLETIN}2026-03/SFHS2607952J.pdf",
    ),
    "increase": Source(
        "Décret n° 2026-138 du 27 février 2026 portant à dix-huit ans l'âge de la majoration des allocations "
        "familiales (JORFTEXT000053594174), for children who turn 14 from 1 March 2026",
        "2026-02-28",
        _JORF,
    ),
    "april": Source(
        "Décrets n° 2026-220 (RSA, JORFTEXT000053733826), n° 2026-222 (prime d'activité, "
        "JORFTEXT000053733855) and n° 2026-229 (AAH, JORFTEXT000053734356) of 30 March 2026; the amounts "
        "before April are in the page of the ministry, solidarites.gouv.fr/"
        "revalorisation-annuelle-des-prestations-sociales-au-1er-avril-2026",
        "2026-03-31",
        _JORF,
    ),
    "rsa": Source(
        "Code de l'action sociale et des familles, articles R. 262-1 (LEGIARTI000031694448), "
        "R. 262-9 (LEGIARTI000048841599), R. 262-10-1 (LEGIARTI000029006452), "
        "R. 262-39 (LEGIARTI000020526072)",
        "2023-12-31",
        _LEGI,
    ),
    "activity": Source(
        "Code de la sécurité sociale, articles D. 843-1 (LEGIARTI000031673885), D. 843-2 "
        "(LEGIARTI000037873473, then LEGIARTI000053741714), D. 843-3 (LEGIARTI000051396704), "
        "R. 844-3 (LEGIARTI000048841687)",
        "2026-04-01",
        _LEGI,
    ),
    "old age": Source(
        "Circulaire Cnav 2025-29, Revalorisation à compter du 1er janvier 2026; age: code de la sécurité "
        "sociale, article R. 815-1 (LEGIARTI000047633276)",
        "2025-12-22",
        "https://legislation.lassuranceretraite.fr/Pdf/circulaire_cnav_2025_29_22122025.pdf",
    ),
    "wage": Source(
        "Salaire minimum interprofessionnel de croissance (Smic), Insee; décret n° 2025-1228 "
        "(JORFTEXT000053042520), arrêté du 22 mai 2026 (JORFTEXT000054126589), décret n° 2026-1082 "
        "(JORFTEXT000055143987)",
        "2026-12-03",
        "https://www.insee.fr/fr/statistiques/1375188",
    ),
    "housing": Source(
        "Arrêté du 27 septembre 2019 relatif au calcul des aides personnelles au logement et de la prime de "
        "déménagement, articles 6 to 16, versions of 10 September 2025 and 1 October 2026",
        "2026-10-01",
        _LEGI,
    ),
}

_START, _APRIL, _JUNE, _OCTOBER, _END = "2026-01-01", "2026-04-01", "2026-06-01", "2026-10-01", "2026-12-30"
_FAMILY = "prestations_sociales.prestations_familiales"
_AF, _CF = f"{_FAMILY}.prestations_generales.af", f"{_FAMILY}.prestations_generales.cf"
_ARS = f"{_FAMILY}.education_presence_parentale.ars"
_ASF = f"{_FAMILY}.education_presence_parentale.asf"
_PAJE = f"{_FAMILY}.petite_enfance.paje"
_MINIMA = "prestations_sociales.solidarite_insertion.minima_sociaux"
_RSA, _PPA = f"{_MINIMA}.rsa", f"{_MINIMA}.ppa"
_ASPA = "prestations_sociales.solidarite_insertion.minimum_vieillesse.aspa"
_AAH = "prestations_sociales.prestations_etat_de_sante.invalidite.aah"
_RENT = "prestations_sociales.aides_logement.allocations_logement.locatif"


def _always(values: dict[str, float], source: str) -> list[tuple[str, dict[str, float], str]]:
    """The same official value from the first to the last day of the comparison."""
    return [(path, {_START: value, _END: value}, source) for path, value in values.items()]


def _october(path: str, before: float, after: float) -> tuple[str, dict[str, float], str]:
    return (
        f"{_RENT}.formule.{path}",
        {_START: before, "2026-09-30": before, _OCTOBER: after, _END: after},
        "housing",
    )


#: One line per amount: its place in OpenFisca, the official value at each date, its source.
AMOUNTS: list[tuple[str, dict[str, float], str]] = [
    (f"{_FAMILY}.bmaf.bmaf", {_START: 474.37, _APRIL: 478.16, _END: 478.16}, "family"),
    *_always(
        {
            f"{_AF}.af_cm.taux.enf2": 0.32,
            f"{_AF}.af_cm.taux.enf3": 0.41,
            f"{_AF}.af_cm.modulation.taux_tranche_2": 0.5,
            f"{_AF}.af_cm.modulation.taux_tranche_3": 0.25,
            f"{_AF}.af_maj.maj_age_deux_enfants.taux1": 0.16,
            f"{_AF}.af_maj.majoration_enfants.allocation_forfaitaire.taux": 0.20234,
            f"{_CF}.cf_cm.complement_familial.taux_cf_base": 0.4165,
            f"{_CF}.cf_cm.complement_familial.taux_cf_majore": 0.6248,
            f"{_ARS}.ars_m.taux_primaire": 0.8972,
            f"{_ARS}.ars_m.taux_college": 0.9467,
            f"{_ARS}.ars_m.taux_lycee": 0.9795,
            f"{_ASF}.montant_asf.orphelin_assimile_seul_parent": 0.422,
            f"{_ASF}.montant_asf.orphelin_assimile_deux_parents": 0.5625,
            f"{_PAJE}.paje_cm.montant.allocation_base_taux_plein.apres_2018.taux": 0.4165,
            f"{_PAJE}.paje_cm.montant.allocation_base_taux_partiel": 0.20825,
            f"{_PAJE}.paje_cm2.montant.prime_naissance": 2.2975,
            f"{_PAJE}.paje_cm2.montant.prime_adoption": 4.595,
            f"{_PAJE}.paje_prepare.prestation_partagee_education_enfant.taux_plein": 0.9662,
            f"{_PAJE}.paje_prepare.prestation_partagee_education_enfant.taux_partiel_50": 0.6246,
            f"{_PAJE}.paje_prepare.prestation_partagee_education_enfant.taux_partiel_entre_50_80": 0.3603,
            f"{_PAJE}.paje_prepare.prepare_majoree.taux": 1.5793,
        },
        "family",
    ),
    (f"{_AF}.af_maj.maj_age_deux_enfants.age1", {_START: 14, "2026-03-01": 18, _END: 18}, "increase"),
    *_always(
        {
            f"{_AF}.af_cond_ress.plafond_tranche_1_base": 66_652,
            f"{_AF}.af_cond_ress.plafond_tranche_2_base": 93_276,
            f"{_AF}.af_cond_ress.majoration_plafond_par_enfant_supplementaire": 6_664,
            f"{_CF}.cf_plaf.plafond_ressources_0_enfant": 24_853,
            f"{_CF}.cf_plaf.majoration.deux_premiers_enf": 0.25,
            f"{_CF}.cf_plaf.majoration.troisieme_enf_et_plus": 0.3,
            f"{_CF}.cf_plaf.majoration.biactifs_isoles": 9_989,
            f"{_CF}.cf_plaf.plafond_ressources_majoration.couple_avec_1_revenu": 12_429,
            f"{_CF}.cf_plaf.plafond_ressources_majoration.biactifs_isoles": 4_995,
            f"{_ARS}.ars_plaf.plafond_ressources": 22_274,
            f"{_ARS}.ars_plaf.majoration_par_enf_supp": 0.3,
            f"{_PAJE}.paje_plaf.ne_adopte_apres_04_2018.taux_plein.plafond_ressources_0_enfant": 24_853,
            f"{_PAJE}.paje_plaf.ne_adopte_apres_04_2018.taux_plein.biactifs_parents_isoles": 9_989,
            f"{_PAJE}.paje_plaf.ne_adopte_apres_04_2018.taux_partiel.plafond_ressources_0_enfant": 29_694,
            f"{_PAJE}.paje_plaf.ne_adopte_apres_04_2018.taux_partiel.biactifs_parents_isoles": 11_936,
        },
        "ceilings",
    ),
    (f"{_RSA}.rsa_m.montant_de_base_du_rsa", {_START: 646.52, _APRIL: 651.69, _END: 651.69}, "april"),
    *_always(
        {
            f"{_RSA}.rsa_maj.maj_montant_max.couples_celibataire_avec_enfant": 0.5,
            f"{_RSA}.rsa_maj.maj_montant_max.couple_1_enfant_ou_2e_enfant": 0.3,
            f"{_RSA}.rsa_maj.maj_montant_max.par_enfant_supplementaire": 0.4,
            f"{_RSA}.rsa_maj.majoration_isolement_en_base_rsa.femmes_enceintes": 1.28412,
            f"{_RSA}.rsa_maj.majoration_isolement_en_base_rsa.par_enfant_a_charge": 0.42804,
            f"{_RSA}.rsa_maj.forfait_asf.taux1": 0.3,
            f"{_RSA}.rsa_maj.forfait_asf.taux2": 0.225,
            f"{_RSA}.rsa_maj.montant_minimum_verse": 6,
            f"{_RSA}.rsa_fl.forfait_logement.taux_1_personne": 0.12,
            f"{_RSA}.rsa_fl.forfait_logement.taux_2_personnes": 0.16,
            f"{_RSA}.rsa_fl.forfait_logement.taux_3_personnes_ou_plus": 0.165,
        },
        "rsa",
    ),
    (f"{_PPA}.pa_m.montant_de_base", {_START: 633.21, _APRIL: 638.28, _END: 638.28}, "april"),
    (
        f"{_PPA}.pa_m.bonification.taux_bonification_max",
        {_START: 0.29101, _APRIL: 0.377, _END: 0.377},
        "activity",
    ),
    (f"{_PPA}.pa_m.bonification.seuil_max_bonification", {_START: 120, _APRIL: 138, _END: 138}, "activity"),
    *_always(
        {
            f"{_PPA}.pa_m.majoration_ressources_revenus_activite": 0.5985,
            f"{_PPA}.pa_m.bonification.seuil_bonification": 59,
            f"{_PPA}.pa_m.majoration_montant_maximal.couples_seul_avec_enfant": 0.5,
            f"{_PPA}.pa_m.majoration_montant_maximal.couple_1_enfant_2e_enfant": 0.3,
            f"{_PPA}.pa_m.majoration_montant_maximal.par_enfant_supplementaire": 0.4,
            f"{_PPA}.pa_m.majoration_isolement.femmes_enceintes": 1.28412,
            f"{_PPA}.pa_m.majoration_isolement.par_enfant_charge": 0.42804,
            f"{_PPA}.pa_fl.taux_forfait_logement.foyer_1_personne": 0.12,
            f"{_PPA}.pa_fl.taux_forfait_logement.foyer_2_personnes": 0.16,
            f"{_PPA}.pa_fl.taux_forfait_logement.foyer_3_personnes": 0.165,
        },
        "activity",
    ),
    *_always(
        {
            f"{_ASPA}.montant_maximum_annuel.personnes_seules": 12_523.14,
            f"{_ASPA}.montant_maximum_annuel.couples": 19_442.21,
            f"{_ASPA}.plafond_ressources.personnes_seules": 12_523.14,
            f"{_ASPA}.plafond_ressources.couples": 19_442.21,
            f"{_ASPA}.age_min": 65,
        },
        "old age",
    ),
    (f"{_AAH}.montant", {_START: 1_033.32, _APRIL: 1_041.59, _END: 1_041.59}, "april"),
    (
        "marche_travail.salaire_minimum.smic.smic_b_horaire",
        {
            _START: 12.02,
            "2026-05-31": 12.02,
            _JUNE: 12.31,
            "2026-11-30": 12.31,
            "2026-12-01": 12.51,
            _END: 12.51,
        },
        "wage",
    ),
    (
        "marche_travail.salaire_minimum.smic.smic_b_mensuel",
        {_START: 1_823.03, _JUNE: 1_867.02, "2026-12-01": 1_897.35},
        "wage",
    ),
    *(
        _october(f"l_plafonds_loyers.par_zone.zone_{zone}.{size}", before, after)
        for zone, amounts in {
            1: ((333.14, 336.97), (401.78, 406.40), (454.10, 459.32), (65.89, 66.65)),
            2: ((290.34, 293.68), (355.38, 359.47), (399.89, 404.49), (58.21, 58.88)),
            3: ((272.12, 275.25), (329.88, 333.67), (369.88, 374.13), (53.01, 53.62)),
        }.items()
        for size, (before, after) in zip(
            ("personnes_seules", "couples", "un_enfant", "majoration_par_enf_supp"), amounts, strict=True
        )
    ),
    _october("c_forfait_charges.cas_general.cas_general", 60.59, 61.29),
    _october("c_forfait_charges.cas_general.majoration_par_enfant", 13.74, 13.90),
    _october("pp_particip_perso.p0_particip_min.p0_forfait", 39.56, 40.01),
    *_always(
        {
            f"{_RENT}.formule.pp_particip_perso.{path}": value
            for path, value in {
                "p0_particip_min.p0_taux": 0.085,
                "tp_taux.tf_taille_famille.metropole.personnes_isolees": 0.0283,
                "tp_taux.tf_taille_famille.metropole.couples_0_enfant": 0.0315,
                "tp_taux.tf_taille_famille.metropole.avec_1_enfant": 0.0270,
                "tp_taux.tf_taille_famille.metropole.avec_2_enfants": 0.0238,
                "tp_taux.tf_taille_famille.metropole.avec_3_enfants": 0.0201,
                "tp_taux.tf_taille_famille.metropole.avec_4_enfants": 0.0185,
                "tp_taux.tf_taille_famille.metropole.avec_5_enfants": 0.0179,
                "tp_taux.tf_taille_famille.metropole.avec_6_enfants": 0.0173,
                "tp_taux.tf_taille_famille.metropole.maj_par_enf_supp": -0.0006,
                "tp_taux.tl_loyer.taux.tl_taux_2": 0.0045,
                "tp_taux.tl_loyer.taux.tl_taux_3": 0.0068,
                "tp_taux.tl_loyer.seuils.seuil_1": 0.45,
                "tp_taux.tl_loyer.seuils.seuil_2": 0.75,
                "r0_abattement.cas_general.taux_seul": 5_235,
                "r0_abattement.cas_general.taux_couple": 7_501,
                "r0_abattement.cas_general.taux1pac": 8_947,
                "r0_abattement.cas_general.taux2pac": 9_148,
                "r0_abattement.cas_general.taux3pac": 9_498,
                "r0_abattement.cas_general.taux4pac": 9_851,
                "r0_abattement.cas_general.taux5pac": 10_202,
                "r0_abattement.cas_general.taux6pac": 10_554,
                "r0_abattement.cas_general.taux_pac_supp": 346,
            }.items()
        },
        "housing",
    ),
    *_always(
        {
            f"{_RENT}.coefficients_degressivite_suppression.zone_1.degressivite": 3.4,
            f"{_RENT}.coefficients_degressivite_suppression.zone_1.suppression": 4,
            f"{_RENT}.coefficients_degressivite_suppression.zone_2.degressivite": 2.5,
            f"{_RENT}.coefficients_degressivite_suppression.zone_2.suppression": 3.1,
            f"{_RENT}.coefficients_degressivite_suppression.zone_3.degressivite": 2.5,
            f"{_RENT}.coefficients_degressivite_suppression.zone_3.suppression": 3.1,
            f"{_RENT}.seuils_minimum_versement.non_apl": 10,
            f"{_RENT}.seuils_minimum_versement.apl": 0,
            f"{_RENT}.minoration_forfaitaire": 5,
        },
        "housing",
    ),
]


@pytest.fixture(scope="module")
def france() -> Any:
    return FranceTaxBenefitSystem()


@pytest.mark.parametrize(("path", "official", "source"), AMOUNTS, ids=[line[0] for line in AMOUNTS])
def test_openfisca_holds_the_official_amount(
    france: Any, path: str, official: dict[str, float], source: str
) -> None:
    parameter = reduce(lambda node, name: node.children[name], path.split("."), france.parameters)
    held = {date: parameter(date) for date in official}
    assert held == pytest.approx(official), f"{SOURCES[source].title}, {SOURCES[source].address}"


# Family cases. Mainland France, everyone French, no savings. Pay is the net social amount, the same
# every month unless said; `taxed` is the monthly pay before the 10 % deduction for work expenses.

_MONTHS = [f"{year}-{month:02d}" for year in range(2022, 2027) for month in range(1, 13)]


def _every(value: Any) -> dict[str, Any]:
    return dict.fromkeys(_MONTHS, value)


def _adult(net: float = 0, taxed: float = 0, born: str = "1986-01-15", **more: Any) -> dict[str, Any]:
    return {
        "date_naissance": {"ETERNITY": born},
        "salaire_net": _every(net),
        "salaire_imposable": _every(taxed),
        **{name: _every(value) for name, value in more.items()},
    }


def _tenant(rent: float, zone: int) -> dict[str, Any]:
    return {
        "loyer": _every(rent),
        "statut_occupation_logement": _every("locataire_vide"),
        "zone_apl": _every(f"zone_{zone}"),
    }


_LODGED: dict[str, Any] = {"statut_occupation_logement": _every("loge_gratuitement")}


class Case(NamedTuple):
    name: str
    adults: list[dict[str, Any]]
    children: list[str]  # dates of birth
    home: dict[str, Any]
    variable: str
    law: float  # by hand from the official scale, or published
    openfisca: float
    gap: str = ""  # why the two differ
    published: str = ""  # the official page that prints the figure of the law
    family: dict[str, Any] = {}
    period: str = "2026-11"


_ALONE, _COUPLE = [_adult()], [_adult(), _adult()]
_TWO = ["2018-03-10", "2021-05-10"]
_WAGE, _PART_TIME = [_adult(1500, 1550)], [_adult(900, 930)]
_FALL = [
    {**_adult(1500, 1550), "salaire_net": {month: 1000 if month >= "2026-08" else 1500 for month in _MONTHS}}
]


def _earned_in_2024(resources: float, net: float = 1500) -> list[dict[str, Any]]:
    """A couple with one pay; family benefits read the resources of two years before."""
    return [_adult(net, resources / 0.9 / 12), _adult()]


def _retired(pension: float) -> dict[str, Any]:
    return _adult(
        born="1956-01-15", retraite_nette=pension, retraite_brute=pension, retraite_imposable=pension
    )


_AID = "aide_logement_montant"
_NET = "the law takes off the family allowances paid, after CRDS; OpenFisca takes them before"
CASES = [
    Case(
        "alone, no income, no housing aid", _ALONE, [], _tenant(400, 2), "rsa", 651.69, 651.69,
        published="F19778", family={"aide_logement": _every(0)},
    ),
    Case("alone, no income", _ALONE, [], _tenant(400, 2), "rsa", 573.49, 573.49),
    Case("alone, no income", _ALONE, [], _tenant(400, 2), _AID, 308, 308),
    Case(
        "couple, two children, no income", _COUPLE, _TWO, _tenant(600, 2), "rsa", 1022.75, 1021.99, _NET,
        published="F19778",
    ),
    Case("couple, two children, no income", _COUPLE, _TWO, _tenant(600, 2), _AID, 498, 498),
    Case("lone parent, child of 5, no income", _ALONE, _TWO[1:], _tenant(450, 2), "rsa", 713.54, 713.54),
    Case("lone parent, child of 5, no income", _ALONE, _TWO[1:], _tenant(450, 2), _AID, 431, 431),
    Case("alone, 900 a month, zone 1", _PART_TIME, [], _tenant(650, 1), "ppa", 243.32, 243.32),
    Case("alone, 900 a month, zone 1", _PART_TIME, [], _tenant(650, 1), _AID, 194, 194),
    Case("alone, 1,500 a month", _WAGE, [], _tenant(400, 2), "ppa", 227.48, 227.48),
    Case(
        "couple, two children, 1,500 a month", [*_WAGE, _adult()], _TWO, _tenant(600, 2),
        "ppa", 587.77, 587.0, _NET,
    ),
    Case(
        "couple, two children, 1,500 a month", [*_WAGE, _adult()], _TWO, _tenant(600, 2),
        _AID, 293, 293,
    ),
    Case(
        "three children, 87,000 in 2024", _earned_in_2024(87_000), ["2013-05-10", "2016-05-10", "2019-05-10"],
        _LODGED, "af_nettes_crds", 317.65, 317.82, "the page counts the amounts after CRDS", "F13213",
    ),
    Case(
        "three children, 24,300 in 2024", _earned_in_2024(24_300), ["2014-05-10", "2018-05-10", "2022-05-10"],
        _LODGED, "cf_net_crds", 198.16, 198.16, published="F13214",
    ),
    Case(
        "second child of 15, born before March 2012", _earned_in_2024(20_000), ["2009-03-10", "2011-03-10"],
        _LODGED, "af", 229.52, 229.52,
    ),
    Case(
        "second child of 14, born after March 2012", _earned_in_2024(20_000), ["2009-03-10", "2012-05-10"],
        _LODGED, "af", 153.01, 153.01,
    ),
    Case(
        "baby, 22,000 in 2024", _earned_in_2024(22_000), ["2025-05-10"], _LODGED, "paje_base", 199.15, 199.15,
    ),
    Case(
        "children of 7 and 12, 20,000 in 2024", _earned_in_2024(20_000), ["2019-05-10", "2014-05-10"],
        _LODGED, "ars_nette_crds", 877.28, 877.28, published="F1878", period="2026",
    ),
    Case("pension of 800", [_retired(800)], [], _LODGED, "aspa", 243.59, 243.59, published="F16871"),
    Case(
        "couple, pension of 1,000", [_retired(1000), _retired(0)], [], _LODGED, "aspa", 620.18, 620.18,
        published="F16871",
    ),
    Case(
        "disabled, no income", [_adult(taux_incapacite=0.85)], [], _LODGED, "aah", 1041.59, 1041.59,
        published="F12242",
    ),
    Case(
        "pay falls from 1,500 to 1,000 in August", _FALL, [], _tenant(400, 2), "ppa", 278.83, 304.51,
        "the law reads July to September, OpenFisca August to October",
    ),
    Case(
        "the same, read on the months of the law", _FALL, [], _tenant(400, 2), "ppa", 278.83, 278.83,
        family={"departement_experimentation_rsa": _every(True)},
    ),
    Case(
        "twins of 18", _earned_in_2024(20_000), ["2008-03-10", "2008-03-10"], _LODGED, "af", 229.52, 153.01,
        "no increase for age for two children of the same age",
    ),
    Case(
        "a very small aid", [_adult(1375, 14_900 / 0.9 / 12)], [], _tenant(400, 2), _AID, 0, 6,
        "OpenFisca checks the minimum of 10 euros before taking off 5",
    ),
]  # fmt: skip


# Income tax paid in 2026 on the incomes of 2025: taxable income of each adult, children, tax a year.
_TAXES = [
    ("alone, 30,000", [30_000], 0, 2103.99),
    ("couple, 60,000", [30_000, 30_000], 0, 4207.98),
    ("couple, 90,000", [45_000, 45_000], 0, 13_207.98),
    ("couple, one child, 60,000", [30_000, 30_000], 1, 3410),
    ("couple, one child, 90,000", [45_000, 45_000], 1, 11_400.98),
    # The page prints the tax before the discount on low taxes: 2,772, 748 and 110. Taken off by hand:
    # 1,483 - 45.25 % x 2,772, then 897 - 45.25 % x 748, then more than the tax itself
    ("couple, two children, 60,000", [30_000, 30_000], 2, 2543.33),
    ("couple, two children, 90,000", [45_000, 45_000], 2, 9593.98),
    ("lone parent of one, 30,000", [30_000], 1, 189.47),
    ("lone parent of two, 30,000", [30_000], 2, 0),
    # Page F34328: 1,400 before the discount and 1,136.50 after, 2,800 and 2,584 for a couple
    ("alone, 1,400 before the discount", [24_327.27], 0, 1136.5),
    ("couple, 2,800 before the discount", [24_327.27, 24_327.27], 0, 2584),
]
CASES += [
    # OpenFisca counts a tax as a negative amount
    Case(
        name, [_adult(taxable / 0.9 / 12, taxable / 0.9 / 12) for taxable in incomes], _TWO[:children],
        _LODGED, "impot_revenu_restant_a_payer", -tax, -tax, published="F1419", period="2025",
    )
    for name, incomes, children, tax in _TAXES
]  # fmt: skip


@pytest.mark.integration
@pytest.mark.parametrize("case", CASES, ids=[f"{case.variable}: {case.name}" for case in CASES])
def test_a_family_case_is_the_one_of_the_law(france: Any, case: Case) -> None:
    adults = {f"adult{i}": adult for i, adult in enumerate(case.adults)}
    children = {f"child{i}": {"date_naissance": {"ETERNITY": born}} for i, born in enumerate(case.children)}
    names, kids = list(adults), list(children)
    simulation = SimulationBuilder().build_from_entities(
        france,
        {
            "individus": {**adults, **children},
            "familles": {"family": {"parents": names, "enfants": kids, **case.family}},
            "foyers_fiscaux": {"tax": {"declarants": names, "personnes_a_charge": kids}},
            "menages": {
                "home": {
                    "personne_de_reference": names[:1],
                    "conjoint": names[1:],
                    "enfants": kids,
                    **case.home,
                }
            },
        },
    )
    result = float(simulation.calculate(case.variable, case.period)[0])
    assert result == pytest.approx(case.openfisca, abs=0.015), _SHEETS + case.published
    assert bool(case.gap) == (abs(case.law - case.openfisca) > 0.015), "a gap is written with its reason"


@pytest.mark.integration
def test_the_example_of_the_ministry_for_housing(france: Any) -> None:
    """Two parents, two children, zone 2, rent 500, resources 11,500, January 2024: 406 euros.

    Les aides personnelles au logement, éléments de calcul, April 2024, section 3.1.6:
    https://www.ecologie.gouv.fr/sites/default/files/documents/Brochure-bareme-2024-APL.pdf
    """
    month = "2024-01"
    simulation = SimulationBuilder().build_from_entities(
        france,
        {
            "individus": {"a": {}, "b": {}, "c": {"age": {month: 6}}, "d": {"age": {month: 9}}},
            "familles": {
                "f": {
                    "parents": ["a", "b"],
                    "enfants": ["c", "d"],
                    "aide_logement_base_ressources": {month: 11_500},
                }
            },
            "foyers_fiscaux": {"t": {"declarants": ["a", "b"], "personnes_a_charge": ["c", "d"]}},
            "menages": {
                "m": {
                    "personne_de_reference": ["a"],
                    "conjoint": ["b"],
                    "enfants": ["c", "d"],
                    "loyer": {month: 500},
                    "statut_occupation_logement": {month: "locataire_vide"},
                    "zone_apl": {month: "zone_2"},
                }
            },
        },
    )
    assert simulation.calculate("aide_logement_montant", month)[0] == 406
