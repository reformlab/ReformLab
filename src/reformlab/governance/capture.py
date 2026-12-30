# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Warnings that every run writes in its manifest."""

from __future__ import annotations

TESTED_MAX_HORIZON_YEARS = 20


def not_validated_warning(scenario_name: str) -> str:
    """Say that nobody marked the scenario as validated."""
    return (
        f"WARNING: Scenario '{scenario_name.strip() or 'unknown'}' (version 'unknown') is not "
        "marked as validated in registry metadata. Action: Mark this scenario as "
        "validated before relying on outputs for production decisions."
    )


def long_horizon_warning(years: int) -> list[str]:
    """Warn about a run longer than those tested; nothing otherwise."""
    if years <= TESTED_MAX_HORIZON_YEARS:
        return []
    return [
        f"WARNING: Projection horizon of {years} years exceeds tested "
        f"range (10-{TESTED_MAX_HORIZON_YEARS} years). Action: Results for years "
        "beyond tested range may have reduced credibility."
    ]
