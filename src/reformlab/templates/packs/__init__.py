# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy templates shipped with ReformLab: one YAML file each, in one folder per type of policy."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from reformlab.templates.loader import load_scenario_template

if TYPE_CHECKING:
    from reformlab.templates.schema import BaselineScenario

PACKS_DIR = Path(__file__).parent


def list_templates(policy_type: str = "*") -> list[str]:
    """Names of the shipped templates, all of them or those of one type ("carbon_tax")."""
    return [path.stem for path in sorted(PACKS_DIR.glob(f"{policy_type}/*.yaml"))]


def find_template(name: str) -> BaselineScenario | None:
    """Return the shipped template called *name* (its file name), or None."""
    # Registers the custom policy types used by two of the packs.
    import reformlab.templates.energy_poverty_aid  # noqa: F401
    import reformlab.templates.vehicle_malus  # noqa: F401
    from reformlab.templates.schema import BaselineScenario

    for path in PACKS_DIR.glob("*/*.yaml"):
        if path.stem == name:
            scenario = load_scenario_template(path)
            return scenario if isinstance(scenario, BaselineScenario) else None
    return None


def load_template(name: str) -> BaselineScenario:
    """Return the shipped template called *name*, or raise FileNotFoundError with the names that exist."""
    template = find_template(name)
    if template is None:
        raise FileNotFoundError(f"Template '{name}' not found. Available: {list_templates()}")
    return template
