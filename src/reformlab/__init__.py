# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""ReformLab: OpenFisca-first environmental policy analysis platform.

ReformLab builds data preparation, scenario templates, multi-year runs, indicators,
governance and user interfaces on top of OpenFisca's tax-benefit computation engine.

Public API:
-----------
The stable Python API for running simulations and managing scenarios.

Core functions:
    - run_scenario: Simulate one policy, year by year
    - load_population: Read a table with one row per household, CSV or Parquet
    - check_memory_requirements: Preflight memory-risk check before execution

Result types:
    - SimulationResult: Result of a simulation run

Configuration types:
    - ScenarioConfig: A run described by values, instead of a typed scenario
    - MemoryCheckResult: Result payload from memory preflight checks

Error types:
    - ConfigurationError: Invalid configuration before execution
    - PopulationError: Table that cannot be used, with the lines to correct
    - MemoryWarning: Memory-risk warning category for preflight alerts
    - SimulationError: Execution failure during simulation

Example, run as a test (``tests/interfaces/test_api.py``):

    >>> from reformlab import SimpleCarbonTaxAdapter, load_population, run_scenario
    >>> from reformlab.templates.schema import Scenario, CarbonTaxParameters, YearSchedule
    >>> scenario = Scenario(
    ...     name="carbon-tax",
    ...     year_schedule=YearSchedule(2026, 2027),
    ...     policy=CarbonTaxParameters(rate_schedule={2026: 50.0, 2027: 60.0}),  # EUR per tCO2
    ... )
    >>> population = load_population("tests/fixtures/populations/made-up-100/data.csv")
    >>> adapter = SimpleCarbonTaxAdapter()
    >>> result = run_scenario(scenario, population=population, adapter=adapter, seed=42)
    >>> print(result)
    SimulationResult(SUCCESS, scenario='carbon-tax', years=2026-2027, ...)

For more details, see the documentation at: https://reformlab.readthedocs.io
"""

from reformlab.interfaces import (
    ConfigurationError,
    MemoryCheckResult,
    MemoryWarning,
    PopulationError,
    ScenarioConfig,
    SimpleCarbonTaxAdapter,
    SimulationError,
    SimulationResult,
    ValidationErrors,
    ValidationIssue,
    check_memory_requirements,
    load_population,
    run_scenario,
)
from reformlab.visualization import create_figure, show, style_axes

__version__ = "0.1.0"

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
    # Visualization utilities
    "show",
    "create_figure",
    "style_axes",
    # Metadata
    "__version__",
]
