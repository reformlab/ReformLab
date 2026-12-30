# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Choice of a heating system in 900 new houses of California, and a rebate on heat pumps.

Published: Kenneth Train and Yves Croissant, "Exercise 1: Multinomial logit model", in the R
package mlogit 2.0-0, https://cran.r-project.org/package=mlogit. ``heating.csv`` holds the columns
used here of its ``Heating`` data, under the same licence (GPL 2 or later).

    uv run python validation/heating_california/study.py
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

from reformlab.investment.logit import calibrate, shares

HERE = Path(__file__).resolve().parent
DATA = HERE / "heating.csv"
OPTIONS = ("gc", "gr", "ec", "er", "hp")  # central gas, room gas, central electric, room electric, heat pump
GAS, ELECTRIC, HEAT_PUMP = 0, 2, 4


def fit(columns: np.ndarray, chosen: np.ndarray) -> np.ndarray:
    """Return the coefficients under which the observed choices are the most likely (Newton)."""
    coefficients = np.zeros(columns.shape[2])
    for _ in range(50):
        likely = shares(columns @ coefficients)
        mean = np.einsum("nj,njk->nk", likely, columns)
        slope = ((chosen - likely)[..., None] * columns).sum((0, 1))
        curve = np.einsum("nj,njk,njl->kl", likely, columns, columns) - mean.T @ mean
        coefficients = coefficients + np.linalg.solve(curve, slope)
    return coefficients


def figures() -> list[tuple[str, float, float, int]]:
    """Return each figure: its name, the published value, ours, and the decimals published."""
    with DATA.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    install = np.array([[float(row[f"ic.{option}"]) for option in OPTIONS] for row in rows])
    running = np.array([[float(row[f"oc.{option}"]) for option in OPTIONS] for row in rows])
    chosen = np.array([[float(row["depvar"] == option) for option in OPTIONS] for row in rows])
    observed, houses = chosen.mean(axis=0), np.ones(len(rows))

    costs = np.stack([install, running], axis=2)
    simple = fit(costs, chosen)
    with_constants = np.broadcast_to(np.eye(5)[:, :HEAT_PUMP], (len(rows), 5, HEAT_PUMP))
    sensitivity = fit(np.concatenate([costs, with_constants], axis=2), chosen)[:2]

    # From here on, what the tool does: constants read on the observed shares, then a cost changes.
    constants = calibrate(costs @ sensitivity, houses, observed)
    before = shares(costs @ sensitivity + constants).mean(axis=0)
    rebate = costs.copy()
    rebate[:, HEAT_PUMP, 0] *= 0.9
    after = shares(rebate @ sensitivity + constants).mean(axis=0)
    better = costs[:, [ELECTRIC]] * [1, 0.75] + [200, 0]
    six = shares(
        np.concatenate([costs, better], axis=1) @ sensitivity + np.append(constants, constants[ELECTRIC])
    ).mean(axis=0)
    return [
        ("Central gas without constants, %", 51.695, 100 * shares(costs @ simple).mean(axis=0)[GAS], 3),
        ("Price paid for 1 $ less a year, without constants, $", 0.73, simple[1] / simple[0], 2),
        ("Price paid for 1 $ less a year, with constants, $", 4.56, sensitivity[1] / sensitivity[0], 2),
        ("Constant of central gas against heat pumps", 1.711, constants[GAS] - constants[HEAT_PUMP], 3),
        ("Heat pumps before the rebate, share", 0.0555, before[HEAT_PUMP], 4),
        ("Heat pumps with 10 % off their price, share", 0.0645, after[HEAT_PUMP], 4),
        ("A new electric system: its share", 0.1036, six[5], 4),
        ("A new electric system: what is left to central gas", 0.571, six[GAS], 3),
    ]


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    from report import Figure, write

    write(
        HERE / "result.md",
        "Heating systems in California: ours against the published logit",
        DATA,
        "`reformlab.investment.logit`",
        [Figure(*figure) for figure in figures()],
    )
