# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""How much memory a run needs, to warn before it starts."""

from __future__ import annotations

import os
from dataclasses import dataclass
from math import isfinite

import psutil  # type: ignore[import-untyped]

_GB = 1024**3
# Order of magnitude, doubled by the margin: columns of the run, tables of the indicators, saved panel.
_BYTES_PER_HOUSEHOLD_YEAR = 800
_MARGIN = 2.0
# Three quarters of a computer with 16 GB: the rest is for the system.
_THRESHOLD_BYTES = 12 * _GB


@dataclass(frozen=True)
class MemoryEstimate:
    """Memory that a run needs, next to what the computer has."""

    population_size: int
    projection_years: int
    estimated_bytes: int
    available_bytes: int
    threshold_bytes: int

    @property
    def exceeds_threshold(self) -> bool:
        return self.estimated_bytes > min(self.available_bytes, self.threshold_bytes)

    @property
    def estimated_gb(self) -> float:
        return self.estimated_bytes / _GB

    @property
    def available_gb(self) -> float:
        return self.available_bytes / _GB

    @property
    def threshold_gb(self) -> float:
        return self.threshold_bytes / _GB


def estimate_memory_usage(population_size: int, projection_years: int) -> MemoryEstimate:
    """Memory for this many households and years. ``REFORMLAB_MEMORY_MULTIPLIER`` replaces the margin of 2."""
    for name, value in (("population_size", population_size), ("projection_years", projection_years)):
        if value < 0:
            raise ValueError(f"{name} must be >= 0, got {value!r}")
    return MemoryEstimate(
        population_size=population_size,
        projection_years=projection_years,
        estimated_bytes=int(population_size * projection_years * _BYTES_PER_HOUSEHOLD_YEAR * _margin()),
        available_bytes=get_available_memory(),
        threshold_bytes=_THRESHOLD_BYTES,
    )


def _margin() -> float:
    try:
        margin = float(os.environ.get("REFORMLAB_MEMORY_MULTIPLIER", _MARGIN))
    except ValueError:
        return _MARGIN
    return margin if isfinite(margin) and margin > 0 else _MARGIN


def get_available_memory() -> int:
    """Free memory of the computer, in bytes."""
    return int(psutil.virtual_memory().available)
