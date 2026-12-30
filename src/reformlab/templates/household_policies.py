# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The policies computed on a table with one row per household, by type.

To add one: its parameters in ``schema.py``, its formula in this list, the law in force in
``current_law.py``, and a first example in ``packs/``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pyarrow as pa

from reformlab.templates.carbon_tax import simulate_household_carbon_tax
from reformlab.templates.energy_voucher import simulate_energy_voucher

# From the households, the policy and the year: their results, with ``income`` and ``disposable_income``,
# and the assumptions behind them for the manifest
Formula = Callable[[pa.Table, Any, int], tuple[pa.Table, dict[str, Any]]]

FORMULAS: dict[str, Formula] = {
    "carbon_tax": simulate_household_carbon_tax,
    "energy_voucher": simulate_energy_voucher,
}
