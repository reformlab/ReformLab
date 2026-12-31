# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a family that a user describes receives and pays, before and after a change of the law.

OpenFisca computes all the families in one simulation, once for each law. Their situation is the same every
month since the end of ``_YEARS_BEFORE``: a benefit reads the incomes of the months or of the year before.
Amounts are in EUR per month. What is paid or asked for once a year is divided by twelve.
"""

from __future__ import annotations

import gc
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

import numpy as np
import pyarrow as pa

from reformlab.computation.exceptions import ApiMappingError
from reformlab.computation.tax_households import place_of, with_changes
from reformlab.templates.benefits import (
    LINES,
    MONTH,
    WHY_NO_OTHER,
    benefit_parameters,
    monthly_minimum_wage,
)
from reformlab.templates.parameters import check_changes
from reformlab.text import Text, number

Home = Literal["tenant", "owner", "lodged"]
Varied = Literal["wage", "rent", "children"]

MOST_FAMILIES = 4
MOST_CHILDREN = 10
HIGHEST_INCOME = 25_000  # above, taxes on very high incomes start, and nothing here was compared with them
HIGHEST_RENT = 5_000
AGE_OF_ADDED_CHILDREN = 10

_YEARS_BEFORE = 4
_MONTHS_BEFORE = 3
_HOMES = {"tenant": "locataire_vide", "owner": "proprietaire", "lodged": "loge_gratuitement"}
_ROLES = {
    "famille": ("demandeur", "conjoint", "enfant"),
    "foyer_fiscal": ("declarant_principal", "conjoint", "personne_a_charge"),
    "menage": ("personne_de_reference", "conjoint", "enfant"),
}
# The variables of OpenFisca, after the CRDS tax. School start is paid in September, for the year.
_BY_MONTH = {
    "net_wages": "salaire_net",
    "net_pensions": "retraite_nette",
    "family_allowances": "af_nettes_crds",
    "family_supplement": "cf_net_crds",
    "young_child": "paje_nette_crds",
    "single_parent_support": "asf_nette_crds",
    "housing_aid": "aide_logement_montant",
    "rsa": "rsa",
    "activity_bonus": "ppa_nette_crds",
    "old_age_minimum": "aspa",
    "disability_aid": "aah",
}


@dataclass(frozen=True)
class Adult:
    """``wage`` and ``pension`` are gross, in EUR per month. ``disabled``: with a rate of 80 % or more."""

    age: int = 40
    wage: float = 0
    pension: float = 0
    disabled: bool = False


@dataclass(frozen=True)
class Family:
    """One or two adults who declare their taxes together, the ages of their children, and their home."""

    adults: tuple[Adult, ...] = (Adult(),)
    children: tuple[int, ...] = ()
    home: Home = "tenant"
    rent: float = 0
    zone: int = 2


def check_families(families: Sequence[Family]) -> None:
    """Refuse a family that the benefits cannot be computed for, and say why."""
    if not 1 <= len(families) <= MOST_FAMILIES:
        raise ApiMappingError(
            Text(f"{len(families)} families cannot be compared", f"{len(families)} familles : c'est impossible"),
            Text(f"One to {MOST_FAMILIES} are computed together", f"On en calcule une à {MOST_FAMILIES} ensemble"),
            Text(f"Describe one to {MOST_FAMILIES} families", f"Décrivez une à {MOST_FAMILIES} familles"),
        )
    for rank, family in enumerate(families, 1):
        for why, fix in _problems(family):
            what = Text(f"Family {rank} cannot be computed", f"La famille {rank} ne peut pas être calculée")
            raise ApiMappingError(what, why, fix)


def _problems(family: Family) -> list[tuple[Text, Text]]:
    found = []
    if not 1 <= len(family.adults) <= 2:
        found.append(
            (
                Text(f"It has {len(family.adults)} adults", f"Elle a {len(family.adults)} adultes"),
                Text("Give one or two adults", "Donnez un ou deux adultes"),
            )
        )
    if older := [age for age in family.children if age >= 20]:
        found.append(
            (
                Text(
                    f"A person of {older[0]} is not a child here: family allowances stop at 20, and each benefit "
                    "counts this person in its own way",
                    f"Une personne de {older[0]} ans n'est pas un enfant ici : les allocations familiales "
                    "s'arrêtent à 20 ans, et chaque prestation compte cette personne à sa façon",
                ),
                Text(
                    "Describe this person as another family, with their own income and home",
                    "Décrivez cette personne comme une autre famille, avec son revenu et son logement",
                ),
            )
        )
    if len(family.children) > MOST_CHILDREN or any(age < 0 for age in family.children):
        found.append(
            (
                Text("The ages of the children are wrong", "Les âges des enfants sont faux"),
                Text(
                    f"Give up to {MOST_CHILDREN} ages from 0 to 19",
                    f"Donnez jusqu'à {MOST_CHILDREN} âges, de 0 à 19",
                ),
            )
        )
    for adult in family.adults:
        if not 18 <= adult.age <= 110:
            found.append(
                (
                    Text(f"An adult is {adult.age} years old", f"Un adulte a {adult.age} ans"),
                    Text("Give an age from 18 to 110", "Donnez un âge de 18 à 110 ans"),
                )
            )
        # `not` also refuses what is not a number
        if not (min(adult.wage, adult.pension) >= 0 and adult.wage + adult.pension <= HIGHEST_INCOME):
            most = number(HIGHEST_INCOME, ",.0f")
            found.append(
                (
                    Text(
                        f"The wage and the pension of an adult are negative, or above EUR {most.en} a month",
                        f"Le salaire et la retraite d'un adulte sont négatifs, ou dépassent {most.fr} € par mois",
                    ),
                    Text(
                        "Correct them: they are gross, for one month",
                        "Corrigez-les : ils sont bruts, pour un mois",
                    ),
                )
            )
    if not 0 <= family.rent <= HIGHEST_RENT:
        most = number(HIGHEST_RENT, ",.0f")
        found.append(
            (
                Text("The rent is wrong", "Le loyer est faux"),
                Text(f"Give 0 to EUR {most.en} a month", f"Donnez de 0 à {most.fr} € par mois"),
            )
        )
    if family.home != "tenant" and family.rent:
        found.append(
            (
                Text("It pays a rent and is not a tenant", "Elle paie un loyer sans être locataire"),
                Text("Remove the rent, or choose tenant", "Retirez le loyer, ou choisissez locataire"),
            )
        )
    if family.zone not in (1, 2, 3):
        found.append(
            (
                Text(f"There is no housing zone {family.zone}", f"Il n'y a pas de zone {family.zone}"),
                Text("Choose zone 1, 2 or 3", "Choisissez la zone 1, 2 ou 3"),
            )
        )
    return found


def points_of(varied: Varied) -> list[float]:
    """Return the values that a curve goes through."""
    if varied == "wage":
        return [float(value) for value in np.linspace(0, 3 * monthly_minimum_wage(), 61)]
    return list(range(0, 1501, 25)) if varied == "rent" else list(range(6))


def with_value(family: Family, varied: Varied, value: float) -> Family:
    """Return the same family with another wage of the first adult, rent or number of children."""
    if varied == "wage":
        return replace(family, adults=(replace(family.adults[0], wage=value), *family.adults[1:]))
    if varied == "rent":
        if family.home != "tenant":
            raise ApiMappingError(
                Text("The rent cannot vary", "Le loyer ne peut pas varier"),
                Text("A family is not a tenant", "Une famille n'est pas locataire"),
                Text("Vary the wage, or compare tenants", "Faites varier le salaire, ou comparez des locataires"),
            )
        return replace(family, rent=value)
    added = (AGE_OF_ADDED_CHILDREN,) * int(value)
    return replace(family, children=(*family.children, *added)[: int(value)])


def compare(
    law: Any,
    families: Sequence[Family],
    changes: Mapping[str, float],
    varied: Varied | None = None,
) -> tuple[pa.Table, pa.Table | None]:
    """Compute families with the law in force and with these changes.

    Returns:
        A row per family as it was described, and with ``varied`` a second table with a row per family and
        value. Each benefit has a column, and a second one that ends with ``_after`` if something changes.
        In a curve of the wage, ``kept`` is what is left of one more euro of net wage, up to the next row.
    """
    check_families(families)
    check_changes(changes, benefit_parameters().values(), WHY_NO_OTHER)
    points = points_of(varied) if varied else []
    moved = [with_value(family, varied, value) for family in families for value in points if varied]
    everyone = [*families, *moved]
    values = {benefit_parameters()[name].path: value for name, value in changes.items()}
    columns = amounts(lasting(law, MONTH, {}), everyone, MONTH)
    if values:
        after = amounts(lasting(law, MONTH, values), everyone, MONTH)
        columns |= {f"{name}_after": after[name] for name in after}
    first = {"family": np.arange(1, len(families) + 1)}
    described = pa.table(first | {name: values[: len(families)] for name, values in columns.items()})
    if not varied:
        return described, None
    curve = {name: values[len(families) :] for name, values in columns.items()}
    if varied == "wage":
        curve |= {f"kept{end}": _kept(curve, end, len(points)) for end in ("", "_after") if f"rsa{end}" in curve}
    place = {
        "family": np.repeat(np.arange(1, len(families) + 1), len(points)),
        varied: np.tile(points, len(families)),
    }
    return described, pa.table(place | curve)


def _kept(curve: Mapping[str, np.ndarray], end: str, points: int) -> pa.Array:
    """Return the rise of disposable income for each euro of net wage, up to the next point."""
    income, wage = (curve[f"{name}{end}"].reshape(-1, points) for name in ("disposable_income", "net_wages"))
    kept = np.diff(income, append=np.nan) / np.diff(wage, append=np.nan)
    return pa.array(kept.ravel(), from_pandas=True)  # nothing after the last point


def lasting(law: Any, month: str, changes: Mapping[str, float]) -> Any:
    """Return the law as if the benefits had always had the scale of this month, with these changes.

    A benefit reads what the family received in the months before. Without this, the housing aid of August,
    with its old scale, would count in the activity bonus of November.
    """
    from openfisca_core.parameters import Parameter, ParameterScale

    values = {}
    for name in ("prestations_sociales", "marche_travail.salaire_minimum"):
        for one in place_of(law.parameters, name).get_descendants():
            brackets = one.brackets if isinstance(one, ParameterScale) else []
            for part in [one, *(child for bracket in brackets for child in bracket.children.values())]:
                if isinstance(part, Parameter) and isinstance(value := part(f"{month}-01"), int | float):
                    values[part.name] = value
    year = int(month[:4])
    return with_changes(law, values | {**changes}, year - _YEARS_BEFORE, year)


def amounts(law: Any, families: Sequence[Family], month: str) -> dict[str, np.ndarray]:
    """Return the lines of ``LINES`` and the disposable income of each family, with the scale of a month."""
    year = int(month[:4])
    simulation, of_person = _simulation(law, families, year)

    def of_families(variable: str, period: str) -> np.ndarray:
        values = np.asarray(simulation.calculate(variable, period), dtype=float)
        if law.variables[variable].entity.is_person:
            return np.bincount(of_person, weights=values, minlength=len(families))
        return values

    # Housing aid counts the income of a family unless it received the RSA the month before, and the RSA
    # counts the housing aid. OpenFisca only finds both if it starts with the first months
    for before in range(_MONTHS_BEFORE, 0, -1):
        past = str(np.datetime64(month) - before)
        simulation.calculate("aide_logement_montant", past)
        simulation.calculate("rsa", past)
    found = {name: of_families(variable, month) for name, variable in _BY_MONTH.items()}
    last_september = year if month[5:] >= "09" else year - 1
    found["school_start"] = of_families("ars_nette_crds", str(last_september)) / 12
    # OpenFisca counts what people receive: a tax is negative, and minus zero is zero
    found["income_tax"] = 0.0 - of_families("impot_revenu_restant_a_payer", str(year - 1)) / 12
    received = sum(values for name, values in found.items() if name != "income_tax")
    gc.collect()  # a simulation of OpenFisca refers to itself
    return {name: found[name] for name in LINES} | {"disposable_income": received - found["income_tax"]}


def _simulation(law: Any, families: Sequence[Family], year: int) -> tuple[Any, np.ndarray]:
    """Give the families to OpenFisca, and return the family of each person beside the simulation."""
    from openfisca_core.simulation_builder import SimulationBuilder

    persons = [
        (place, rank, person)
        for place, family in enumerate(families)
        for rank, person in enumerate([*family.adults, *family.children])
    ]
    of_person = np.array([place for place, _, _ in persons])
    # Their place among the roles: the first adult, the second one, a child
    roles = [min(rank, 1) if isinstance(person, Adult) else 2 for _, rank, person in persons]
    adults = [person if isinstance(person, Adult) else Adult() for _, _, person in persons]
    ages = [person.age if isinstance(person, Adult) else person for _, _, person in persons]

    builder = SimulationBuilder()
    builder.create_entities(law)
    builder.declare_person_entity(law.person_entity.key, np.arange(len(persons)))
    for group, names in _ROLES.items():
        entity = builder.declare_entity(group, np.arange(len(families)))
        builder.join_with_persons(entity, of_person, np.array(names)[roles])
    simulation = builder.build(law)

    def one_of(variable: str, values: Sequence[str]) -> np.ndarray:
        encoded: np.ndarray = law.variables[variable].possible_values.encode(np.array(values))
        return encoded

    # Everyone was born on 1 January: they have the same age all year long
    born = np.array([f"{year - age}-01-01" for age in ages], dtype="datetime64[D]")
    simulation.set_input("date_naissance", "ETERNITY", born)
    every_month = {
        "salaire_de_base": np.array([adult.wage for adult in adults]),
        "retraite_brute": np.array([adult.pension for adult in adults]),
        "taux_incapacite": np.array([0.8 if adult.disabled else 0 for adult in adults]),
        "loyer": np.array([family.rent for family in families]),
        "statut_occupation_logement": one_of(
            "statut_occupation_logement", [_HOMES[family.home] for family in families]
        ),
        "zone_apl": one_of("zone_apl", [f"zone_{family.zone}" for family in families]),
    }
    every_year = {
        "caseT": np.array([len(family.adults) == 1 and bool(family.children) for family in families]),
        "caseP": np.array([family.adults[0].disabled for family in families]),
        "caseF": np.array([len(family.adults) == 2 and family.adults[1].disabled for family in families]),
    }
    for one in range(year - _YEARS_BEFORE, year + 1):
        for name, values in every_year.items():
            simulation.set_input(name, str(one), values)
        for month in range(1, 13):
            for name, values in every_month.items():
                simulation.set_input(name, f"{one}-{month:02d}", values)
    return simulation, of_person
