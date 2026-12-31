# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Decisions of households over the years: a car, a heating system, or anything that someone describes.

``reader.py`` reads a decision, written as a JSON file, and ``decision.py`` holds it. ``model.py`` says how
likely each option is, and what households own after some years; ``situations.py`` holds these households.
``run.py`` puts them in a simulation, under its policies and under the law.
"""

from reformlab.investment.decision import ROLES, Decision
from reformlab.investment.reader import (
    list_examples,
    load_decisions,
    load_example,
    read_decision,
    with_variant,
)
from reformlab.investment.run import (
    InvestmentRun,
    assumptions_of,
    recorded_investment,
    recorded_run,
    values_of,
)

__all__ = [
    "ROLES",
    "Decision",
    "InvestmentRun",
    "assumptions_of",
    "list_examples",
    "load_decisions",
    "load_example",
    "read_decision",
    "recorded_investment",
    "recorded_run",
    "values_of",
    "with_variant",
]
