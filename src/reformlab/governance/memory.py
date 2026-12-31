# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""How much memory a run needs, to warn before it starts."""

from __future__ import annotations

import os
from dataclasses import dataclass
from math import isfinite

import psutil  # type: ignore[import-untyped]

_GB = 1024**3
# By household, statistics by tenth included. Measured on 485,602 households with twelve descriptive columns:
# 646 bytes for one tax and one year, 748 for three taxes; over 10 years, 243 and 360 by year.
_BYTES_PER_HOUSEHOLD = 450
_BYTES_PER_HOUSEHOLD_YEAR = 140
_BYTES_PER_HOUSEHOLD_YEAR_AND_POLICY = 60
# On top of it when they choose, see ``Choices``. Measured on 200,000 households.
_BYTES_PER_HOUSEHOLD_THAT_CHOOSES = 1000
_BYTES_PER_YEAR_OF_CHOICES = 40
_BYTES_PER_SITUATION = 800
_BYTES_PER_KIND_AND_GROUP = 16
_BYTES_PER_KIND_AND_YEAR = 150
_SECONDS_PER_SITUATION = 3e-6
_MARGIN = 1.3
# Three quarters of a computer with 16 GB: the rest is for the system.
_THRESHOLD_BYTES = 12 * _GB
_LONGEST_MINUTES = 15  # what a person can be asked to wait for: our choice


@dataclass(frozen=True)
class Choices:
    """What it takes to follow the households that choose: see ``InvestmentRun.size``.

    Attributes:
        kinds: Households followed: those that cannot be told apart count as one.
        in_groups: The same times the number of groups in the results.
        situations: Situations that they are split between, in the year when they are the most.
        followed: The same added up over the years, the two paths and the variants of the range.
        years: How many years they choose in, even when the results keep one in five.
        exact: The energies that a condition reads: households that burn about the same are then apart.
    """

    kinds: int = 0
    in_groups: int = 0
    situations: int = 0
    followed: int = 0
    years: int = 0
    exact: tuple[str, ...] = ()

    def __add__(self, other: Choices) -> Choices:
        """Put together decisions that are followed one after the other."""
        return Choices(
            self.kinds + other.kinds,
            max(self.in_groups, other.in_groups),
            max(self.situations, other.situations),
            self.followed + other.followed,
            max(self.years, other.years),
            (*self.exact, *other.exact),
        )


@dataclass(frozen=True)
class MemoryEstimate:
    """Memory that a run needs, next to what the computer has, and the time that choices take."""

    population_size: int
    projection_years: int
    choices: Choices | None
    estimated_bytes: int
    available_bytes: int
    threshold_bytes: int

    @property
    def minutes(self) -> float:
        """Time that it takes to follow what households choose, about."""
        return self.choices.followed * _SECONDS_PER_SITUATION / 60 if self.choices else 0.0

    @property
    def too_long(self) -> bool:
        return self.minutes > _LONGEST_MINUTES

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
    population_size: int, projection_years: int, choices: Choices | None = None, policies: int = 1
) -> MemoryEstimate:
    """Memory for this many households, years of results and policies, and for what households choose.

    ``REFORMLAB_MEMORY_MULTIPLIER`` replaces the margin of 1.3.
    """
    for name, value in (("population_size", population_size), ("projection_years", projection_years)):
        if value < 0:
            raise ValueError(f"{name} must be >= 0, got {value!r}")
    each_year = _BYTES_PER_HOUSEHOLD_YEAR + policies * _BYTES_PER_HOUSEHOLD_YEAR_AND_POLICY
    needed = population_size * (_BYTES_PER_HOUSEHOLD + projection_years * each_year)
    if choices:
        each = _BYTES_PER_HOUSEHOLD_THAT_CHOOSES + choices.years * _BYTES_PER_YEAR_OF_CHOICES
        needed += population_size * each + choices.kinds * choices.years * _BYTES_PER_KIND_AND_YEAR
        needed += choices.in_groups * _BYTES_PER_KIND_AND_GROUP
        needed += choices.situations * _BYTES_PER_SITUATION
    return MemoryEstimate(
        population_size=population_size,
        projection_years=projection_years,
        choices=choices,
        estimated_bytes=int(needed * _margin()),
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
