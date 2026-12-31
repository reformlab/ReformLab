# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What the results of a run say: effects on income, statistics by group, budget, winners and losers."""

from reformlab.indicators.groups import effects, group_columns, group_households
from reformlab.indicators.tables import (
    IndicatorResult,
    budget,
    payments,
    side_by_side,
    state_budget,
    statistics_by_group,
    statistics_of_groups,
    winners_and_losers,
)

__all__ = [
    "IndicatorResult",
    "budget",
    "effects",
    "group_columns",
    "group_households",
    "payments",
    "side_by_side",
    "state_budget",
    "statistics_by_group",
    "statistics_of_groups",
    "winners_and_losers",
]
