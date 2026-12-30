# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a policy changes for households: income with the policy minus income without it."""

from __future__ import annotations

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.weights import household_weights, weighted_deciles
from reformlab.templates.carbon_tax.current_law import CURRENT_LAW_INCOME

REQUIRED_COLUMNS = ("year", "income", "disposable_income")


def household_effects(panel: pa.Table) -> list[dict[str, float | int]]:
    """Return the mean effect in EUR per household, by year and tenth of income.

    Income without the policy is the income under current law when the run computed it,
    else the income without any carbon tax. Tenths are the same in both cases: households
    are sorted by income before any carbon tax.

    Tenth 0 stands for all households. A tenth without households has no row.

    Raises:
        ValueError: If the panel lacks the income before or after the policy.
    """
    missing = [name for name in REQUIRED_COLUMNS if name not in panel.column_names]
    if missing:
        raise ValueError(f"the result has no column {missing}")

    rows: list[dict[str, float | int]] = []
    for year in sorted(pc.unique(panel.column("year")).to_pylist()):
        table = panel.filter(pc.equal(panel.column("year"), year))
        without = CURRENT_LAW_INCOME if CURRENT_LAW_INCOME in panel.column_names else "income"
        income, before, after = (
            np.asarray(pc.cast(table.column(name), pa.float64()).to_numpy(), dtype=float)
            for name in ("income", without, "disposable_income")
        )
        if not all(np.all(np.isfinite(values)) for values in (income, before, after)):
            raise ValueError("some households have no income")
        weights = household_weights(table)
        deciles = weighted_deciles(income, weights)
        for decile in range(11):
            group = np.where((deciles == decile) | (decile == 0), weights, 0.0)
            households = float(group.sum())
            if not households:
                continue
            rows.append(
                {
                    "year": year,
                    "decile": decile,
                    "households": round(households),
                    "mean_income": float(before @ group) / households,
                    "mean_effect": float((after - before) @ group) / households,
                    "total_effect": float((after - before) @ group),
                }
            )
    return rows
