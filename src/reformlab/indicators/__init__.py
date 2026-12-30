# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What the results of a run say: effects on income, statistics by group, budget, winners and losers."""

from reformlab.indicators.tables import (
    IndicatorResult,
    budget,
    side_by_side,
    statistics_by_group,
    winners_and_losers,
)

__all__ = ["IndicatorResult", "budget", "side_by_side", "statistics_by_group", "winners_and_losers"]
