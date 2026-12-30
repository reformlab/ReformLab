# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Write the figures of a study next to ours, with the fingerprint of the data used."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple


class Figure(NamedTuple):
    """One published figure and ours."""

    label: str
    published: float
    ours: float
    decimals: int
    how: str = "written in the study"

    def row(self) -> str:
        published, ours = f"{self.published:.{self.decimals}f}", f"{self.ours:.{self.decimals}f}"
        gap = f"{round(self.ours - self.published, self.decimals) + 0.0:+.{self.decimals}f}"
        return f"| {self.label} | {published} | {ours} | {gap} | {self.how} |"


def write(path: Path, title: str, data: Path, computed_by: str, figures: Sequence[Figure]) -> None:
    """Write ``result.md``: run the study again to refresh it, never edit it by hand."""
    digest = hashlib.sha256(data.read_bytes()).hexdigest()
    lines = [
        f"# {title}",
        "",
        f"Written by `study.py`. Data: `{data.name}`, SHA-256 `{digest}`. Computed by {computed_by}.",
        "",
        "| Figure | Published | Ours | Gap | Where the published one comes from |",
        "| --- | --- | --- | --- | --- |",
        *(figure.row() for figure in figures),
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
