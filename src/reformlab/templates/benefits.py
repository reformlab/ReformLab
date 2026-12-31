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

from reformlab.templates.parameters import SHARE, LawParameter
from reformlab.templates.tax_benefit import TAX_PARAMETERS
from reformlab.text import Text

#: The scale of this month is applied to a whole year.
MONTH = "2026-11"


@dataclass(frozen=True)
class Line:
    """An income, a benefit or a tax of a family.

    ``verified``: today's amount was compared with a published figure, for the families of
    ``validation/example_families/``. ``gap`` is what OpenFisca is known to compute otherwise than the law.
    """

    label: Text
    verified: bool = True
    gap: Text | None = None


#: In the order a person reads them. ``income_tax`` is what the family pays, all others are what it receives.
LINES = {
    "net_wages": Line(Text("Net wages", "Salaires nets")),
    "net_pensions": Line(Text("Net pensions", "Retraites nettes"), verified=False),
    "family_allowances": Line(
        Text("Family allowances", "Allocations familiales"),
        gap=Text(
            "Two children of 18 or 19 born in the same month: the law adds EUR 76.51 a month, not counted here",
            "Deux enfants de 18 ou 19 ans nés le même mois : la loi ajoute 76,51 € par mois, non comptés ici",
        ),
    ),
    "family_supplement": Line(Text("Family supplement", "Complément familial")),
    "young_child": Line(Text("Young child allowance", "Allocation de base de la Paje")),
    "school_start": Line(Text("School start allowance", "Allocation de rentrée scolaire")),
    "single_parent_support": Line(Text("Single-parent support", "Allocation de soutien familial")),
    "housing_aid": Line(
        Text("Housing aid", "Aide au logement"),
        gap=Text(
            "An aid of 5 to 10 EUR a month is counted here. The law does not pay it",
            "Une aide de 5 à 10 € par mois est comptée ici. La loi ne la verse pas",
        ),
    ),
    "rsa": Line(
        Text("Minimum income (RSA)", "RSA"),
        gap=Text(
            "With family allowances, up to EUR 1 a month too low: they are taken off before the CRDS tax",
            "Avec des allocations familiales, jusqu'à 1 € par mois de trop peu : elles sont retirées avant la "
            "CRDS",
        ),
    ),
    "activity_bonus": Line(
        Text("Activity bonus", "Prime d'activité"),
        gap=Text(
            "With family allowances, up to EUR 1 a month too low: they are taken off before the CRDS tax",
            "Avec des allocations familiales, jusqu'à 1 € par mois de trop peu : elles sont retirées avant la "
            "CRDS",
        ),
    ),
    "old_age_minimum": Line(Text("Old-age minimum income (Aspa)", "Minimum vieillesse (Aspa)")),
    "disability_aid": Line(Text("Disability allowance (AAH)", "Allocation aux adultes handicapés (AAH)")),
    "income_tax": Line(Text("Income tax", "Impôt sur le revenu"), verified=False),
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
WHY_NO_OTHER = Text(
    "Only the amounts compared with an official text can be changed. A rule that is not a number, such as who "
    "is entitled or which incomes count, cannot",
    "Seuls les montants comparés à un texte officiel peuvent être changés. Une règle qui n'est pas un nombre, "
    "comme qui a droit ou quels revenus comptent, ne le peut pas",
)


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


def _parameters() -> Iterator[LawParameter]:
    of_the_tax = {parameter.path: parameter for parameter in TAX_PARAMETERS.values()}
    amounts = read_amounts()
    for one in amounts["amounts"]:
        value, source = in_force(one["official"]), amounts["sources"][one["source"]]
        if one["path"] in of_the_tax:
            group = LINES["income_tax"].label
            yield replace(of_the_tax[one["path"]], group=group, in_force=value, source=source)
        elif "name" in one:
            lowest, highest = sorted((0, 10 * value))
            unit = _UNITS[one["unit"]]
            if unit is SHARE and value > 0:
                highest = max(1, highest)
            group, label = LINES[one["item"]].label, Text(**one["label"])
            yield LawParameter(one["name"], group, label, unit, value, lowest, highest, source, one["path"])
