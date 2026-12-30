# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Tax households written by the tests: the seven families of the official report on the tax cut of 2020."""

from __future__ import annotations

from typing import Any

import pyarrow as pa

# Declared wages a month, adults, children, and what the family gains in a year. Sénat, rapport général
# n° 140 (2019-2020), tome II, article 2: https://www.senat.fr/rap/l19-140-21-1/l19-140-21-1_mono.html
FAMILIES = [
    (2000, 1, 0, 549),
    (4600, 2, 0, 886),
    (5100, 2, 1, 898),
    (5600, 2, 2, 908),
    (4200, 2, 0, 786),
    (4300, 2, 1, 865),
    (4600, 2, 2, 836),
]


def tax_households(**changes: list[Any]) -> pa.Table:
    """Return the seven families as a table of tax households, with some columns replaced."""
    n = len(FAMILIES)
    wages, adults, children, _ = zip(*FAMILIES, strict=True)
    columns: dict[str, list[Any]] = {
        "household_id": list(range(n)),
        "household_weight": [1.0] * n,
        "income": [12 * 0.9 * wage for wage in wages],
        "tax_parts": [adult + child / 2 for adult, child in zip(adults, children, strict=True)],
        "situation": ["single" if adult == 1 else "couple" for adult in adults],
        "over_65": [0] * n,
        "children": list(children),
        "shared_children": [0] * n,
        "adult_children": [0] * n,
        "half_part_box": ["none"] * n,
        "wages": [12.0 * wage for wage in wages],
        "pensions": [0.0] * n,
        "flat_tax_income": [0.0] * n,
    }
    return pa.table(columns | changes)
