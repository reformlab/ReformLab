# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""OpenFisca-France corrected where it leaves the law: one place, for all that computes with it.

The formulas of OpenFisca stay. Each one below reads some of its inputs otherwise: a birthday counts for its
whole month, for instance. Articles are those of the French code of social security.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

_Formula = Callable[..., Any]
_NO_AGE = 999  # of a child who gives no right yet: over every limit of age
_LONG_AGO = np.datetime64("1066-01-01")


def corrected(france: Any) -> Any:
    """Return the taxes and benefits of France, just loaded, with these rules as the law writes them.

    - Ages of family benefits: a child counts from the month after the birth, until the month before the
      birthday that ends the right, 3, 20 or 21 years (article L. 552-1). OpenFisca pays the base allowance
      of the Paje before the birth, and each benefit one month too many for a child not born on the 1st.
    - A job takes no right away before 16, the end of compulsory school (article L. 512-3, 1°).
    - ``paje_base``: children born together receive one allowance each (article L. 531-3). If another child is
      born after them, they keep both: the law does not say so in words.
    - ``paje_base``: for a child born before April 2018, the amount stays the one of April 2013, 185.54 EUR
      a month (law 2017-1836, article 37, IV; instruction DSS/SD2B/2019/65). OpenFisca raises it.
    - ``cf_eligibilite_base``: the family supplement wants every child to be 3 or more (article L. 522-1).
      OpenFisca forgets it if a reform takes the base allowance away.
    - ``af_majoration_enfant``: of two children, only the older gives no increase from 14 on (article
      L. 521-3), from the month after the birthday. OpenFisca pays none when both have the same age.
    - ``af_allocation_forfaitaire_complement_degressif``: the flat amount for a child of 20 goes down above
      the ceilings that decide of its share, which count this child too (article D. 521-2). OpenFisca forgets
      the child there, and pays up to twice the amount.
    - ``ars``: the amount follows the age that the child reaches in the year of the return to school, and the
      right ends for those who are 18 on 15 September (articles D. 543-1 and R. 543-2). OpenFisca takes the
      age of 1 December.
    """
    for name, correct in (
        ("prestations_familiales_enfant_a_charge", _ages_by_month),
        ("af_allocation_forfaitaire_nb_enfants", _ages_by_month),
        ("cf_enfant_a_charge", _ages_by_month),
        ("cf_enfant_eligible", _ages_by_month),
        ("enfant_eligible_paje", _ages_by_month),
        ("paje_base", _for_each_twin),
        ("cf_eligibilite_base", _without_a_young_child),
        ("af_majoration_enfant", _for_all_but_the_older),
        ("af_allocation_forfaitaire_complement_degressif", _with_the_child_of_20),
        ("ars", _ages_of_the_return_to_school),
    ):
        formulas = france.variables[name].formulas
        for start in list(formulas):
            formulas[start] = correct(formulas[start])
    return france


class _Reading:
    """A person or a family of OpenFisca, whose variables of these names have other values for a formula."""

    def __init__(self, of: Any, otherwise: dict[str, np.ndarray]) -> None:
        self._of, self._otherwise = of, otherwise

    def __call__(self, name: str, *asked: Any, **options: Any) -> Any:
        return self._otherwise[name] if name in self._otherwise else self._of(name, *asked, **options)

    def __getattr__(self, name: str) -> Any:
        found = getattr(self._of, name)
        return _Reading(found, self._otherwise) if name in ("members", "famille") else found


def _months(person: Any, period: Any) -> np.ndarray:
    """Return the months since the month of birth, whatever the day: 0 in that month, less before."""
    born = person("date_naissance", period).astype("datetime64[M]")
    months: np.ndarray = (np.datetime64(period.start, "M") - born).astype(int)
    return months


def _paid_too_much(person: Any, period: Any, months: np.ndarray, parameters: Any) -> np.ndarray:
    """Tell which children have a job that takes their rights away: none before the end of school."""
    end_of_school = (
        parameters(period).prestations_sociales.prestations_familiales.def_pac.enfants.age_intermediaire
    )
    too_much: np.ndarray = person("autonomie_financiere", period) & (months >= 12 * end_of_school)
    return too_much


def _ages_by_month(formula: _Formula) -> _Formula:
    def with_them(population: Any, period: Any, parameters: Any) -> Any:
        person = getattr(population, "members", population)
        months = _months(person, period)
        read = {
            "age": np.where(months >= 1, months // 12, _NO_AGE),
            "autonomie_financiere": _paid_too_much(person, period, months, parameters),
        }
        return formula(_Reading(population, read), period, parameters)

    return with_them


def _for_each_twin(formula: _Formula) -> _Formula:
    def amount(family: Any, period: Any, parameters: Any) -> Any:
        person = family.members
        of, born = family.members_entity_id, person("date_naissance", period).astype("datetime64[D]")
        eligible = person("enfant_eligible_paje", period)
        births, birth = np.unique([of, born.astype(int)], axis=1, return_inverse=True)
        together = np.bincount(birth.ravel(), weights=eligible)  # by birth, from the first family on
        # The largest group of a family, and the latest one of these: it also chooses the ceilings
        chosen = np.full(family.count, -1)
        order = np.lexsort((births[1], together, births[0]))
        chosen[births[0][order]] = order
        read = {"date_naissance": np.where(eligible & (chosen[of] == birth.ravel()), born, _LONG_AGO)}
        given = formula(_Reading(family, read), period, parameters) * together[chosen]
        first = births[1][chosen].astype("datetime64[D]")
        frozen = (first < np.datetime64("2018-04-01")) & (str(period.start) >= "2018-04-01")
        return np.where(frozen, given * _base(parameters, "2013-04-01") / _base(parameters, period), given)

    return amount


def _base(parameters: Any, when: Any) -> Any:
    """Return the monthly base of family benefits."""
    return parameters(when).prestations_sociales.prestations_familiales.bmaf.bmaf


def _without_a_young_child(formula: _Formula) -> _Formula:
    def eligible(family: Any, period: Any, parameters: Any) -> Any:
        young = family.any(family.members("enfant_eligible_paje", period))
        return formula(family, period, parameters) & ~young

    return eligible


def _for_all_but_the_older(formula: _Formula) -> _Formula:
    def increase(person: Any, period: Any, parameters: Any) -> Any:
        of, born = person.famille.members_entity_id, person("date_naissance", period).astype("datetime64[D]")
        counted = person("prestations_familiales_enfant_a_charge", period)
        older = np.zeros(len(of), dtype=bool)
        order = np.lexsort((born, ~counted, of))
        older[order[np.unique(of[order], return_index=True)[1]]] = True
        age = (_months(person, period) - 1) // 12
        read = {"age": age, "af_age_aine": np.where(older, age, -_NO_AGE)}
        return formula(_Reading(person, read), period, parameters)

    return increase


def _with_the_child_of_20(formula: _Formula) -> _Formula:
    def less(family: Any, period: Any, parameters: Any) -> Any:
        children = family("af_nbenf", period) + family("af_allocation_forfaitaire_nb_enfants", period)
        return formula(_Reading(family, {"af_nbenf": children}), period, parameters)

    return less


def _ages_of_the_return_to_school(formula: _Formula) -> _Formula:
    def allowance(family: Any, period: Any, parameters: Any) -> Any:
        person, year, october = family.members, period.start.year, period.first_month.offset(9, "month")
        limits = parameters(october).prestations_sociales.prestations_familiales.education_presence_parentale
        last = limits.ars.ars_cond.age_sortie_lycee
        born = person("date_naissance", october).astype("datetime64[D]")
        reached = year - 1970 - born.astype("datetime64[Y]").astype(int)
        still_young = born > np.datetime64(f"{year - last}-09-15")
        months = _months(person, october)
        read = {
            "age": reached,
            "age_en_mois": 12 * last * ((reached == last) & still_young),
            "autonomie_financiere": _paid_too_much(person, october, months, parameters),
        }
        return formula(_Reading(family, read), period, parameters)

    return allowance
