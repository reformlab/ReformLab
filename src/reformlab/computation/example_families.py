# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a family that a user describes receives and pays, before and after a change of the law.

OpenFisca computes all the families in one simulation, once for each law. Their situation is the same every
month since the end of ``_YEARS_BEFORE``: a benefit reads the incomes of the months or of the year before.
Amounts are in EUR per month. What is paid or asked for once a year is divided by twelve.
"""

from __future__ import annotations

import gc
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

import numpy as np
import pyarrow as pa

from reformlab.computation.exceptions import ApiMappingError
from reformlab.computation.tax_households import place_of, with_changes
from reformlab.templates.benefits import LINES, MONTH, monthly_minimum_wage, new_values
from reformlab.text import Text, number

Home = Literal["tenant", "owner", "lodged"]
Varied = Literal["wage", "rent", "children"]

MOST_FAMILIES = 4
MOST_CHILDREN = 10
HIGHEST_INCOME = 25_000  # above, taxes on very high incomes start, and nothing here was compared with them
HIGHEST_RENT = 5_000
AGE_OF_ADDED_CHILDREN = 10

_ADULTS = Text("Give one or two adults", "Donnez un ou deux adultes")
_GROWN_UP = Text(
    "Describe this person as another family, with their own income and home",
    "Décrivez cette personne comme une autre famille, avec son revenu et son logement",
)
_CHILDREN = Text(
    f"Give up to {MOST_CHILDREN} ages from 0 to 19", f"Donnez jusqu'à {MOST_CHILDREN} âges, de 0 à 19"
)
_AGE = Text("Give an age from 18 to 110", "Donnez un âge de 18 à 110 ans")
_INCOME = Text(
    f"The income of an adult is negative, or above {number(HIGHEST_INCOME, ',.0f').en} EUR a month",
    f"Le revenu d'un adulte est négatif, ou dépasse {number(HIGHEST_INCOME, ',.0f').fr} € par mois",
)
_RENT = Text(
    f"Give 0 to {number(HIGHEST_RENT, ',.0f').en} EUR a month",
    f"Donnez de 0 à {number(HIGHEST_RENT, ',.0f').fr} € par mois",
)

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


#: What a person has to know to read the figures, said once.
LIMITS = (
    Text(
        "A family that you describe, which asks for all it is entitled to. This is neither a cost nor the "
        "average of families",
        "Une famille que vous décrivez, qui demande tout ce à quoi elle a droit. Ce n'est ni un coût, ni la "
        "moyenne des familles",
    ),
    Text(
        "The scale is the one of November 2026, as if benefits had always had it. The family has the same "
        "life every month, and everyone was born on 1 January. School start is paid once a year, and the "
        "income tax is the one of 2026 on the incomes of 2025: both are divided by twelve",
        "Le barème est celui de novembre 2026, comme si les prestations l'avaient toujours eu. La famille a "
        "la même vie tous les mois, et chacun est né un 1er janvier. La rentrée scolaire est versée une fois "
        "par an, et l'impôt est celui de 2026 sur les revenus de 2025 : les deux sont divisés par douze",
    ),
    Text(
        "Mainland France, private rental and not social housing, no savings, no alimony for a lone parent. "
        "Two adults declare their taxes together. A disabled adult has a rate of 80% or more and the card "
        "that lowers the tax. Left out: student grants, childcare aid, the Christmas bonus, the energy "
        "voucher and local aid",
        "France métropolitaine, location dans le privé et non en HLM, pas d'épargne, pas de pension "
        "alimentaire pour un parent isolé. Deux adultes déclarent leurs impôts ensemble. Un adulte handicapé "
        "a un taux de 80 % ou plus et la carte qui réduit l'impôt. Absents : bourses, aide à la garde "
        "d'enfants, prime de Noël, chèque énergie et aides locales",
    ),
    Text(
        "'Verified' means: with the law in force, for the families that we compared with published figures. "
        "A disabled person with three children, for example, was never compared. A reform has no published "
        "figure: it is never verified",
        "« Vérifié » veut dire : avec la loi en vigueur, pour les familles que nous avons comparées à des "
        "chiffres publiés. Une personne handicapée avec trois enfants, par exemple, n'a jamais été comparée. "
        "Une réforme n'a pas de chiffre publié : elle n'est jamais vérifiée",
    ),
)


@dataclass(frozen=True)
class Adult:
    """``wage`` and ``pension`` are gross, in EUR per month. ``disabled``: with a rate of 80 % or more."""

    __pydantic_config__ = {"extra": "forbid"}  # noqa: RUF012 - a request with an unknown field is refused

    age: int = 40
    wage: float = 0
    pension: float = 0
    disabled: bool = False


@dataclass(frozen=True)
class Family:
    """One or two adults, the ages of their children under 20, their home, its rent and its housing zone.

    Zone 1 is Paris and its suburbs, zone 2 other large cities, zone 3 the rest. Only a tenant pays a rent.
    """

    __pydantic_config__ = {"extra": "forbid"}  # noqa: RUF012

    adults: tuple[Adult, ...] = (Adult(),)
    children: tuple[int, ...] = ()
    home: Home = "tenant"
    rent: float = 0
    zone: int = 2


def check_families(families: Sequence[Family]) -> None:
    """Refuse a family that the benefits cannot be computed for, and say why."""
    if not 1 <= len(families) <= MOST_FAMILIES:
        raise ApiMappingError(
            Text("The families cannot be compared", "Les familles ne peuvent pas être comparées"),
            Text(f"There are {len(families)} of them", f"Il y en a {len(families)}"),
            Text(f"Describe 1 to {MOST_FAMILIES} families", f"Décrivez de 1 à {MOST_FAMILIES} familles"),
        )
    for rank, family in enumerate(families, 1):
        for why, fix in _problems(family):
            what = Text(f"Family {rank} cannot be computed", f"La famille {rank} ne peut pas être calculée")
            raise ApiMappingError(what, why, fix)


def _problems(family: Family) -> Iterator[tuple[Text, Text]]:
    """Say what is wrong in a family, and how to correct it. The bounds only catch a typing mistake."""
    if not 1 <= len(family.adults) <= 2:
        number_of = len(family.adults)
        yield Text(f"It has {number_of} adults", f"Elle a {number_of} adultes"), _ADULTS
    for age in family.children:
        if age >= 20:
            why = Text(
                f"At {age}, a person is not a child here: family allowances stop at 20, and each benefit "
                "counts this person in its own way",
                f"À {age} ans, une personne n'est pas un enfant ici : les allocations familiales s'arrêtent "
                "à 20 ans, et chaque prestation compte cette personne à sa façon",
            )
            yield why, _GROWN_UP
    if len(family.children) > MOST_CHILDREN or min(family.children, default=0) < 0:
        yield Text("The ages of the children are wrong", "Les âges des enfants sont faux"), _CHILDREN
    for adult in family.adults:
        if not 18 <= adult.age <= 110:
            yield Text(f"An adult is {adult.age}", f"Un adulte a {adult.age} ans"), _AGE
        income = adult.wage + adult.pension
        if not (min(adult.wage, adult.pension) >= 0 and income <= HIGHEST_INCOME):  # also not a number
            yield _INCOME, Text("Correct it: it is gross, a month", "Corrigez-le : il est brut, par mois")
    if not 0 <= family.rent <= HIGHEST_RENT:
        yield Text("The rent is wrong", "Le loyer est faux"), _RENT
    if family.home != "tenant" and family.rent:
        why = Text("It pays a rent and is not a tenant", "Elle paie un loyer sans être locataire")
        yield why, Text("Remove the rent, or choose tenant", "Retirez le loyer, ou choisissez locataire")
    if family.zone not in (1, 2, 3):
        why = Text(f"There is no housing zone {family.zone}", f"Il n'y a pas de zone {family.zone}")
        yield why, Text("Choose zone 1, 2 or 3", "Choisissez la zone 1, 2 ou 3")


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
                Text(
                    "Vary the wage, or compare tenants", "Faites varier le salaire, ou prenez des locataires"
                ),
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
    values = new_values(changes)
    points = points_of(varied) if varied else []
    moved = [with_value(family, varied, value) for family in families for value in points if varied]
    everyone = [*families, *moved]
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
        laws = ("", "_after") if values else ("",)
        curve |= {f"kept{end}": _kept(curve, end, len(points)) for end in laws}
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

    _correct_disability_aid(simulation, of_person, month)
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
    received = np.sum([values for name, values in found.items() if name != "income_tax"], axis=0)
    gc.collect()  # a simulation of OpenFisca refers to itself
    return {name: found[name] for name in LINES} | {"disposable_income": received - found["income_tax"]}


def _simulation(law: Any, families: Sequence[Family], year: int) -> tuple[Any, np.ndarray]:
    """Give the families to OpenFisca, and return the family of each person beside the simulation."""
    from openfisca_core.simulation_builder import SimulationBuilder

    of_person, roles = [], []  # the family of each person, and 0 or 1 for an adult, 2 for a child
    persons: list[Adult] = []  # a child is a person without income
    for place, family in enumerate(families):
        of_person += [place] * (len(family.adults) + len(family.children))
        roles += [*range(len(family.adults)), *[2] * len(family.children)]
        persons += [*family.adults, *map(Adult, family.children)]

    builder = SimulationBuilder()
    builder.create_entities(law)
    builder.declare_person_entity(law.person_entity.key, np.arange(len(persons)))
    for group, names in _ROLES.items():
        entity = builder.declare_entity(group, np.arange(len(families)))
        builder.join_with_persons(entity, np.array(of_person), np.array(names)[roles])
    simulation = builder.build(law)

    def one_of(variable: str, values: Sequence[str]) -> np.ndarray:
        encoded: np.ndarray = law.variables[variable].possible_values.encode(np.array(values))
        return encoded

    # Everyone was born on 1 January: they have the same age all year long
    born = np.array([f"{year - person.age}-01-01" for person in persons], dtype="datetime64[D]")
    simulation.set_input("date_naissance", "ETERNITY", born)
    pensions = np.array([person.pension for person in persons])
    # The family supplement wants every child to be 3 or more (article L. 522-1 of the social security code).
    # OpenFisca forgets it if a reform takes the young child allowance away
    no_baby = [min(family.children, default=0) >= 3 for family in families]
    every_month = {
        "salaire_de_base": np.array([person.wage for person in persons]),
        "retraite_brute": pensions,
        "aah_base_non_cumulable": pensions,
        # No line shows the ASI, another disability benefit, that ``handicap`` would open below
        "asi_eligibilite": np.zeros(len(persons), dtype=bool),
        "cf_enfant_eligible": (np.array(roles) == 2) & np.array(no_baby)[of_person],
        "taux_incapacite": np.array([0.8 if person.disabled else 0 for person in persons]),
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
    _set_every_month(simulation, year, every_month)
    return simulation, np.array(of_person)


def _set_every_month(simulation: Any, year: int, inputs: Mapping[str, np.ndarray]) -> None:
    for one in range(year - _YEARS_BEFORE, year + 1):
        for month in range(1, 13):
            for name, values in inputs.items():
                simulation.set_input(name, f"{one}-{month:02d}", values)


def _correct_disability_aid(simulation: Any, of_person: np.ndarray, month: str) -> None:
    """Apply two rules on the AAH: OpenFisca leaves one out, and does not link the other to the AAH."""
    year = int(month[:4])
    # With a pension and the Aspa, it cannot exceed its own amount (article L. 821-1 of the social security
    # code). A couple that receives the Aspa for two receives half of it each (article D. 815-1)
    old = simulation.calculate("aspa_eligibilite", month)
    sharing = np.maximum(1, np.bincount(of_person, weights=old))[of_person]
    old_age = simulation.calculate("aspa", month)[of_person] * old / sharing
    pensions = simulation.calculate("retraite_brute", month)
    for name in ("aah_base_non_cumulable", "aah_base", "aah"):  # what OpenFisca used to find the Aspa
        simulation.delete_arrays(name)
    _set_every_month(simulation, year, {"aah_base_non_cumulable": pensions + old_age})
    # Housing aid does not fall with a high rent if one adult receives it (article D. 823-16, housing code)
    _set_every_month(simulation, year, {"handicap": simulation.calculate("aah", month) > 0})
