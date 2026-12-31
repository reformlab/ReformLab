# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""How much memory a run needs."""

from __future__ import annotations

import pytest

from reformlab.governance import memory
from reformlab.governance.memory import Choices, estimate_memory_usage, get_available_memory

_GB = 1024**3


def _available(monkeypatch: pytest.MonkeyPatch, gigabytes: int) -> None:
    monkeypatch.setattr(memory, "get_available_memory", lambda: gigabytes * _GB)


def test_each_household_takes_memory_once_then_each_year() -> None:
    estimate = estimate_memory_usage(population_size=100_000, projection_years=10)
    assert estimate.estimated_bytes == pytest.approx(100_000 * (450 + 10 * (140 + 60)) * 1.3)
    assert estimate.estimated_gb == pytest.approx(0.30, abs=0.01)
    three = estimate_memory_usage(100_000, 10, policies=3)
    assert three.estimated_bytes == pytest.approx(100_000 * (450 + 10 * (140 + 3 * 60)) * 1.3)
    assert (estimate.threshold_gb, estimate.minutes) == (12, 0)


def test_choices_take_memory_for_each_situation_and_group_and_every_year() -> None:
    """The results keep 3 years, and households choose in 10."""
    results = estimate_memory_usage(1000, 3).estimated_bytes
    car = Choices(kinds=500, in_groups=5000, situations=2000, followed=10_000_000, years=10)
    of_car = 1000 * (1000 + 10 * 40) + 500 * 10 * 150 + 5000 * 16 + 2000 * 800
    assert estimate_memory_usage(1000, 3, car).estimated_bytes == pytest.approx(results + of_car * 1.3, abs=2)
    # Decisions that do not touch each other are followed one after the other
    both = car + Choices(100, 9000, 100, 20_000_000, 10, ("energy_natural_gas",))
    assert both == Choices(600, 9000, 2000, 30_000_000, 10, ("energy_natural_gas",))
    assert estimate_memory_usage(1000, 3, both).minutes == pytest.approx(1.5)


@pytest.mark.parametrize(
    ("households", "available", "too_much"),
    [
        (100_000, 16, False),
        (500_000, 8, False),
        (3_000_000, 64, True),  # 16 GB: above the limit of 12, even on a large computer
        (800_000, 4, True),  # 4.3 GB: below the limit, and more than this computer has
    ],
)
def test_too_much_for_the_limit_or_for_the_computer(
    monkeypatch: pytest.MonkeyPatch, households: int, available: int, too_much: bool
) -> None:
    _available(monkeypatch, available)
    assert estimate_memory_usage(households, 20).exceeds_threshold is too_much


@pytest.mark.parametrize(
    ("value", "margin"), [("3.0", 3), ("invalid", 1.3), ("-1", 1.3), ("nan", 1.3), ("", 1.3)]
)
def test_the_margin_can_be_changed_and_a_wrong_value_is_ignored(
    monkeypatch: pytest.MonkeyPatch, value: str, margin: float
) -> None:
    monkeypatch.setenv("REFORMLAB_MEMORY_MULTIPLIER", value)
    assert estimate_memory_usage(10_000, 5).estimated_bytes == pytest.approx(10_000 * 1450 * margin)


def test_nothing_to_simulate_needs_nothing() -> None:
    assert estimate_memory_usage(0, 5).estimated_bytes == 0


@pytest.mark.parametrize("sizes", [(-1, 5), (10_000, -1)])
def test_negative_sizes_are_refused(sizes: tuple[int, int]) -> None:
    with pytest.raises(ValueError, match=">= 0"):
        estimate_memory_usage(*sizes)


def test_the_free_memory_of_this_computer_is_read() -> None:
    assert 0 < get_available_memory() < 100_000 * _GB
