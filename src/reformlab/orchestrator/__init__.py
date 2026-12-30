# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Orchestrator subsystem for multi-year projections.

This module provides the yearly loop orchestrator with step-pluggable
pipeline execution for deterministic multi-year simulations.

Public API:
- Orchestrator: Main orchestrator class for executing projections
- OrchestratorConfig: Configuration for orchestrator execution
- OrchestratorResult: Result container for orchestrator execution
- YearState: State carried between years
- YearStep: Type alias for step callables
- PipelineStep: Union type for callable and protocol-based steps
- OrchestratorError: Structured error with execution context
- OrchestratorRunner: Runner adapter for run_workflow() integration
- from_workflow_config: Factory to create config from WorkflowConfig
- OrchestratorStep: Protocol for pipeline steps
- ComputationStep: Adapter invocation step for tax-benefit computation
- ComputationStepError: Error during computation step execution
- COMPUTATION_RESULT_KEY: Stable key for ComputationResult in YearState.data
- COMPUTATION_METADATA_KEY: Stable key for computation metadata
- SEED_LOG_KEY: Stable key for seed log in metadata
- STEP_EXECUTION_LOG_KEY: Stable key for step execution log in metadata
- PanelOutput: Household-by-year panel dataset from orchestrator run
- compare_panels: Helper to compare baseline and reform panels
- PANEL_VERSION: Panel format version for metadata
- PortfolioComputationStep: Portfolio execution step
- PortfolioComputationStepError: Error during portfolio step execution
- PORTFOLIO_METADATA_KEY: Stable key for portfolio metadata
- PORTFOLIO_RESULTS_KEY: Stable key for per-policy results
"""

from reformlab.orchestrator.computation_step import (
    COMPUTATION_METADATA_KEY,
    COMPUTATION_RESULT_KEY,
    ComputationStep,
    ComputationStepError,
)
from reformlab.orchestrator.errors import OrchestratorError
from reformlab.orchestrator.panel import PANEL_VERSION, PanelOutput, compare_panels
from reformlab.orchestrator.portfolio_step import (
    PORTFOLIO_METADATA_KEY,
    PORTFOLIO_RESULTS_KEY,
    PortfolioComputationStep,
    PortfolioComputationStepError,
)
from reformlab.orchestrator.runner import (
    SEED_LOG_KEY,
    STEP_EXECUTION_LOG_KEY,
    Orchestrator,
    OrchestratorRunner,
    from_workflow_config,
)
from reformlab.orchestrator.step import OrchestratorStep
from reformlab.orchestrator.types import (
    OrchestratorConfig,
    OrchestratorResult,
    PipelineStep,
    YearState,
    YearStep,
)

__all__ = [
    # Core orchestrator
    "Orchestrator",
    "OrchestratorConfig",
    "OrchestratorError",
    "OrchestratorResult",
    "OrchestratorRunner",
    "PipelineStep",
    "YearState",
    "YearStep",
    "from_workflow_config",
    # Step interface
    "OrchestratorStep",
    # Computation step
    "ComputationStep",
    "ComputationStepError",
    "COMPUTATION_RESULT_KEY",
    "COMPUTATION_METADATA_KEY",
    # Logging keys
    "SEED_LOG_KEY",
    "STEP_EXECUTION_LOG_KEY",
    # Panel output
    "PanelOutput",
    "compare_panels",
    "PANEL_VERSION",
    # Portfolio step
    "PortfolioComputationStep",
    "PortfolioComputationStepError",
    "PORTFOLIO_METADATA_KEY",
    "PORTFOLIO_RESULTS_KEY",
]
