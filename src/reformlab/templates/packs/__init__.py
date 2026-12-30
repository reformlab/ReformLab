# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy templates shipped with ReformLab: one YAML file each, in one folder per type of policy."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from reformlab.templates.loader import load_scenario_template
from reformlab.templates.schema import OfficialCost, Scenario

PACKS_DIR = Path(__file__).parent


def list_templates(policy_type: str = "*") -> list[str]:
    """Names of the shipped templates, all of them or those of one type ("carbon_tax")."""
    return [path.stem for path in sorted(PACKS_DIR.glob(f"{policy_type}/*.yaml"))]


def find_template(name: str) -> Scenario | None:
    """Return the shipped template called *name* (its file name), or None."""
    for path in PACKS_DIR.glob("*/*.yaml"):
        if path.stem == name:
            return load_scenario_template(path)
    return None


def load_template(name: str) -> Scenario:
    """Return the shipped template called *name*, or raise FileNotFoundError with the names that exist."""
    template = find_template(name)
    if template is None:
        raise FileNotFoundError(f"Template '{name}' not found. Available: {list_templates()}")
    return template


def official_cost(policy_type: str, changes: Mapping[str, float]) -> OfficialCost | None:
    """Return the official cost of a reform when it is one of those shipped, to the last value."""
    for template in map(load_template, list_templates(policy_type)):
        if template.official_cost and getattr(template.policy, "changes", None) == changes:
            return template.official_cost
    return None
