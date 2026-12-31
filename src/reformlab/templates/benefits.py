# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The French benefits and income tax of 2026: what a family receives and pays, and what can be changed.

``benefit_amounts.json`` is the only list of the amounts: those of OpenFisca that were compared with an
official text, with this text. The ones that have a name can be changed. To open another one, add its line.
``tests/computation/test_benefit_amounts.py`` compares each of them with OpenFisca.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path
from typing import Any

from reformlab.templates.exceptions import PolicyError
from reformlab.templates.parameters import SHARE, LawParameter, check_changes
from reformlab.templates.tax_benefit import TAX_PARAMETERS
from reformlab.text import Text, number

#: The scale of this month is applied to a whole year.
MONTH = "2026-11"


@dataclass(frozen=True)
class Line:
    """An income, a benefit or a tax of a family. ``gap`` says where the figure is known to leave the law."""

    label: Text
    gap: Text | None = None


_BEFORE_CRDS = Text(
    "Too low by 0.5% of the family benefits, as we read the law: they are counted before the CRDS tax",
    "Trop bas de 0,5 % des prestations familiales, selon notre lecture de la loi : elles sont comptées avant "
    "la CRDS",
)

#: In the order a person reads them. ``income_tax`` is what the family pays, all others are what it receives.
LINES = {
    "net_wages": Line(Text("Net wages", "Salaires nets")),
    "net_pensions": Line(Text("Net pensions", "Retraites nettes")),
    "family_allowances": Line(
        Text("Family allowances", "Allocations familiales"),
        Text(
            "Two children of the same age, from 14: an increase of EUR 76.51 a month is missing",
            "Deux enfants du même âge, à partir de 14 ans : il manque une majoration de 76,51 € par mois",
        ),
    ),
    "family_supplement": Line(Text("Family supplement", "Complément familial")),
    "young_child": Line(Text("Young child allowance", "Allocation de base de la Paje")),
    "school_start": Line(
        Text("School start allowance", "Allocation de rentrée scolaire"),
        Text(
            "The law counts the age reached by 31 December, or by 31 January for a child of 5. Here, a child "
            "with a birthday before then receives the amount of the age that you give",
            "La loi compte l'âge atteint au 31 décembre, ou au 31 janvier pour un enfant de 5 ans. Ici, un "
            "enfant dont l'anniversaire tombe avant reçoit le montant de l'âge que vous donnez",
        ),
    ),
    "single_parent_support": Line(Text("Single-parent support", "Allocation de soutien familial")),
    "housing_aid": Line(
        Text("Housing aid", "Aide au logement"),
        Text(
            "An aid of 5 to 10 EUR a month is counted. The law does not pay it",
            "Une aide de 5 à 10 € par mois est comptée. La loi ne la verse pas",
        ),
    ),
    "rsa": Line(Text("Minimum income (RSA)", "RSA"), _BEFORE_CRDS),
    "activity_bonus": Line(Text("Activity bonus", "Prime d'activité"), _BEFORE_CRDS),
    "old_age_minimum": Line(
        Text("Old-age minimum income (Aspa)", "Minimum vieillesse (Aspa)"),
        Text(
            "With a wage: too high by up to 13 EUR a month for one person, 22 for two. The minimum wage of "
            "November is counted, and the law takes the one of 1 January",
            "Avec un salaire : trop haut de 13 € par mois au plus pour une personne, 22 pour deux. Le Smic "
            "de novembre est compté, et la loi prend celui du 1er janvier",
        ),
    ),
    "disability_aid": Line(
        Text("Disability allowance (AAH)", "Allocation aux adultes handicapés (AAH)"),
        Text(
            "Not checked with a wage, nor with a pension and a wage together: we found no published amount. "
            "Both are counted after the 10% deduction for costs, as we read the law",
            "Non vérifié avec un salaire, ni avec une pension et un salaire ensemble : nous n'avons trouvé "
            "aucun montant publié. Les deux sont comptés après la déduction de 10 % pour frais, selon notre "
            "lecture de la loi",
        ),
    ),
    "income_tax": Line(Text("Income tax", "Impôt sur le revenu")),
}

FILE = Path(__file__).with_name("benefit_amounts.json")
_UNITS = {
    "share": SHARE,
    "month": Text("EUR per month", "€ par mois"),
    "year": Text("EUR per year", "€ par an"),
    "hours": Text("hours of minimum wage per month", "heures de Smic par mois"),
    "age": Text("years old", "ans"),
    "times": Text("times the highest rent counted", "fois le loyer plafond"),
}
_WHY_NO_OTHER = Text(
    "Only the amounts compared with an official text can be changed. A rule that is not a number, such as "
    "who is entitled or which incomes count, cannot",
    "Seuls les montants comparés à un texte officiel peuvent être changés. Une règle qui n'est pas un "
    "nombre, comme qui a droit ou quels revenus comptent, ne le peut pas",
)
# The first must stay below the second: otherwise OpenFisca divides by zero, or pays two amounts at once.
_IN_ORDER = {
    "allowances_1st_ceiling": "allowances_2nd_ceiling",
    "bonus_individual_from": "bonus_individual_full_from",
    "housing_rent_middle_from": "housing_rent_high_from",
    **{f"housing_rent_too_high_zone_{zone}": f"housing_rent_no_aid_zone_{zone}" for zone in (1, 2, 3)},
}


@cache
def read_amounts() -> dict[str, Any]:
    """Return the sources, and the amounts with their value at each date."""
    amounts: dict[str, Any] = json.loads(FILE.read_text(encoding="utf-8"))
    return amounts


def in_force(official: Mapping[str, float]) -> float:
    """Return the value of ``MONTH`` among those of several dates."""
    return official[max(date for date in official if date <= f"{MONTH}-01")]


@cache
def monthly_minimum_wage() -> float:
    """Return the gross minimum wage of ``MONTH`` for a full-time job, in EUR."""
    path = "marche_travail.salaire_minimum.smic.smic_b_mensuel"
    return next(in_force(one["official"]) for one in read_amounts()["amounts"] if one["path"] == path)


@cache
def benefit_parameters() -> dict[str, LawParameter]:
    """Return what can be changed, by name, under the heading of its benefit or tax."""
    return {parameter.name: parameter for parameter in _parameters()}


def new_values(changes: Mapping[str, float]) -> dict[str, float]:
    """Return the new values by their place in OpenFisca, or refuse a wrong name, value or order."""
    parameters = benefit_parameters()
    check_changes(changes, parameters.values(), _WHY_NO_OTHER)
    for first, second in _IN_ORDER.items():
        one, other = parameters[first].label, parameters[second].label
        low, high = (changes.get(name, parameters[name].in_force) for name in (first, second))
        if low >= high:
            low_, high_ = number(low, ".12g"), number(high, ".12g")
            raise PolicyError(
                Text("Two limits are in the wrong order", "Deux limites sont dans le mauvais ordre"),
                Text(
                    f"'{one.en}' would be {low_.en}, and '{other.en}' {high_.en}. The first must be lower",
                    f"« {one.fr} » vaudrait {low_.fr}, et « {other.fr} » {high_.fr}. "
                    "Le premier doit être plus bas",
                ),
                Text(
                    f"Keep {first} below {second}, or change both",
                    f"Gardez {first} sous {second}, ou changez les deux",
                ),
                invalid_fields=(f"changes.{first}", f"changes.{second}"),
            )
    return {parameters[name].path: value for name, value in changes.items()}


def _parameters() -> Iterator[LawParameter]:
    of_the_tax = {parameter.path: parameter for parameter in TAX_PARAMETERS.values()}
    amounts = read_amounts()
    for one in amounts["amounts"]:
        value, source = in_force(one["official"]), amounts["sources"][one["source"]]
        if one["path"] in of_the_tax:
            group = LINES["income_tax"].label
            yield replace(of_the_tax[one["path"]], group=group, in_force=value, source=source)
        elif "name" in one:
            # OpenFisca divides by the highest rents counted: their lines give a lowest value above zero
            lowest, highest = sorted((one.get("lowest", 0), 10 * value))
            unit = _UNITS[one["unit"]]
            if unit is SHARE and value > 0:
                highest = max(1, highest)
            group, label = LINES[one["item"]].label, Text(**one["label"])
            yield LawParameter(one["name"], group, label, unit, value, lowest, highest, source, one["path"])
