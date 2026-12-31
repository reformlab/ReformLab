# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""OpenFisca-France corrected where it leaves the law: one place, for all that computes with it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

_Formula = Callable[..., Any]


def corrected(france: Any) -> Any:
    """Return the taxes and benefits of France, just loaded, with these rules as the law writes them.

    - ``enfant_eligible_paje``: the base allowance of a young child is due from the month after the birth to
      the month before the third birthday (page F2552 of service-public.gouv.fr). OpenFisca pays it before
      the birth too, and one month too many for a child who was not born on the first of a month.
    - ``paje_base``: children born together receive one each (article L. 531-3 of the social security code).
    - ``cf_eligibilite_base``: the family supplement wants every child to be 3 or more (article L. 522-1).
      OpenFisca forgets it if a reform takes the base allowance away.
    """
    for name, correct in (
        ("enfant_eligible_paje", _from_one_month_to_three_years),
        ("paje_base", _for_each_twin),
        ("cf_eligibilite_base", _without_a_young_child),
    ):
        formulas = france.variables[name].formulas
        for start in list(formulas):
            formulas[start] = correct(formulas[start])
    return france


def _young(person: Any, period: Any, parameters: Any) -> np.ndarray:
    """Tell who is 1 to 35 months old, whatever the day of birth: a right starts and ends with a month."""
    born = person("date_naissance", period).astype("datetime64[M]")
    months = (np.datetime64(period.start, "M") - born).astype(int)
    paje = parameters(period).prestations_sociales.prestations_familiales.petite_enfance.paje
    young: np.ndarray = (months >= 1) & (months < 12 * paje.paje_cm.age_limite_enfant_adopte_non)
    return young


def _from_one_month_to_three_years(formula: _Formula) -> _Formula:
    def eligible(person: Any, period: Any, parameters: Any) -> Any:
        return formula(person, period, parameters) & _young(person, period, parameters)

    return eligible


def _for_each_twin(formula: _Formula) -> _Formula:
    def amount(family: Any, period: Any, parameters: Any) -> Any:
        eligible = family.members("enfant_eligible_paje", period)
        born = family.members("date_naissance", period).astype("datetime64[D]").astype(int)
        births, birth = np.unique([family.members_entity_id, born], axis=1, return_inverse=True)
        together = np.ones(family.count)  # the formula counts the first child
        np.maximum.at(together, births[0], np.bincount(birth.ravel(), weights=eligible))
        return formula(family, period, parameters) * together

    return amount


def _without_a_young_child(formula: _Formula) -> _Formula:
    def eligible(family: Any, period: Any, parameters: Any) -> Any:
        return formula(family, period, parameters) & ~family.any(_young(family.members, period, parameters))

    return eligible
