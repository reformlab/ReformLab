# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Small populations written by the tests, in the form that every population has."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from reformlab.governance.hashing import hash_file
from reformlab.population.table import read_table

HOUSEHOLDS = "household_id,household_weight,income,carbon_emissions\n1,10,20000,2\n2,30,40000,3\n"


def make_population(folder: Path, table: str = HOUSEHOLDS, **recipe: Any) -> Path:
    """Write ``data.csv`` and a recipe that fits it, and return the path of the data."""
    folder.mkdir(parents=True)
    data = folder / "data.csv"
    data.write_text(table, encoding="utf-8")
    households = read_table(data).households
    content = {
        "id": folder.name,
        "title": folder.name,
        "output": {
            "file": data.name,
            "sha256": hash_file(data),
            "rows": households.num_rows,
            "households": round(sum(households.column("household_weight").to_pylist())),
        },
        **recipe,
    }
    (folder / "recipe.json").write_text(json.dumps(content), encoding="utf-8")
    return data
