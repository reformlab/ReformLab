# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Warnings that a run writes in its manifest."""

from __future__ import annotations

from reformlab.text import Text

TESTED_MAX_HORIZON_YEARS = 20


def years_left_out(step: int) -> list[Text]:
    """Say that the results have one year in so many; nothing when they have them all."""
    if step == 1:
        return []
    return [
        Text(
            f"The results have one year in {step}. Between two of them, households that decide what they buy "
            "still choose every year, with the prices and the policies of that year.",
            f"Les résultats ont une année sur {step}. Entre deux d'entre elles, les ménages qui décident de "
            "leurs achats choisissent quand même chaque année, avec les prix et les politiques de l'année.",
        )
    ]


def long_horizon_warning(years: int) -> list[Text]:
    """Warn about a run longer than those tested; nothing otherwise."""
    if years <= TESTED_MAX_HORIZON_YEARS:
        return []
    return [
        Text(
            f"This run covers {years} years, and none longer than {TESTED_MAX_HORIZON_YEARS} years was "
            "tested: the last years are less reliable.",
            f"Cette simulation couvre {years} ans, et aucune de plus de {TESTED_MAX_HORIZON_YEARS} ans n'a "
            "été vérifiée : les dernières années sont moins fiables.",
        )
    ]
