# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A small table of tax households: the seven families of the official report on the tax cut of 2020."""

from __future__ import annotations

import runpy
from pathlib import Path
from typing import Any

import pyarrow as pa

STUDY = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "validation" / "income_tax_2020" / "study.py")
)


def tax_households(**changes: list[Any]) -> pa.Table:
    """Return the families as a table that ReformLab reads, with some columns replaced."""
    return pa.table(STUDY["families"]().to_pydict() | changes)
