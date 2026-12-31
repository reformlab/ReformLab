# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Warnings that a run writes in its manifest."""

from __future__ import annotations

from reformlab.text import Text

TESTED_MAX_HORIZON_YEARS = 20


def years_left_out(step: int) -> list[Text]:
    """Say that the results keep one year in so many; nothing when they keep them all."""
    if step == 1:
        return []
    return [
        Text(
            f"Households decide every year; the results are kept every {step} years, and for the last year. "
            "Totals since the first year count every year.",
            f"Les ménages décident chaque année ; les résultats sont gardés tous les {step} ans, et pour la "
            "dernière année. Les totaux depuis la première année comptent toutes les années.",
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
