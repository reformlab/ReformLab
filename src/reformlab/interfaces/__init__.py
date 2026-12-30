# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Public interfaces for ReformLab.

This module exports the stable Python API for running simulations
and managing scenarios, including memory preflight checks.
"""

from reformlab.computation.simple_carbon_tax_adapter import SimpleCarbonTaxAdapter
from reformlab.interfaces.api import (
    MemoryCheckResult,
    ScenarioConfig,
    check_memory_requirements,
    load_population,
    run_scenario,
)
from reformlab.interfaces.errors import (
    ConfigurationError,
    MemoryWarning,
    SimulationError,
    ValidationErrors,
    ValidationIssue,
)
from reformlab.interfaces.result import SimulationResult
from reformlab.population.table import PopulationError

__all__ = [
    # Core API functions
    "run_scenario",
    "load_population",
    "check_memory_requirements",
    "SimpleCarbonTaxAdapter",
    # Result types
    "SimulationResult",
    # Configuration types
    "ScenarioConfig",
    "MemoryCheckResult",
    # Error types
    "ConfigurationError",
    "MemoryWarning",
    "PopulationError",
    "SimulationError",
    "ValidationErrors",
    "ValidationIssue",
]
