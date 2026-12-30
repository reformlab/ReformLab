# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Decisions of households over the years: a car, a heating system, or anything that someone describes.

``decision.py`` reads a decision, written as a JSON file. ``model.py`` says how likely each option is, and
what households own after some years; ``situations.py`` holds these households. ``run.py`` puts them in a
simulation, under its policies and under the law.
"""

from reformlab.investment.decision import (
    ROLES,
    Decision,
    assumptions_of,
    load_decisions,
    read_decision,
)
from reformlab.investment.run import InvestmentRun, recorded_investment, recorded_run, values_of

__all__ = [
    "ROLES",
    "Decision",
    "InvestmentRun",
    "assumptions_of",
    "load_decisions",
    "read_decision",
    "recorded_investment",
    "recorded_run",
    "values_of",
]
