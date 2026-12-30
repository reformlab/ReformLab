# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""ReformLab: OpenFisca-first environmental policy analysis platform.

ReformLab builds data preparation, scenario templates, dynamic multi-year
orchestration with vintage tracking, indicators, governance, and user
interfaces on top of OpenFisca's tax-benefit computation engine.

Public API:
-----------
The stable Python API for running simulations and managing scenarios.

Core functions:
    - run_scenario: Execute a complete simulation (accepts typed scenarios or RunConfig)
    - load_population: Load population data from CSV/Parquet
    - run_benchmarks: Run benchmark validation suite
    - check_memory_requirements: Preflight memory-risk check before execution
    - create_scenario: Create and optionally register a scenario
    - clone_scenario: Clone an existing scenario
    - list_scenarios: List all registered scenarios
    - get_scenario: Get a scenario from the registry

Result types:
    - SimulationResult: Result of a simulation run

Configuration types:
    - RunConfig: Configuration for running a simulation (legacy path)
    - ScenarioConfig: Configuration for a scenario (legacy path)
    - MemoryCheckResult: Result payload from memory preflight checks

Error types:
    - ConfigurationError: Invalid configuration before execution
    - MemoryWarning: Memory-risk warning category for preflight alerts
    - SimulationError: Execution failure during simulation

Example, run as a test (``tests/interfaces/test_api.py``):

    >>> from reformlab import SimpleCarbonTaxAdapter, load_population, run_scenario
    >>> from reformlab.templates.schema import BaselineScenario, CarbonTaxParameters, YearSchedule
    >>> scenario = BaselineScenario(
    ...     name="carbon-tax",
    ...     year_schedule=YearSchedule(2026, 2027),
    ...     policy=CarbonTaxParameters(rate_schedule={2026: 50.0, 2027: 60.0}),  # EUR per tCO2
    ... )
    >>> population = load_population("data/populations/demo-quickstart-100.csv")  # test data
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
    PopulationResult,
    RunConfig,
    ScenarioConfig,
    SimpleCarbonTaxAdapter,
    SimulationError,
    SimulationResult,
    ValidationErrors,
    ValidationIssue,
    check_memory_requirements,
    clone_scenario,
    create_scenario,
    generate_population,
    get_scenario,
    list_scenarios,
    load_population,
    run_benchmarks,
    run_scenario,
)
from reformlab.vintage import (
    VintageCohort,
    VintageConfig,
    VintageConfigError,
    VintageState,
    VintageSummary,
    VintageTransitionError,
    VintageTransitionRule,
    VintageTransitionStep,
)
from reformlab.visualization import create_figure, show, style_axes

__version__ = "0.1.0"

__all__ = [
    # Core API functions
    "run_scenario",
    "load_population",
    "run_benchmarks",
    "check_memory_requirements",
    "SimpleCarbonTaxAdapter",
    "create_scenario",
    "clone_scenario",
    "generate_population",
    "list_scenarios",
    "get_scenario",
    # Result types
    "PopulationResult",
    "SimulationResult",
    # Configuration types
    "RunConfig",
    "ScenarioConfig",
    "MemoryCheckResult",
    # Error types
    "ConfigurationError",
    "MemoryWarning",
    "SimulationError",
    "ValidationErrors",
    "ValidationIssue",
    # Vintage types
    "VintageCohort",
    "VintageConfig",
    "VintageConfigError",
    "VintageState",
    "VintageSummary",
    "VintageTransitionError",
    "VintageTransitionRule",
    "VintageTransitionStep",
    # Visualization utilities
    "show",
    "create_figure",
    "style_axes",
    # Metadata
    "__version__",
]
