# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Make the households again at both ends of each range, so that the results of a policy get their range.

What each tenth of households then burns goes to ``sensitivity.json``, as in the populations of France
(``templates/sensitivity.py``). It can hold a change of energy and nothing else: the range of the number of
households, or of an income, stays out of the results.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from reformlab.data.weights import WEIGHT_COLUMN, household_tenths
from reformlab.population.pipeline.build import Built, build
from reformlab.templates.carbon_tax.compute import ENERGY_COLUMN_TO_FACTOR
from reformlab.templates.sensitivity import SENSITIVITY_FILE
from reformlab.text import Text, number

_DIGITS = 4


def ranges_of(built: Built) -> list[dict[str, Any]]:
    """Return what the energy of each tenth becomes at both ends of the ranges given as two numbers."""
    description, now = built.description, _by_tenth(built)
    found = []
    for one in description.assumptions:
        for end in description.ends.get(one.name, ()):
            if end == one.value:
                continue
            other = build(description, {one.name: description.number(one.name, end)})
            if other.table[WEIGHT_COLUMN][0] != built.table[WEIGHT_COLUMN][0]:
                break  # it is the number of households
            then = _by_tenth(other)
            factors = {
                fuel: np.round(
                    np.divide(then[fuel], now[fuel], out=np.ones(10), where=now[fuel] > 0), _DIGITS
                )
                for fuel in now
            }
            scale = {fuel: factor.tolist() for fuel, factor in factors.items() if (factor != 1).any()}
            if scale:
                value = number(end, ",.10g")
                label = Text(f"{one.label.en}: {value.en}", f"{one.label.fr} : {value.fr}")
                why = one.source or one.assumption
                found.append({"name": f"{one.name}_{end:g}", "label": label, "source": why, "scale": scale})
    return found


def write_ranges(built: Built, folder: Path) -> None:
    """Write ``sensitivity.json`` in the folder of a population, unless no range changes the energy."""
    if found := ranges_of(built):
        text = json.dumps(found, default=asdict, indent=2, ensure_ascii=False)
        (folder / SENSITIVITY_FILE).write_text(text + "\n", encoding="utf-8")


def _by_tenth(built: Built) -> dict[str, np.ndarray]:
    tenths = household_tenths(built.table) - 1
    return {
        fuel: np.bincount(tenths, built.table[fuel].to_numpy().astype(float), 10)
        for fuel in ENERGY_COLUMN_TO_FACTOR
        if fuel in built.table.column_names
    }
