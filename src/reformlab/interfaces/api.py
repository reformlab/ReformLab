# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Public Python API: run a carbon tax, or several policies together, on a population.

``run_scenario`` and ``run_policy_set`` end in the same function, ``_simulate``, which runs
the orchestrator year by year and writes the manifest.
"""

from __future__ import annotations

import logging
import os
import re
import uuid
import warnings
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import yaml

from reformlab.interfaces.result import SimulationResult

if TYPE_CHECKING:
    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.computation.types import PopulationData
    from reformlab.governance.memory import MemoryEstimate
    from reformlab.interfaces.errors import SimulationError
    from reformlab.orchestrator.types import OrchestratorResult, PipelineStep, YearState
    from reformlab.templates.portfolios.portfolio import PolicyPortfolio
    from reformlab.templates.schema import BaselineScenario, PolicyParameters, ReformScenario, YearSchedule

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScenarioConfig:
    """A run described by values: which policy, which years, which population.

    Attributes:
        template_name: Name of the policy. That of a shipped template gives its parameters.
        policy: Parameters of the policy. They replace those of the template.
        start_year: First year simulated.
        end_year: Last year simulated.
        population_path: File of the population, CSV or Parquet.
        seed: Seed of random draws.
        population_id: Name of the population, for the manifest.
        population_source: "bundled", "uploaded" or "generated", for the manifest.
        policy_type: Type of the policy (e.g. "carbon_tax"). Only needed when
            ``template_name`` is not a shipped template, which has its own type.
    """

    template_name: str
    policy: dict[str, Any]
    start_year: int
    end_year: int
    population_path: Path | None = None
    seed: int | None = None
    population_id: str | None = None
    population_source: str | None = None
    policy_type: str | None = None


@dataclass(frozen=True)
class MemoryCheckResult:
    """Result of pre-execution memory check.

    Attributes:
        should_warn: Whether a memory warning should be displayed.
        estimate: MemoryEstimate with usage details.
        message: Formatted warning message if applicable.
    """

    should_warn: bool
    estimate: MemoryEstimate
    message: str


def check_memory_requirements(scenario: ScenarioConfig) -> MemoryCheckResult:
    """Say whether a run may need more memory than the machine has."""
    from reformlab.governance.memory import estimate_memory_usage
    from reformlab.interfaces.errors import MemoryWarning

    if _should_skip_memory_check():
        return MemoryCheckResult(should_warn=False, estimate=estimate_memory_usage(0, 0), message="")

    estimate = estimate_memory_usage(
        _estimate_population_size(scenario.population_path),
        scenario.end_year - scenario.start_year + 1,
    )
    many_households_on_a_small_machine = (
        estimate.population_size > 500_000 and estimate.available_bytes <= 16 * 1024**3
    )
    should_warn = estimate.exceeds_threshold or many_households_on_a_small_machine
    return MemoryCheckResult(
        should_warn=should_warn,
        estimate=estimate,
        message=str(MemoryWarning(estimate)) if should_warn else "",
    )


def _should_skip_memory_check() -> bool:
    """Check if memory check should be skipped based on environment variable."""
    skip_env = os.environ.get("REFORMLAB_SKIP_MEMORY_WARNING", "").lower()
    return skip_env in ("true", "1", "yes")


def _estimate_population_size(population_path: Path | None) -> int:
    """Estimate population size from file metadata or use default.

    Args:
        population_path: Path to population file, or None.

    Returns:
        Estimated population size.
    """
    if population_path is None:
        # Default to 100k households if no population file specified
        return 100_000

    if not population_path.exists():
        # File doesn't exist yet, use default
        return 100_000

    # Try to read row count from file metadata without loading entire file
    suffixes = tuple(part.lower() for part in population_path.suffixes)
    try:
        if suffixes[-1:] in ((".parquet",), (".pq",)):
            # Read Parquet metadata for fast row count
            import pyarrow.parquet as pq

            metadata = pq.read_metadata(population_path)
            return int(metadata.num_rows)
        elif suffixes[-2:] == (".csv", ".gz") or suffixes[-1:] == (".csv",):
            # For CSV, estimate based on file size
            # Rough heuristic: ~200 bytes per row on average
            file_size = population_path.stat().st_size
            estimated_rows = file_size // 200
            return max(estimated_rows, 1000)  # At least 1k rows
    except Exception:
        # On any error, fall back to conservative default
        pass

    # Conservative default: 500k households
    # This will trigger warnings on 16GB machines
    return 500_000


def run_scenario(
    config: ScenarioConfig | BaselineScenario | ReformScenario | Mapping[str, Any] | Path,
    adapter: ComputationAdapter | None = None,
    *,
    population: PopulationData | Path | None = None,
    seed: int | None = None,
    steps: tuple[PipelineStep, ...] | None = None,
    initial_state: dict[str, Any] | None = None,
    skip_memory_check: bool = False,
    baseline: BaselineScenario | None = None,
    runtime_mode: Literal["live", "replay"] = "live",
) -> SimulationResult:
    """Simulate one policy, year by year.

    Args:
        config: The policy and the years: a typed scenario, a ``ScenarioConfig``, or the
            fields of a ``ScenarioConfig`` in a dict or a YAML file.
        adapter: Engine that computes the policy. OpenFisca if None.
        population: Households, or their file. A ``ScenarioConfig`` can name the file instead.
        seed: Seed of random draws. It replaces the one of ``config``.
        steps: Steps to run each year after the computation, in this order.
        initial_state: Data that the steps find in the first year.
        skip_memory_check: Do not compare the size of the run with the memory of the machine.
        baseline: What a ``ReformScenario`` changes. Read from the registry if None.
        runtime_mode: "live" computes; "replay" reads outputs computed elsewhere.

    Raises:
        ConfigurationError, ValidationErrors: The run cannot start as described.
        SimulationError: The run failed.

    Example::

        >>> scenario = BaselineScenario(
        ...     name="carbon-tax",
        ...     year_schedule=YearSchedule(2026, 2027),
        ...     policy=CarbonTaxParameters(rate_schedule={2026: 50.0, 2027: 60.0}),
        ... )
        >>> population = load_population("data/populations/demo-quickstart-100.csv")
        >>> result = run_scenario(scenario, population=population, adapter=adapter, seed=42)
    """
    from reformlab.computation.types import PolicyConfig, serialize_policy
    from reformlab.interfaces.errors import ConfigurationError
    from reformlab.orchestrator.computation_step import ComputationStep
    from reformlab.templates.schema import BaselineScenario, ReformScenario

    _check_steps(steps)
    version = "1.0.0"
    if isinstance(config, (BaselineScenario, ReformScenario)):
        if population is None:
            raise ConfigurationError(
                field_path="population",
                expected="PopulationData or Path to population file",
                actual="None",
                fix="Give the households: run_scenario(scenario, population=load_population(path), ...)",
            )
        policy, schedule = _policy_and_years(config, baseline)
        version = config.version
        scenario = ScenarioConfig(
            template_name=config.name,
            policy={},
            start_year=schedule.start_year,
            end_year=schedule.end_year,
        )
    else:
        scenario = _read_scenario(config)
        policy = resolve_policy(scenario)
    if isinstance(population, Path):
        scenario, population = replace(scenario, population_path=population), None
    if seed is not None:
        scenario = replace(scenario, seed=seed)

    memory_warnings = _check_before_run(scenario, skip_memory_check)
    policy = _translate_policy_for_live_execution(policy, scenario.template_name)
    # The names given by the caller are recorded too, even those the typed policy does not know.
    recorded = _with_policy_type({**scenario.policy, **serialize_policy(policy)}, policy)
    adapter = adapter or _default_adapter(runtime_mode)
    computation = ComputationStep(
        adapter=adapter,
        population=population or _load_population_data(scenario.population_path),
        policy=PolicyConfig(policy=policy, name=scenario.template_name),
    )
    return _simulate(
        replace(scenario, policy=recorded),
        adapter,
        (computation, *(steps or ())),
        initial_state=initial_state,
        runtime_mode=runtime_mode,
        memory_warnings=memory_warnings,
        version=version,
    )


def run_policy_set(
    portfolio: PolicyPortfolio,
    adapter: ComputationAdapter,
    *,
    start_year: int,
    end_year: int,
    seed: int | None = None,
    population_path: Path | None = None,
    population_id: str | None = None,
    population_source: str | None = None,
    runtime_mode: Literal["live", "replay"] = "live",
    skip_memory_check: bool = False,
) -> SimulationResult:
    """Simulate several policies together, and record all of them in the manifest."""
    from reformlab.computation.types import serialize_policy
    from reformlab.orchestrator.portfolio_step import PortfolioComputationStep

    policies = [
        {
            "name": config.name,
            "policy_type": config.policy_type.value if config.policy_type else None,
            "policy": serialize_policy(config.policy),
        }
        for config in portfolio.policies
    ]
    scenario = ScenarioConfig(
        template_name=portfolio.name,
        policy={"name": portfolio.name, "policies": policies},
        start_year=start_year,
        end_year=end_year,
        population_path=population_path,
        seed=seed,
        population_id=population_id,
        population_source=population_source,
    )
    memory_warnings = _check_before_run(scenario, skip_memory_check)
    computation = PortfolioComputationStep(
        adapter=adapter,
        population=_load_population_data(population_path),
        portfolio=portfolio,
        runtime_mode=runtime_mode,
    )
    return _simulate(
        scenario, adapter, (computation,), runtime_mode=runtime_mode, memory_warnings=memory_warnings
    )


def compare_with_current_law(
    result: SimulationResult,
    adapter: ComputationAdapter | None = None,
    *,
    population_path: Path | None,
    seed: int | None = None,
    rate: float | None = None,
) -> SimulationResult:
    """Add to a run of carbon taxes what the same households have under current law.

    Current law is simulated for the same years and the same population. The panel gets
    a column, the disposable income under current law, and the manifest says that the
    effects are compared with it. A run without the income of households before and after
    the policy has no effect to compare: it comes back unchanged.

    ``rate`` is the one in force, in EUR per tonne of CO2, unless an earlier run is reproduced.
    """
    from reformlab.computation.types import serialize_policy
    from reformlab.interfaces.errors import SimulationError
    from reformlab.templates.carbon_tax.current_law import (
        CURRENT_LAW_INCOME,
        CURRENT_LAW_RATE,
        comparison_entry,
        current_law,
    )

    keys = ("household_id", "year")
    if result.panel_output is None:
        return result
    panel = result.panel_output.table
    if not {*keys, "income", "disposable_income"} <= set(panel.column_names):
        return result

    rate = CURRENT_LAW_RATE if rate is None else rate
    years = sorted(result.yearly_states)
    law = run_scenario(
        ScenarioConfig(
            template_name="current-law",
            policy=serialize_policy(current_law(years, rate)),
            policy_type="carbon_tax",
            start_year=years[0],
            end_year=years[-1],
            population_path=population_path,
            seed=seed,
        ),
        adapter=adapter,
        skip_memory_check=True,
    )
    law_panel = law.panel_output.table if law.panel_output else None
    if law_panel is None or not all(panel.column(key).equals(law_panel.column(key)) for key in keys):
        raise SimulationError(
            "Current law could not be computed for the same households",
            fix="Run the simulation again, or compare with no carbon tax",
        )
    panel = panel.append_column(CURRENT_LAW_INCOME, law_panel.column("disposable_income"))
    assumptions = [*result.manifest.assumptions, comparison_entry("current_law", rate)]
    return replace(
        result,
        panel_output=replace(result.panel_output, table=panel),
        manifest=replace(result.manifest, assumptions=assumptions),
    )


def _simulate(
    scenario: ScenarioConfig,
    adapter: ComputationAdapter,
    steps: tuple[PipelineStep, ...],
    *,
    runtime_mode: Literal["live", "replay"],
    memory_warnings: list[str],
    initial_state: dict[str, Any] | None = None,
    version: str = "1.0.0",
) -> SimulationResult:
    """Run the steps for each year, and write the manifest. ``scenario.policy`` is recorded as it is."""
    from reformlab import __version__
    from reformlab.computation.result_normalizer import NormalizationError, create_live_normalizer
    from reformlab.governance.capture import long_horizon_warning, not_validated_warning
    from reformlab.governance.hashing import hash_input_artifacts
    from reformlab.governance.manifest import RunManifest
    from reformlab.interfaces.errors import SimulationError
    from reformlab.orchestrator.panel import PanelOutput
    from reformlab.orchestrator.runner import Orchestrator
    from reformlab.orchestrator.types import OrchestratorConfig

    # Hash the file first: one edited during the run must not pass for the one used.
    path = scenario.population_path
    data_hashes = hash_input_artifacts({"population": path}) if path else {}

    outcome = Orchestrator(
        OrchestratorConfig(
            start_year=scenario.start_year,
            end_year=scenario.end_year,
            initial_state=dict(initial_state or {}),
            seed=scenario.seed,
            step_pipeline=steps,
        )
    ).run()
    if not outcome.success:
        raise _failure(outcome)

    try:
        panel = PanelOutput.from_orchestrator_result(
            outcome,
            # Outputs computed elsewhere already have the names used here
            normalizer=create_live_normalizer(mapping_config=None) if runtime_mode == "live" else None,
        )
    except NormalizationError as exc:
        raise SimulationError(exc.what, cause=exc, fix=exc.fix, status_code=422) from exc

    adapter_version = _safe_adapter_version(adapter)
    manifest = RunManifest(
        manifest_id=str(uuid.uuid4()),
        created_at=datetime.now(timezone.utc).isoformat(),
        engine_version=__version__,
        openfisca_version=adapter_version,
        adapter_version=adapter_version,
        scenario_version=version,
        policy=scenario.policy,
        seeds={"master": scenario.seed} if scenario.seed is not None else {},
        assumptions=_computed_assumptions(outcome.yearly_states),  # type: ignore[arg-type]
        warnings=[
            not_validated_warning(scenario.template_name),
            *memory_warnings,
            *long_horizon_warning(scenario.end_year - scenario.start_year + 1),
        ],
        step_pipeline=outcome.metadata["step_pipeline"],
        data_hashes=data_hashes,
        runtime_mode=runtime_mode,
        population_id=scenario.population_id or "",
        population_source=scenario.population_source or "",
    )
    return SimulationResult(
        success=True,
        scenario_id=scenario.template_name,
        yearly_states=outcome.yearly_states,
        panel_output=panel,
        manifest=manifest,
        metadata={**outcome.metadata, "runtime_mode": runtime_mode},
    )


def _failure(outcome: OrchestratorResult) -> SimulationError:
    """Say what stopped the run, in which year and at which step."""
    from reformlab.computation.exceptions import ApiMappingError
    from reformlab.interfaces.errors import SimulationError

    completed = sorted(outcome.yearly_states)
    context = f"year {outcome.failed_year}, step '{outcome.failed_step}'"
    if completed:
        context += f", completed years: {completed}"

    cause = _unwrap_original_error(outcome.metadata["original_error"])
    if isinstance(cause, ApiMappingError):  # The user can correct it
        what = _sanitize_error_text(cause.summary)
        why, fix = _sanitize_error_text(cause.reason), _sanitize_error_text(cause.fix)
        status_code = 422
    else:
        what, why = "Simulation execution failed", _sanitize_error_text(outcome.errors[0])
        fix = f"Check adapter configuration and input data for year {outcome.failed_year}"
        status_code = 500
    return SimulationError(
        f"{what} — {why} (failure context: {context}) — {fix}",
        cause=cause,
        fix=fix,
        status_code=status_code,
        partial_states=outcome.yearly_states,
    )


def _check_steps(steps: tuple[PipelineStep, ...] | None) -> None:
    from reformlab.interfaces.errors import ConfigurationError

    if steps is not None and not isinstance(steps, tuple):
        raise ConfigurationError(
            field_path="steps",
            expected="tuple of PipelineStep instances or None",
            actual=type(steps).__name__,
            fix="Pass steps as a tuple, even with a single step",
        )
    for i, step in enumerate(steps or ()):
        if not (callable(step) or callable(getattr(step, "execute", None))):
            raise ConfigurationError(
                field_path=f"steps[{i}]",
                expected="callable or object with execute() method",
                actual=type(step).__name__,
                fix="Each step must be callable or implement the OrchestratorStep protocol",
            )


def _read_scenario(config: ScenarioConfig | Mapping[str, Any] | Path) -> ScenarioConfig:
    """Return the scenario described by an object, by a dict or by a YAML file."""
    from reformlab.interfaces.errors import ConfigurationError

    if isinstance(config, ScenarioConfig):
        return config

    def refuse(field_path: str, expected: str, actual: Any, fix: str) -> ConfigurationError:
        return ConfigurationError(field_path=field_path, expected=expected, actual=actual, fix=fix)

    if isinstance(config, Path):
        try:
            data = yaml.safe_load(config.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise refuse("config", "a readable YAML file", str(config), str(exc)) from exc
    else:
        data = config
    if not isinstance(data, Mapping):
        raise refuse("config", "ScenarioConfig, dict or YAML file", type(data).__name__, "Give its fields")

    known = {field.name for field in fields(ScenarioConfig)}
    if unknown := sorted(set(data) - known):
        raise refuse("config", f"only the fields {sorted(known)}", unknown, "Remove or rename these fields")
    values = dict(data)
    if not isinstance(values.get("template_name"), str) or not values["template_name"].strip():
        raise refuse(
            "template_name", "a name", values.get("template_name"), "Name the policy or its template"
        )
    if not isinstance(values.get("policy"), dict):
        raise refuse("policy", "a dict of parameters", values.get("policy"), "Give its parameters, or {}")
    for name in ("start_year", "end_year", "seed"):
        value = values.get(name)
        if not (isinstance(value, int) and not isinstance(value, bool) or name == "seed" and value is None):
            raise refuse(name, "a whole number", value, f"Give {name} as a whole number")
    if values.get("population_path") is not None:
        values["population_path"] = Path(values["population_path"])
    return ScenarioConfig(**values)


def _check_before_run(scenario: ScenarioConfig, skip_memory_check: bool) -> list[str]:
    """Refuse years and a file that cannot be used; warn when memory may be too short."""
    from reformlab.interfaces.errors import MemoryWarning, ValidationErrors, ValidationIssue

    issues: list[ValidationIssue] = []

    def refuse(field_path: str, expected: str, actual: Any, fix: str) -> None:
        message = f"Configuration error at '{field_path}' — Expected {expected}, got {actual!r} — {fix}"
        issues.append(ValidationIssue(field_path, expected, actual, fix, message))

    start, end, path = scenario.start_year, scenario.end_year, scenario.population_path
    if end < start:
        refuse("scenario.end_year", f">= {start}", end, f"Set end_year to {start} or later")
    for name, year in (("start_year", start), ("end_year", end)):
        if not 1900 <= year <= 2200:
            refuse(
                f"scenario.{name}", "year in range [1900, 2200]", year, "Provide a year between 1900 and 2200"
            )
    if path is not None and not path.exists():
        refuse("scenario.population_path", "existing file", str(path), f"Ensure the file exists at {path}")
    if issues:
        raise ValidationErrors(issues)

    if skip_memory_check:
        return []
    check = check_memory_requirements(scenario)
    if not check.should_warn:
        return []
    warnings.warn(MemoryWarning(check.estimate), stacklevel=3)
    logger.warning(check.message)
    return [check.message]


def _policy_and_years(
    scenario: BaselineScenario | ReformScenario, baseline: BaselineScenario | None
) -> tuple[PolicyParameters, YearSchedule]:
    """Return the parameters and the years of a typed scenario; a reform takes the rest from its baseline."""
    from reformlab.interfaces.errors import ConfigurationError
    from reformlab.templates.reform import resolve_reform_definition
    from reformlab.templates.registry import RegistryError, ScenarioRegistry
    from reformlab.templates.schema import BaselineScenario

    if isinstance(scenario, BaselineScenario):
        return scenario.policy, scenario.year_schedule
    if baseline is None:
        try:
            saved = ScenarioRegistry().get(scenario.baseline_ref)
        except RegistryError:
            saved = None
        if not isinstance(saved, BaselineScenario):
            raise ConfigurationError(
                field_path="baseline",
                expected="BaselineScenario (via baseline= or registry lookup)",
                actual=type(saved).__name__ if saved else "None",
                fix="Provide baseline= argument explicitly, or register the "
                f"baseline scenario '{scenario.baseline_ref}' before running",
            )
        baseline = saved
    policy = resolve_reform_definition(scenario, baseline).policy
    return policy, scenario.year_schedule or baseline.year_schedule


_ERROR_PREFIX_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*Error:\s*")


def _sanitize_error_text(value: str) -> str:
    """Normalize low-level error text for user-facing API messages."""
    text = " ".join(value.strip().split())
    if not text:
        return ""
    if "traceback" in text.lower():
        return "An internal error occurred"
    cleaned = _ERROR_PREFIX_RE.sub("", text)
    return cleaned.strip(" :-")


def resolve_policy(scenario: ScenarioConfig) -> PolicyParameters:
    """Build the typed policy: the template's parameters, then the scenario's."""
    from reformlab.computation.types import deserialize_policy, serialize_policy
    from reformlab.templates.packs import find_template

    template = find_template(scenario.template_name)
    if template is None or template.policy_type is None:
        return deserialize_policy(scenario.policy, scenario.policy_type)
    return deserialize_policy(
        {**serialize_policy(template.policy), **scenario.policy},
        template.policy_type.value,
    )


def _with_policy_type(parameters: dict[str, Any], policy: PolicyParameters) -> dict[str, Any]:
    """Add the type of the policy to its recorded parameters: a replication needs it."""
    from reformlab.templates.exceptions import TemplateError
    from reformlab.templates.schema import infer_policy_type

    try:
        return {**parameters, "policy_type": infer_policy_type(policy).value}
    except TemplateError:  # The type was never given
        return parameters


def _computed_assumptions(yearly_states: dict[int, YearState]) -> list[dict[str, Any]]:
    """Collect the assumptions reported by the computations, for the manifest."""
    from reformlab.orchestrator.computation_step import COMPUTATION_RESULT_KEY

    collected: dict[str, Any] = {}
    for year in sorted(yearly_states):
        result = yearly_states[year].data.get(COMPUTATION_RESULT_KEY)
        metadata = getattr(result, "metadata", None)
        if isinstance(metadata, dict):
            collected.update(metadata.get("assumptions") or {})
    return [
        {"key": key, "value": value, "source": "computation", "is_default": True}
        for key, value in sorted(collected.items())
    ]


def _translate_policy_for_live_execution(
    policy: Any,
    template_name: str,
) -> Any:
    """Translate domain policy for live OpenFisca execution.

    Story 24.2: Domain-layer translation boundary. Validates and passes
    through PolicyParameters for adapter consumption. Wraps TranslationError
    as ConfigurationError for API consistency.

    Args:
        policy: Domain policy parameters (SubsidyParameters, etc.).
        template_name: Template name for error messages.

    Returns:
        The validated policy, ready for adapter consumption.

    Raises:
        ConfigurationError: If policy cannot be translated or is unsupported.
    """
    from reformlab.computation.translator import TranslationError, translate_policy
    from reformlab.interfaces.errors import ConfigurationError
    from reformlab.templates.exceptions import TemplateError

    try:
        return translate_policy(policy, template_name)
    except TemplateError:
        # Policy type cannot be inferred (e.g. base PolicyParameters from
        # deserialization without policy_type). Pass through — existing
        # adapters handle these directly.
        return policy
    except TranslationError as exc:
        raise ConfigurationError(
            field_path=f"policy.{template_name}",
            expected="Translatable policy parameters",
            actual=exc.why,
            fix=exc.fix,
        ) from exc


def _unwrap_original_error(exc: Exception) -> Exception:
    """Unwrap nested ``original_error`` links to reach root cause."""
    current: Exception = exc
    seen_ids: set[int] = set()
    while id(current) not in seen_ids:
        seen_ids.add(id(current))
        nested = getattr(current, "original_error", None)
        if isinstance(nested, Exception):
            current = nested
            continue
        break
    return current


def _default_adapter(runtime_mode: Literal["live", "replay"]) -> ComputationAdapter:
    """OpenFisca, or the files computed elsewhere in replay mode."""
    from reformlab.computation.openfisca_adapter import OpenFiscaAdapter
    from reformlab.interfaces.errors import ConfigurationError

    if runtime_mode == "live":
        return _create_live_adapter()
    data_dir = Path(os.environ.get("REFORMLAB_OPENFISCA_DATA_DIR", "data/openfisca"))
    try:
        return OpenFiscaAdapter(data_dir=data_dir)
    except Exception as exc:
        raise ConfigurationError(
            field_path="adapter",
            expected="a folder of precomputed files",
            actual=str(data_dir),
            fix="Set REFORMLAB_OPENFISCA_DATA_DIR to that folder, or pass an adapter",
        ) from exc


def _create_live_adapter() -> ComputationAdapter:
    """Start OpenFisca. Nothing replaces it silently: another engine would give other figures."""
    from reformlab.interfaces.errors import ConfigurationError

    try:
        from reformlab.computation.openfisca_api_adapter import OpenFiscaApiAdapter
        from reformlab.computation.result_normalizer import _DEFAULT_LIVE_OUTPUT_VARIABLES

        return OpenFiscaApiAdapter(
            country_package="openfisca_france",
            output_variables=_DEFAULT_LIVE_OUTPUT_VARIABLES,
        )
    except Exception as exc:
        raise ConfigurationError(
            field_path="adapter",
            expected="initializable live OpenFisca adapter",
            actual=str(exc),
            fix=(
                "Install OpenFisca: uv sync --extra openfisca. For a demo without it, "
                "pass adapter=SimpleCarbonTaxAdapter()"
            ),
        ) from exc


def load_population(path: Path | str) -> PopulationData:
    """Load population data from a CSV or Parquet file.

    This is the public helper for loading population data for direct-scenario
    execution. It normalizes file paths into ``PopulationData`` objects.

    Args:
        path: Path to a population file (.csv, .csv.gz, .parquet, .pq).

    Returns:
        PopulationData wrapping the loaded table.

    Raises:
        ConfigurationError: If the file format is unsupported or unreadable.

    Example::

        >>> population = load_population(Path("data/households.csv"))
        >>> result = run_scenario(scenario, population=population, adapter=adapter)
    """
    from reformlab.computation.types import PopulationData

    result = _load_population_data(Path(path))
    if not isinstance(result, PopulationData):
        return PopulationData(tables={"default": result}, metadata={"source": str(path)})
    return result


def _load_population_data(population_path: Path | None) -> Any:
    """Load population input as PopulationData for the computation step."""
    import pyarrow as pa
    import pyarrow.csv as pa_csv
    import pyarrow.parquet as pq

    from reformlab.computation.types import PopulationData
    from reformlab.interfaces.errors import ConfigurationError

    if population_path is None:
        return PopulationData(
            tables={"default": pa.table({"household_id": pa.array([], type=pa.int64())})},
            metadata={"source": "empty"},
        )

    suffixes = tuple(part.lower() for part in population_path.suffixes)
    try:
        if suffixes[-2:] == (".csv", ".gz") or suffixes[-1:] == (".csv",):
            table = pa_csv.read_csv(population_path)
        elif suffixes[-1:] in ((".parquet",), (".pq",)):
            table = pq.read_table(population_path)
        else:
            raise ConfigurationError(
                field_path="scenario.population_path",
                expected=".csv, .csv.gz, .parquet, or .pq file",
                actual=str(population_path),
                fix="Provide a population file in CSV, CSV.GZ, or Parquet format",
            )
    except ConfigurationError:
        raise
    except Exception as exc:
        raise ConfigurationError(
            field_path="scenario.population_path",
            expected="readable population dataset",
            actual=str(population_path),
            fix=f"Ensure {population_path} is a valid and readable population dataset file",
        ) from exc

    return PopulationData(
        tables={"default": table},
        metadata={"source": str(population_path)},
    )


def _safe_adapter_version(adapter: ComputationAdapter) -> str:
    """Return adapter version defensively for manifest packaging."""
    version_method = getattr(adapter, "version", None)
    if not callable(version_method):
        return "unknown"
    try:
        version = version_method()
    except Exception:
        return "unknown"
    return str(version) if version else "unknown"
