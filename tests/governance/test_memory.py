# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""How much memory a run needs."""

from __future__ import annotations

import pytest

from reformlab.governance import memory
from reformlab.governance.memory import estimate_memory_usage, get_available_memory

_GB = 1024**3


def _available(monkeypatch: pytest.MonkeyPatch, gigabytes: int) -> None:
    monkeypatch.setattr(memory, "get_available_memory", lambda: gigabytes * _GB)


def test_400_bytes_per_household_and_year_doubled() -> None:
    estimate = estimate_memory_usage(population_size=100_000, projection_years=10)
    assert estimate.estimated_bytes == 100_000 * 10 * 400 * 2
    assert estimate.estimated_gb == pytest.approx(0.75, abs=0.01)
    assert estimate.threshold_gb == 12


def test_what_households_choose_takes_memory_once_and_a_little_each_year() -> None:
    more = [
        estimate_memory_usage(1000, years, households_choose=True).estimated_bytes
        - estimate_memory_usage(1000, years).estimated_bytes
        for years in (1, 11)
    ]
    assert more == [1000 * (1250 + 50) * 2, 1000 * (1250 + 11 * 50) * 2]


@pytest.mark.parametrize(
    ("households", "available", "too_much"),
    [
        (100_000, 16, False),
        (500_000, 8, False),
        (1_000_000, 64, True),  # 15 GB: above the limit of 12, even on a large computer
        (300_000, 4, True),  # 4.5 GB: below the limit, and more than this computer has
    ],
)
def test_too_much_for_the_limit_or_for_the_computer(
    monkeypatch: pytest.MonkeyPatch, households: int, available: int, too_much: bool
) -> None:
    _available(monkeypatch, available)
    assert estimate_memory_usage(households, 20).exceeds_threshold is too_much


@pytest.mark.parametrize(
    ("value", "margin"), [("3.0", 3), ("invalid", 2), ("-1", 2), ("nan", 2), ("", 2)]
)
def test_the_margin_can_be_changed_and_a_wrong_value_is_ignored(
    monkeypatch: pytest.MonkeyPatch, value: str, margin: int
) -> None:
    monkeypatch.setenv("REFORMLAB_MEMORY_MULTIPLIER", value)
    assert estimate_memory_usage(10_000, 5).estimated_bytes == 10_000 * 5 * 400 * margin


def test_nothing_to_simulate_needs_nothing() -> None:
    assert estimate_memory_usage(0, 5).estimated_bytes == 0
    assert estimate_memory_usage(10_000, 0).estimated_bytes == 0


@pytest.mark.parametrize("sizes", [(-1, 5), (10_000, -1)])
def test_negative_sizes_are_refused(sizes: tuple[int, int]) -> None:
    with pytest.raises(ValueError, match=">= 0"):
        estimate_memory_usage(*sizes)


def test_the_free_memory_of_this_computer_is_read() -> None:
    assert 0 < get_available_memory() < 100_000 * _GB
