# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Public Python API: run one policy, or several together.

``run_scenario`` and ``run_policy_set`` end in the same function, ``_simulate``, which runs
the orchestrator year by year and writes the manifest.
"""

from __future__ import annotations

import logging
import os
import uuid
import warnings
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, fields, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import yaml

from reformlab.interfaces.result import SimulationResult
from reformlab.orchestrator.runner import years_kept
from reformlab.text import Refusal, Text, Written, read_written, said

if TYPE_CHECKING:
    import pyarrow as pa

    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.computation.types import PopulationData
    from reformlab.governance.manifest import AssumptionEntry
    from reformlab.governance.memory import MemoryEstimate
    from reformlab.interfaces.errors import SimulationError
    from reformlab.investment import InvestmentRun
    from reformlab.orchestrator.runner import Step, StepError, YearState
    from reformlab.templates.portfolios.portfolio import PolicyPortfolio
    from reformlab.templates.schema import PolicyParameters, Scenario

logger = logging.getLogger(__name__)

# What a run keeps: every household, or only its results by group (``indicators/groups.py``).
Keep = Literal["households", "groups"]


@dataclass(frozen=True)
class ScenarioConfig:
    """A run described by values: which policy, which years, which population.

    Attributes:
        template_name: Name of the policy. That of a shipped template gives its parameters.
        policy: Parameters of the policy. They replace those of the template: see ``resolve_policy``.
        start_year: First year simulated.
        end_year: Last year simulated.
        step_years: The results keep one year in so many, and the last one. Every year is simulated all the
            same: households that decide do so each year, and totals since the first year are complete.
        population_path: File of the population, CSV or Parquet.
        seed: Seed of random draws.
        population_id: Name of the population, for the manifest.
        population_source: "bundled" or "uploaded", for the manifest.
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
    step_years: int = 1

    @property
    def years(self) -> tuple[int, ...]:
        """The years of the results."""
        return years_kept(self.start_year, self.end_year, self.step_years)


@dataclass(frozen=True)
class MemoryCheckResult:
    """Result of pre-execution memory check.

    Attributes:
        should_warn: Whether a memory warning should be displayed.
        estimate: MemoryEstimate with usage details.
        message: What the warning says, empty without one.
    """

    should_warn: bool
    estimate: MemoryEstimate
    message: Written


def check_memory_requirements(
    scenario: ScenarioConfig, investment: InvestmentRun | None = None, policies: int = 1
) -> MemoryCheckResult:
    """Say whether a run may need more memory than the machine has, or too long to follow ``investment``."""
    from reformlab.governance.memory import estimate_memory_usage
    from reformlab.interfaces.errors import MemoryWarning

    if _should_skip_memory_check():
        return MemoryCheckResult(should_warn=False, estimate=estimate_memory_usage(0, 0), message="")

    estimate = estimate_memory_usage(
        _estimate_population_size(scenario.population_path),
        len(scenario.years),
        investment.size() if investment else None,
        policies,
    )
    too_much = estimate.exceeds_threshold or estimate.too_long
    return MemoryCheckResult(
        should_warn=too_much, estimate=estimate, message=MemoryWarning(estimate).text if too_much else ""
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
    extension = population_path.suffix.lower()
    try:
        if extension == ".parquet":
            # Read Parquet metadata for fast row count
            import pyarrow.parquet as pq

            metadata = pq.read_metadata(population_path)
            return int(metadata.num_rows)
        elif extension == ".csv":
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
    config: ScenarioConfig | Scenario | Mapping[str, Any] | Path,
    adapter: ComputationAdapter | None = None,
    *,
    population: PopulationData | Path | None = None,
    seed: int | None = None,
    steps: tuple[Step, ...] | None = None,
    initial_state: dict[str, Any] | None = None,
    skip_memory_check: bool = False,
    keep: Keep = "households",
    group_by: Sequence[str] = (),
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
        keep: ``groups`` leaves out the households at the end, see ``keep_groups``.
        group_by: Columns of the population that make the groups, at most three.

    Raises:
        ConfigurationError, ValidationErrors: The run cannot start as described.
        SimulationError: The run failed.

    Example::

        >>> scenario = Scenario(
        ...     name="carbon-tax",
        ...     year_schedule=YearSchedule(2026, 2027),
        ...     policy=CarbonTaxParameters(rate_schedule={2026: 50.0, 2027: 60.0}),
        ... )
        >>> population = load_population("data/populations/fr-types-2019/data.parquet")
        >>> result = run_scenario(scenario, population=population, adapter=adapter, seed=42)
    """
    from reformlab.indicators.groups import check_group_by
    from reformlab.interfaces.errors import ConfigurationError
    from reformlab.orchestrator.steps import policy_step
    from reformlab.templates.policy_format import policy_to_dict
    from reformlab.templates.schema import PolicyConfig, Scenario

    _check_steps(steps)
    if isinstance(config, Scenario):
        if population is None:
            raise ConfigurationError(
                field_path="population",
                expected="PopulationData or Path to population file",
                actual="None",
                fix="Give the households: run_scenario(scenario, population=load_population(path), ...)",
            )
        policy = config.policy
        scenario = ScenarioConfig(
            template_name=str(config.name),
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
    # Without a type, the policy does not know the other names given by the caller: they are recorded too
    recorded = {**scenario.policy, **policy_to_dict(policy)}
    if policy.policy_type:
        recorded["policy_type"] = policy.policy_type
    population = population or _load_population_data(scenario.population_path)
    _check_population([policy], population)
    check_group_by(population.tables.get("default"), group_by)
    adapter = adapter or create_adapter()
    computation = policy_step(adapter, population, PolicyConfig(policy=policy, name=scenario.template_name))
    result = _simulate(
        replace(scenario, policy=recorded),
        adapter,
        population,
        (computation, *(steps or ())),
        initial_state=initial_state,
        warnings=[*memory_warnings, *population.metadata.get("warnings", [])],
    )
    return keep_groups(result, keep, group_by) if keep == "groups" or group_by else result


def run_policy_set(
    portfolio: PolicyPortfolio,
    adapter: ComputationAdapter,
    *,
    start_year: int,
    end_year: int,
    step_years: int = 1,
    seed: int | None = None,
    population_path: Path | None = None,
    population_id: str | None = None,
    population_source: str | None = None,
    skip_memory_check: bool = False,
    keep: Keep = "households",
    group_by: Sequence[str] = (),
) -> SimulationResult:
    """Simulate several policies together, and record all of them in the manifest."""
    from reformlab.indicators.groups import check_group_by
    from reformlab.orchestrator.steps import policy_set_step
    from reformlab.templates.policy_format import plain, policy_to_dict

    policies = [
        {
            "name": plain(config.name),
            "policy_type": config.policy.policy_type,
            "policy": policy_to_dict(config.policy),
        }
        for config in portfolio.policies
    ]
    scenario = ScenarioConfig(
        template_name=str(portfolio.name),
        policy={"name": plain(portfolio.name), "policies": policies},
        start_year=start_year,
        end_year=end_year,
        step_years=step_years,
        population_path=population_path,
        seed=seed,
        population_id=population_id,
        population_source=population_source,
    )
    memory_warnings = _check_before_run(scenario, skip_memory_check)
    population = _load_population_data(population_path)
    _check_population([config.policy for config in portfolio.policies], population)
    check_group_by(population.tables.get("default"), group_by)
    computation = policy_set_step(adapter, population, portfolio)
    found = [*memory_warnings, *population.metadata.get("warnings", [])]
    result = _simulate(scenario, adapter, population, (computation,), warnings=found)
    return keep_groups(result, keep, group_by) if keep == "groups" or group_by else result


def keep_groups(
    result: SimulationResult, keep: Keep = "groups", group_by: Sequence[str] = ()
) -> SimulationResult:
    """Add to a run its results by tenth and by these columns, and leave out its households.

    With ``keep="households"``, they stay. Compare with current law first: it needs them.

    Raises:
        SimulationError: If the results cannot be grouped.
    """
    from reformlab.data.weights import ROW_STANDS_FOR, unit_of
    from reformlab.indicators.groups import group_households
    from reformlab.interfaces.errors import SimulationError
    from reformlab.orchestrator.steps import COMPUTATION_RESULT_KEY

    try:
        households = result.households(Text("Grouping the results", "Regrouper les résultats"))
        groups = group_households(households.table, group_by)
    except ValueError as exc:
        columns = result.panel_output.table.column_names if result.panel_output else []
        one, _ = ROW_STANDS_FOR[unit_of(columns)]
        raise SimulationError(
            Text("The results cannot be put in groups", "Les résultats ne peuvent pas être regroupés"),
            said(exc),
            Text(
                f"Keep every {one.en}, or choose a population that gives incomes",
                f"Conservez chaque {one.fr}, ou choisissez une population qui donne les revenus",
            ),
        ) from exc
    if keep == "households":
        return replace(result, groups=groups)
    states = {
        year: replace(state, data={k: v for k, v in state.data.items() if k != COMPUTATION_RESULT_KEY})
        for year, state in result.yearly_states.items()
    }
    return replace(result, groups=groups, panel_output=None, yearly_states=states)


def compare_with_current_law(
    result: SimulationResult,
    adapter: ComputationAdapter | None = None,
    *,
    population_path: Path | None,
    seed: int | None = None,
    laws: Sequence[PolicyParameters] = (),
) -> SimulationResult:
    """Add to a run what the same households have under current law.

    Current law is simulated for the same types of policy, the same years and the same population.
    The panel gets a column, the disposable income under current law, and the manifest says that the
    effects are compared with it. A run without the income of households before and after
    the policy has no effect to compare: it comes back unchanged. So does a reform of the income
    tax: it is always compared with the law of its year.

    ``laws`` are those in force, unless an earlier run is reproduced with its own.
    """
    import pyarrow.compute as pc

    from reformlab.interfaces.errors import SimulationError
    from reformlab.orchestrator.panel import PanelOutput
    from reformlab.templates.current_law import (
        CURRENT_LAW_INCOME,
        comparison_entry,
        comparison_point,
        given_by_law,
        law_in_force,
    )
    from reformlab.templates.portfolios.portfolio import PolicyPortfolio
    from reformlab.templates.schema import PolicyConfig

    keys = ("household_id", "year")
    if result.kept is None or comparison_point(result.manifest.assumptions) == "tax_law":
        return result
    need = Text("The comparison with current law", "La comparaison avec la loi actuelle")
    panel = result.households(need).table
    if not {*keys, "income", "disposable_income"} <= set(panel.column_names):
        return result

    years = sorted(result.yearly_states)
    policy = result.manifest.policy
    types = [recorded.get("policy_type", "") for recorded in policy.get("policies", [policy])]
    laws = laws or law_in_force(types, range(years[0], years[-1] + 1))
    in_force = tuple(PolicyConfig(law, f"{law.policy_type} in force") for law in laws)
    law = run_policy_set(
        PolicyPortfolio("current-law", in_force),
        adapter or create_adapter(),
        start_year=years[0],
        end_year=years[-1],
        step_years=result.manifest.step_years,
        population_path=population_path,
        seed=seed,
        skip_memory_check=True,
    )
    law_panel = law.panel_output.table if law.panel_output else None
    if law_panel is None or not all(panel.column(key).equals(law_panel.column(key)) for key in keys):
        raise SimulationError(
            Text(
                "The effects cannot be compared with current law",
                "Les effets ne peuvent pas être comparés à la loi actuelle",
            ),
            Text(
                "It could not be computed for the same households",
                "Elle n'a pas pu être calculée pour les mêmes ménages",
            ),
            Text(
                "Run the simulation again, or compare with the absence of these policies",
                "Relancez la simulation, ou comparez avec l'absence de ces politiques",
            ),
            status_code=500,
        )
    panel = panel.append_column(CURRENT_LAW_INCOME, law_panel.column("disposable_income"))
    for one in laws:  # what each gives, below zero for a tax. Several laws each have their own income
        alone = f"{one.policy_type}_disposable_income" if len(laws) > 1 else "disposable_income"
        given = pc.subtract(law_panel[alone], law_panel["income"])
        panel = panel.append_column(given_by_law(one.policy_type), given)
    assumptions = [*result.manifest.assumptions, comparison_entry(laws)]
    return replace(
        result,
        panel_output=PanelOutput(panel),
        manifest=replace(result.manifest, assumptions=assumptions),
        groups=None,  # they were made without this income
    )


def run_with_decisions(
    simulate: Callable[[ComputationAdapter], SimulationResult],
    investment: InvestmentRun,
    adapter: ComputationAdapter,
    *,
    population_path: Path | None,
    seed: int | None = None,
) -> SimulationResult:
    """Run policies while households decide what they buy, and say what their reaction changes.

    The policies are simulated twice: with what households then decide, and as if they still decided as under
    current law. The effect is the sum of the two parts, see ``indicators.effects``.

    Args:
        simulate: Runs the policies with the adapter that it receives: ``run_policy_set``, for example.
        investment: The decisions, with the policies, the households and the years of ``simulate``, and the
            laws that the effects are compared with.
    """
    from reformlab.data.weights import household_weights
    from reformlab.orchestrator.panel import PanelOutput
    from reformlab.templates.current_law import UNCHANGED_INCOME, comparison_entry

    entry = investment.entry  # a decision that cannot be used stops here, before the run
    after, before = investment.adapters(adapter)
    result, unchanged = simulate(after), simulate(before)
    need = Text("The effect of what households decide", "L'effet de ce que les ménages décident")
    panel, other = (run.households(need).table for run in (result, unchanged))
    panel = panel.append_column(UNCHANGED_INCOME, other.column("disposable_income"))
    for name, values in investment.of_households(investment.years).items():
        panel = panel.append_column(name, [values])
    left_out = result.left_out
    if left_out is not None:  # the budget of the State counts the aid of these years too
        weights = household_weights(investment.population)
        totals = [
            {name: float(values @ weights) for name, values in investment.of_households([year]).items()}
            for year in left_out["year"].to_pylist()
        ]
        for name in totals[0]:
            left_out = left_out.append_column(name, [[of_year[name] for of_year in totals]])
    assumptions = [*result.manifest.assumptions, entry]
    if not investment.reference:
        assumptions.append(comparison_entry())
    result = replace(
        result,
        panel_output=PanelOutput(panel),
        manifest=replace(result.manifest, assumptions=assumptions),
        groups=None,
        left_out=left_out,
    )
    if not investment.reference:
        return result
    return compare_with_current_law(
        result, before, population_path=population_path, seed=seed, laws=investment.reference
    )


def _simulate(
    scenario: ScenarioConfig,
    adapter: ComputationAdapter,
    population: PopulationData,
    steps: tuple[Step, ...],
    *,
    warnings: list[Any],
    initial_state: dict[str, Any] | None = None,
) -> SimulationResult:
    """Run the steps for each year, and write the manifest. ``scenario.policy`` is recorded as it is."""
    import pyarrow as pa

    from reformlab import __version__
    from reformlab.computation.result_normalizer import NormalizationError
    from reformlab.data.weights import WEIGHT_COLUMN
    from reformlab.governance.capture import long_horizon_warning, years_left_out
    from reformlab.governance.hashing import hash_file
    from reformlab.governance.manifest import RunManifest
    from reformlab.indicators.tables import sums
    from reformlab.interfaces.errors import SimulationError
    from reformlab.orchestrator.panel import PanelOutput, describe_households
    from reformlab.orchestrator.runner import StepError, run_years, step_name
    from reformlab.population.library import RECIPE_FILE, recipe_of

    # Hash the file first: one edited during the run must not pass for the one used.
    path = scenario.population_path
    data_hashes = {"population": hash_file(path)} if path else {}
    recipe = recipe_of(path, data_hashes["population"]) if path else None
    if path and recipe:
        data_hashes["recipe"] = hash_file(path.parent / RECIPE_FILE)
        warnings = list(dict.fromkeys([*warnings, *map(read_written, recipe.get("warnings", []))]))

    households = population.tables.get("default")
    left_out: list[pa.Table] = []

    def record(state: YearState) -> YearState | None:
        if state.year in scenario.years:
            return state
        table = PanelOutput.from_years({state.year: state}).table
        if households is not None:
            known = {"household_id", WEIGHT_COLUMN} & {*households.column_names}
            table, _ = describe_households(table, households.select(sorted(known)))
        left_out.append(sums(table))
        return None

    try:
        states = run_years(
            range(scenario.start_year, scenario.end_year + 1),
            steps,
            seed=scenario.seed,
            initial_data=initial_state,
            record=record,
        )
        panel = PanelOutput.from_years(states).table
    except StepError as exc:
        raise _failure(exc) from exc
    except NormalizationError as exc:
        raise SimulationError(exc.what, exc.why, exc.fix) from exc

    renamed: list[Text] = []
    if households is not None:
        panel, renamed = describe_households(panel, households)

    manifest = RunManifest(
        manifest_id=str(uuid.uuid4()),
        created_at=datetime.now(timezone.utc).isoformat(),
        engine_version=__version__,
        adapter_version=adapter.version(),
        policy=scenario.policy,
        seeds={"master": scenario.seed} if scenario.seed is not None else {},
        assumptions=[*_computed_assumptions(states), *_population_assumptions(recipe)],
        warnings=[
            *warnings,
            *long_horizon_warning(scenario.end_year - scenario.start_year + 1),
            *years_left_out(scenario.step_years if left_out else 1),
            *renamed,
        ],
        step_pipeline=[step_name(step) for step in steps],
        step_years=scenario.step_years,
        data_hashes=data_hashes,
        population_id=scenario.population_id or "",
        population_source=scenario.population_source or "",
    )
    return SimulationResult(
        success=True,
        scenario_id=scenario.template_name,
        yearly_states=states,
        panel_output=PanelOutput(panel),
        manifest=manifest,
        left_out=pa.concat_tables(left_out, promote_options="permissive") if left_out else None,
    )


def _failure(error: StepError) -> SimulationError:
    """Say what stopped the run, in which year, and at which step when it is not for the user to correct."""
    from reformlab.interfaces.errors import SimulationError

    done = ", ".join(map(str, sorted(error.completed)))
    cause = error.__cause__ or error
    correctable = isinstance(cause, Refusal)
    step = Text.same("") if correctable else Text(f", step '{error.step}'", f", étape « {error.step} »")
    where = Text(
        f"year {error.year}{step.en}{done and f', completed years: {done}'}",
        f"année {error.year}{step.fr}{done and f', années terminées : {done}'}",
    )
    if isinstance(cause, Refusal):
        what, why, fix, status_code = cause.what, cause.why, cause.fix, 422
    else:
        logger.error("event=run_failed %s", where, exc_info=cause)
        what = Text("The simulation failed", "La simulation a échoué")
        why = said(cause)
        fix = Text(
            f"Check the engine and the data of year {error.year}",
            f"Vérifiez le moteur de calcul et les données de l'année {error.year}",
        )
        status_code = 500
    return SimulationError(
        what, Text(f"{why.en} ({where.en})", f"{why.fr} ({where.fr})"), fix, status_code=status_code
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
    values = {"step_years": 1, **data}
    if not isinstance(values.get("template_name"), str) or not values["template_name"].strip():
        raise refuse(
            "template_name", "a name", values.get("template_name"), "Name the policy or its template"
        )
    if not isinstance(values.get("policy"), dict):
        raise refuse("policy", "a dict of parameters", values.get("policy"), "Give its parameters, or {}")
    for name in ("start_year", "end_year", "step_years", "seed"):
        value = values.get(name)
        if not (isinstance(value, int) and not isinstance(value, bool) or name == "seed" and value is None):
            raise refuse(name, "a whole number", value, f"Give {name} as a whole number")
    if values.get("population_path") is not None:
        values["population_path"] = Path(values["population_path"])
    return ScenarioConfig(**values)


def _check_before_run(scenario: ScenarioConfig, skip_memory_check: bool) -> list[Written]:
    """Refuse years and a file that cannot be used; warn when memory may be too short."""
    from reformlab.interfaces.errors import MemoryWarning, ValidationErrors, ValidationIssue

    issues: list[ValidationIssue] = []

    def refuse(field_path: str, expected: str, actual: Any, fix: str) -> None:
        issues.append(ValidationIssue(field_path, expected, actual, fix))

    start, end, path = scenario.start_year, scenario.end_year, scenario.population_path
    if end < start:
        refuse("scenario.end_year", f">= {start}", end, f"Set end_year to {start} or later")
    for name, year in (("start_year", start), ("end_year", end)):
        if not 1900 <= year <= 2200:
            refuse(
                f"scenario.{name}", "year in range [1900, 2200]", year, "Provide a year between 1900 and 2200"
            )
    if (step := scenario.step_years) < 1:
        refuse("scenario.step_years", ">= 1", step, "Set step_years to 1 to keep every year")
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


def resolve_policy(scenario: ScenarioConfig) -> PolicyParameters:
    """Build the typed policy: the template's parameters, then the scenario's.

    ``changes.first_rate`` gives one value inside ``changes``, and the others stay. A single number as
    ``rate_schedule`` is the rate of every year simulated.
    """
    from reformlab.templates.packs import find_template
    from reformlab.templates.policy_format import policy_from_dict, policy_to_dict

    template = find_template(scenario.template_name)
    usual = policy_to_dict(template.policy) if template else {}
    given = dict(scenario.policy)
    rate = given.get("rate_schedule")
    if isinstance(rate, int | float) and not isinstance(rate, bool):
        given["rate_schedule"] = dict.fromkeys(range(scenario.start_year, scenario.end_year + 1), rate)
    for key in [key for key in given if "." in key]:
        inside, _, name = key.partition(".")
        others = given.get(inside, usual.get(inside, {}))
        if isinstance(others, Mapping):
            given[inside] = {**others, name: given.pop(key)}
    # Two values of a template are only about the others: they go when these change
    if "changes" in given:
        usual.pop("source", None)
    if given.get("redistribution_type", "progressive_dividend") != "progressive_dividend":
        usual.pop("income_weights", None)
    policy_type = template.policy.policy_type if template else scenario.policy_type
    return policy_from_dict({**usual, **given}, policy_type)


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


def _population_assumptions(recipe: dict[str, Any] | None) -> list[AssumptionEntry]:
    """Return what was supposed to make the population, one entry for each value."""
    return [
        {
            "key": f"population.{assumption['name']}",
            "value": assumption,
            "source": "population",
            "is_default": True,
        }
        for assumption in (recipe or {}).get("assumptions", [])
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
    """Read the households of a CSV or Parquet file, one row each.

    ``reformlab.population.table.COLUMNS`` lists the columns, with their units. What may be a
    mistake in the file is in ``metadata["warnings"]``, and in the manifest of the runs.

    Raises:
        PopulationError: If the file cannot be used, with the lines to correct.

    Example::

        >>> population = load_population(Path("data/households.csv"))
        >>> result = run_scenario(scenario, population=population, adapter=adapter)
    """
    from reformlab.computation.types import PopulationData
    from reformlab.population.table import read_table

    table = read_table(Path(path))
    return PopulationData(
        tables={"default": table.households},
        metadata={"source": str(path), "warnings": list(table.warnings)},
    )


def _check_population(policies: Sequence[PolicyParameters], population: PopulationData) -> None:
    """Refuse what the recipe of the population says that it cannot answer about these policies."""
    from reformlab.population.library import DATA_FILES, RECIPE_FILE, read_recipe
    from reformlab.templates.energy_voucher import check_population
    from reformlab.templates.schema import EnergyVoucherParameters

    data = Path(str(population.metadata.get("source", "")))
    vouchers = [policy for policy in policies if isinstance(policy, EnergyVoucherParameters)]
    if vouchers and data.name in DATA_FILES and (data.parent / RECIPE_FILE).is_file():
        recipe = read_recipe(data.parent)
        for voucher in vouchers:
            check_population(voucher.changes, recipe)


def _load_population_data(path: Path | None) -> PopulationData:
    """Read the households of a run, or give a table without any when it names no file."""
    import pyarrow as pa

    from reformlab.computation.types import PopulationData

    if path is not None:
        return load_population(path)
    nobody = pa.table({"household_id": pa.array([], type=pa.int64())})
    return PopulationData(tables={"default": nobody}, metadata={"source": "empty"})
