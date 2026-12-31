# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The benefits of 2026 that OpenFisca holds, against the official texts: see ``design/benefits-2026.md``.

A new version of OpenFisca that changes one of these amounts fails here. Every official value was read in
the text that ``templates/benefit_amounts.json`` names beside it. The family cases (``-m integration``) are
computed by hand from the official scale, or printed by an official page; where OpenFisca differs, both
figures are kept, with the reason. If a version corrects a gap, the case fails: correct the page with it.
"""

from __future__ import annotations

from typing import Any, NamedTuple

import pytest
from openfisca_core.simulation_builder import SimulationBuilder
from openfisca_france import FranceTaxBenefitSystem

from reformlab.computation.openfisca_corrections import corrected
from reformlab.computation.tax_households import place_of
from reformlab.templates.benefits import read_amounts

_SHEETS = "https://www.service-public.gouv.fr/particuliers/vosdroits/"


@pytest.fixture(scope="module")
def france() -> Any:
    return corrected(FranceTaxBenefitSystem())


@pytest.mark.parametrize("line", read_amounts()["amounts"], ids=lambda line: line["path"])
def test_openfisca_holds_the_official_amount(france: Any, line: dict[str, Any]) -> None:
    parameter = place_of(france.parameters, line["path"])
    held = {date: parameter(date) for date in line["official"]}
    assert held == pytest.approx(line["official"]), read_amounts()["sources"][line["source"]]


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
        "baby, 22,000 in 2024", _earned_in_2024(22_000), ["2025-05-10"], _LODGED, "paje_nette_crds",
        198.16, 198.16, published="F2552",
    ),
    Case(
        "baby, 35,000 in 2024", _earned_in_2024(35_000), ["2025-05-10"], _LODGED, "paje_nette_crds",
        99.08, 99.08, published="F2552",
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
    # OpenFisca counts a tax as a negative amount, in whole euros as the State asks for it. The page has cents
    Case(
        name, [_adult(taxable / 0.9 / 12, taxable / 0.9 / 12) for taxable in incomes], _TWO[:children],
        _LODGED, "impot_revenu_restant_a_payer", -tax, -round(tax), "whole euros" if tax % 1 else "",
        published="F1419", period="2025",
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
            "foyers_fiscaux": {
                "tax": {
                    "declarants": names,
                    "personnes_a_charge": kids,
                    "caseT": {"2025": len(names) == 1 and bool(kids)},  # lone parent
                }
            },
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
    assert bool(case.gap) == (abs(case.law - case.openfisca) > 0.005), "a gap is written with its reason"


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
