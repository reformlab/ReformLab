# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a policy changes for households: income after the policy minus income before."""

from __future__ import annotations

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.weights import household_weights, weighted_deciles

REQUIRED_COLUMNS = ("year", "income", "disposable_income")


def household_effects(panel: pa.Table) -> list[dict[str, float | int]]:
    """Return the mean effect in EUR per household, by year and tenth of income.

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
        income, after = (
            np.asarray(pc.cast(table.column(name), pa.float64()).to_numpy(), dtype=float)
            for name in ("income", "disposable_income")
        )
        if not (np.all(np.isfinite(income)) and np.all(np.isfinite(after))):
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
                    "mean_income": float(income @ group) / households,
                    "mean_effect": float((after - income) @ group) / households,
                }
            )
    return rows
