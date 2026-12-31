# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Decisions of households over the years: a car, a heating system, or anything that someone describes.

``reader.py`` reads a decision, written as a JSON file, and ``decision.py`` holds it. ``model.py`` says how
likely each option is, and what households own after some years. ``run.py`` puts them in a simulation, under
its policies and under the law, and ``aid.py`` counts what the difference costs. Its numbers and its
conditions are those of ``rules/``.
"""

from reformlab.investment.aid import (
    INVESTMENT_DECISIONS,
    recorded_aid,
    recorded_investment,
)
from reformlab.investment.decision import ROLES, Decision
from reformlab.investment.reader import (
    check_together,
    decisions_taken,
    list_examples,
    load_decisions,
    load_example,
    read_decision,
    with_variant,
)
from reformlab.investment.run import (
    InvestmentRun,
    assumptions_of,
    names_of_things,
    recorded_run,
    values_of,
)
from reformlab.templates.purchase_aid import BUYERS, STATE, WHO_PAYS

__all__ = [
    "BUYERS",
    "INVESTMENT_DECISIONS",
    "ROLES",
    "STATE",
    "WHO_PAYS",
    "Decision",
    "InvestmentRun",
    "assumptions_of",
    "check_together",
    "decisions_taken",
    "list_examples",
    "load_decisions",
    "load_example",
    "names_of_things",
    "read_decision",
    "recorded_aid",
    "recorded_investment",
    "recorded_run",
    "values_of",
    "with_variant",
]
