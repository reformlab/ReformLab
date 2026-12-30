# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Cars and heating systems that households buy over the years, with and without a change of tax.

- ``logit``: the model of a choice, and nothing else;
- ``calibration``: every value used, with its source and its range;
- ``purchases``: what is replaced each year, and what households then own;
- ``run``: the two paths of a run, under its policies and under today's law, and their record.
"""

from reformlab.investment.calibration import CALIBRATION_FILE, Calibration, load_calibration
from reformlab.investment.run import InvestmentRun, recorded_investment, recorded_run

__all__ = [
    "CALIBRATION_FILE",
    "Calibration",
    "InvestmentRun",
    "load_calibration",
    "recorded_investment",
    "recorded_run",
]
