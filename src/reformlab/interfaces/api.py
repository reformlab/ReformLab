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
from typing import TYPE_CHECKING, Any

import yaml

from reformlab.interfaces.result import SimulationResult

if TYPE_CHECKING:
    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.computation.types import PopulationData
    from reformlab.governance.manifest import AssumptionEntry
    from reformlab.governance.memory import MemoryEstimate
    from reformlab.interfaces.errors import SimulationError
    from reformlab.orchestrator.runner import Step, StepError, YearState
    from reformlab.templates.portfolios.portfolio import PolicyPortfolio
    from reformlab.templates.schema import BaselineScenario, PolicyParameters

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
    config: ScenarioConfig | BaselineScenario | Mapping[str, Any] | Path,
    adapter: ComputationAdapter | None = None,
    *,
    population: PopulationData | Path | None = None,
    seed: int | None = None,
    steps: tuple[Step, ...] | None = None,
    initial_state: dict[str, Any] | None = None,
    skip_memory_check: bool = False,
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
    from reformlab.computation.types import PolicyConfig
    from reformlab.interfaces.errors import ConfigurationError
    from reformlab.orchestrator.steps import policy_step
    from reformlab.templates.policy_format import policy_to_dict
    from reformlab.templates.schema import BaselineScenario

    _check_steps(steps)
    if isinstance(config, BaselineScenario):
        if population is None:
            raise ConfigurationError(
                field_path="population",
                expected="PopulationData or Path to population file",
                actual="None",
                fix="Give the households: run_scenario(scenario, population=load_population(path), ...)",
            )
        policy = config.policy
        scenario = ScenarioConfig(
            template_name=config.name,
            policy={},
            start_year=config.year_schedule.start_year,
            end_year=config.year_schedule.end_year,
        )
    else:
        scenario = _read_scenario(config)
        policy = resolve_policy(scenario)
    if isinstance(population, Path):
        scenario, population = replace(scenario, population_path=population), None
    if seed is not None:
        scenario = replace(scenario, seed=seed)

    memory_warnings = _check_before_run(scenario, skip_memory_check)
    # The names given by the caller are recorded too, even those the typed policy does not know.
    recorded = _with_policy_type({**scenario.policy, **policy_to_dict(policy)}, policy)
    adapter = adapter or create_adapter()
    computation = policy_step(
        adapter,
        population or _load_population_data(scenario.population_path),
        PolicyConfig(policy=policy, name=scenario.template_name),
    )
    return _simulate(
        replace(scenario, policy=recorded),
        adapter,
        (computation, *(steps or ())),
        initial_state=initial_state,
        memory_warnings=memory_warnings,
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
    skip_memory_check: bool = False,
) -> SimulationResult:
    """Simulate several policies together, and record all of them in the manifest."""
    from reformlab.orchestrator.steps import policy_set_step
    from reformlab.templates.policy_format import policy_to_dict

    policies = [
        {
            "name": config.name,
            "policy_type": config.policy_type.value if config.policy_type else None,
            "policy": policy_to_dict(config.policy),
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
    computation = policy_set_step(adapter, _load_population_data(population_path), portfolio)
    return _simulate(scenario, adapter, (computation,), memory_warnings=memory_warnings)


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
    from reformlab.interfaces.errors import SimulationError
    from reformlab.templates.carbon_tax.current_law import (
        CURRENT_LAW_INCOME,
        CURRENT_LAW_RATE,
        comparison_entry,
        current_law,
    )
    from reformlab.templates.policy_format import policy_to_dict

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
            policy=policy_to_dict(current_law(years, rate)),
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
    steps: tuple[Step, ...],
    *,
    memory_warnings: list[str],
    initial_state: dict[str, Any] | None = None,
) -> SimulationResult:
    """Run the steps for each year, and write the manifest. ``scenario.policy`` is recorded as it is."""
    from reformlab import __version__
    from reformlab.computation.result_normalizer import NormalizationError
    from reformlab.governance.capture import long_horizon_warning
    from reformlab.governance.hashing import hash_file
    from reformlab.governance.manifest import RunManifest
    from reformlab.interfaces.errors import SimulationError
    from reformlab.orchestrator.panel import PanelOutput
    from reformlab.orchestrator.runner import StepError, run_years, step_name

    # Hash the file first: one edited during the run must not pass for the one used.
    path = scenario.population_path
    data_hashes = {"population": hash_file(path)} if path else {}

    try:
        states = run_years(
            range(scenario.start_year, scenario.end_year + 1),
            steps,
            seed=scenario.seed,
            initial_data=initial_state,
        )
        panel = PanelOutput.from_years(states)
    except StepError as exc:
        raise _failure(exc) from exc
    except NormalizationError as exc:
        raise SimulationError(exc.what, cause=exc, fix=exc.fix, status_code=422) from exc

    manifest = RunManifest(
        manifest_id=str(uuid.uuid4()),
        created_at=datetime.now(timezone.utc).isoformat(),
        engine_version=__version__,
        adapter_version=adapter.version(),
        policy=scenario.policy,
        seeds={"master": scenario.seed} if scenario.seed is not None else {},
        assumptions=_computed_assumptions(states),
        warnings=[*memory_warnings, *long_horizon_warning(scenario.end_year - scenario.start_year + 1)],
        step_pipeline=[step_name(step) for step in steps],
        data_hashes=data_hashes,
        population_id=scenario.population_id or "",
        population_source=scenario.population_source or "",
    )
    return SimulationResult(
        success=True,
        scenario_id=scenario.template_name,
        yearly_states=states,
        panel_output=panel,
        manifest=manifest,
    )


def _failure(error: StepError) -> SimulationError:
    """Say what stopped the run, in which year and at which step."""
    from reformlab.computation.exceptions import ApiMappingError
    from reformlab.interfaces.errors import SimulationError

    context = f"year {error.year}, step '{error.step}'"
    if error.completed:
        context += f", completed years: {sorted(error.completed)}"
    cause = error.__cause__
    if isinstance(cause, ApiMappingError):  # the user can correct it
        what, why, fix = (_sanitize_error_text(text) for text in (cause.summary, cause.reason, cause.fix))
        status_code = 422
    else:
        what = "Simulation execution failed"
        why = _sanitize_error_text(f"{type(cause).__name__}: {cause}")
        fix = f"Check the engine and the data of year {error.year}"
        status_code = 500
    return SimulationError(
        f"{what} — {why} (failure context: {context}) — {fix}",
        cause=cause if isinstance(cause, Exception) else error,
        fix=fix,
        status_code=status_code,
    )


def _check_steps(steps: tuple[Step, ...] | None) -> None:
    from reformlab.interfaces.errors import ConfigurationError

    if steps is not None and not isinstance(steps, tuple):
        raise ConfigurationError(
            field_path="steps",
            expected="a tuple of functions, or None",
            actual=type(steps).__name__,
            fix="Pass steps as a tuple, even with a single step",
        )
    for i, step in enumerate(steps or ()):
        if not callable(step):
            raise ConfigurationError(
                field_path=f"steps[{i}]",
                expected="a function (year, state) -> state",
                actual=type(step).__name__,
                fix="Give functions, or objects that can be called like one",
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
    from reformlab.templates.packs import find_template
    from reformlab.templates.policy_format import policy_from_dict, policy_to_dict

    template = find_template(scenario.template_name)
    if template is None or template.policy_type is None:
        return policy_from_dict(scenario.policy, scenario.policy_type)
    return policy_from_dict(
        {**policy_to_dict(template.policy), **scenario.policy},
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


def _computed_assumptions(states: dict[int, YearState]) -> list[AssumptionEntry]:
    """Collect the assumptions reported by the computations, for the manifest."""
    from reformlab.orchestrator.steps import COMPUTATION_RESULT_KEY

    collected: dict[str, Any] = {}
    for _, state in sorted(states.items()):
        collected |= state.data[COMPUTATION_RESULT_KEY].metadata.get("assumptions") or {}
    return [
        {"key": key, "value": value, "source": "computation", "is_default": True}
        for key, value in sorted(collected.items())
    ]


def create_adapter() -> ComputationAdapter:
    """Start OpenFisca. Nothing replaces it silently: another engine would give other figures."""
    from reformlab.interfaces.errors import ConfigurationError

    try:
        from reformlab.computation.openfisca_api_adapter import OpenFiscaApiAdapter
        from reformlab.computation.result_normalizer import LIVE_OUTPUT_VARIABLES

        return OpenFiscaApiAdapter(
            country_package="openfisca_france",
            output_variables=LIVE_OUTPUT_VARIABLES,
        )
    except Exception as exc:
        raise ConfigurationError(
            field_path="adapter",
            expected="OpenFisca",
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
