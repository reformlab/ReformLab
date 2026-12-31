# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""How much memory a run needs, to warn before it starts."""

from __future__ import annotations

import os
from dataclasses import dataclass
from math import isfinite

import psutil  # type: ignore[import-untyped]

_GB = 1024**3
# Measured on 485,602 households with twelve descriptive columns, statistics by tenth included: 646 bytes
# for one tax and one year, 748 for three taxes; over 10 years, 243 and 360. The margin covers them all.
_BYTES_PER_HOUSEHOLD_YEAR = 400
# On top of it when they choose: they are followed as a few kinds, one year and one variant at a time.
# Measured on 200,000 households that each burn their own energy, the worst case: 1,250 bytes for the first
# year, for cars as for heating, and 50 for each one that is kept.
_BYTES_PER_HOUSEHOLD_THAT_CHOOSES = 1250
_BYTES_PER_YEAR_OF_CHOICES = 50
_MARGIN = 2.0
# Three quarters of a computer with 16 GB: the rest is for the system.
_THRESHOLD_BYTES = 12 * _GB


@dataclass(frozen=True)
class MemoryEstimate:
    """Memory that a run needs, next to what the computer has."""

    population_size: int
    projection_years: int
    households_choose: bool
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


def estimate_memory_usage(
    population_size: int, projection_years: int, households_choose: bool = False
) -> MemoryEstimate:
    """Memory for this many households and years, and for what they choose if they do.

    ``REFORMLAB_MEMORY_MULTIPLIER`` replaces the margin of 2.
    """
    for name, value in (("population_size", population_size), ("projection_years", projection_years)):
        if value < 0:
            raise ValueError(f"{name} must be >= 0, got {value!r}")
    each = projection_years * _BYTES_PER_HOUSEHOLD_YEAR
    if households_choose:
        each += _BYTES_PER_HOUSEHOLD_THAT_CHOOSES + projection_years * _BYTES_PER_YEAR_OF_CHOICES
    return MemoryEstimate(
        population_size=population_size,
        projection_years=projection_years,
        households_choose=households_choose,
        estimated_bytes=int(population_size * each * _margin()),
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
