# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Simulation execution routes."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends

from reformlab.computation.openfisca_api_adapter import CANNOT_BE_COMPUTED, KEEP_CARBON_TAXES
from reformlab.indicators.groups import check_group_by
from reformlab.server.dependencies import (
    ResultCache,
    get_adapter,
    get_policy_sets,
    get_population_library,
    get_result_cache,
    get_result_store,
)
from reformlab.server.models import (
    GroupColumn,
    GroupColumnsResponse,
    MemoryCheckRequest,
    MemoryCheckResponse,
    RunRequest,
    RunResponse,
)
from reformlab.server.routes.portfolios import build_policy_set, policy_items
from reformlab.text import Refusal, Text, in_both, listed, said

if TYPE_CHECKING:
    import pyarrow as pa

    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.interfaces.api import ScenarioConfig
    from reformlab.interfaces.result import SimulationResult
    from reformlab.investment import InvestmentRun
    from reformlab.population.library import Origin, Population
    from reformlab.server.result_store import ResultStore
    from reformlab.templates.portfolios.portfolio import PolicyPortfolio
    from reformlab.templates.schema import PolicyConfig

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("", response_model=RunResponse)
async def run_simulation(
    body: RunRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> RunResponse:
    """Execute a simulation synchronously and return the result."""
    return simulate_and_save(body, cache, store)


def simulate_and_save(body: RunRequest, cache: ResultCache, store: ResultStore) -> RunResponse:
    """Run a simulation, and save it with its record. The MCP server calls it too.

    A run that is refused leaves nothing: the user reads why at once. One that fails is saved as such.

    Dispatch logic:
    - ``policies`` provided → simulate this set, saved or not; ``portfolio_name``
      is then only its name
    - ``portfolio_name`` alone → load this saved set and simulate all its policies
    - ``template_name`` provided → existing single-policy path
    - A set and a template provided → 422 error
    - Nothing but investment decisions → the carbon tax in force, and what changes in the decisions
    """
    from reformlab.interfaces.api import run_policy_set, run_scenario, run_with_decisions

    _validate_run_dispatch(body)

    policy_set = _requested_policy_set(body)
    if policy_set:
        _ensure_live_ready(policy_set)
    policies = policy_set.policies if policy_set else (_single_policy(body),)

    population = get_population_library().find(body.population_id) if body.population_id else None
    population_path = population.data_path if population else None
    population_source = population.origin if population else None
    if body.group_by:
        check_group_by(_households(population_path), body.group_by)
    if population:
        _check_first_year(body.start_year, population)
    adapter = get_adapter()
    template_name = body.template_name or ""
    investment = _investment_run(body, policies, population_path) if body.with_decisions else None

    run_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc).isoformat()
    result: SimulationResult | None = None
    status, refused = "failed", False
    row_count = 0

    def simulate(adapter: ComputationAdapter) -> SimulationResult:
        if policy_set is None:
            return run_scenario(_scenario_config(body, population_path, population_source), adapter)
        return run_policy_set(
            policy_set,
            adapter,
            start_year=body.start_year,
            end_year=body.end_year,
            seed=body.seed,
            population_path=population_path,
            population_id=body.population_id,
            population_source=population_source,
        )

    try:
        if investment:
            result = run_with_decisions(
                simulate,
                investment,
                adapter,
                population_path=population_path,
                seed=body.seed,
                compare_with=body.compare_with,
            )
        else:
            result = _with_comparison(simulate(adapter), body, adapter, population_path)
        result = _with_groups(result, body)
        status = "completed" if result.success else "failed"
        row_count = result.kept.shape[0] if result.kept is not None else 0
    except Refusal as exc:
        refused = exc.status_code < 500
        raise
    finally:
        if not refused:
            _persist_run_outputs(
                store=store,
                body=body,
                run_id=run_id,
                started_at=started_at,
                finished_at=datetime.now(timezone.utc).isoformat(),
                template_name=template_name,
                result=result,
                status=status,
                row_count=row_count,
                policies=policies,
                population=population,
            )

    if result is None:
        # Re-raise will have already propagated; this branch is unreachable
        # but satisfies type checker
        raise RuntimeError("Simulation failed with no result")  # pragma: no cover

    # The saved run leaves its households on disk. What could not be saved stays in memory.
    saved = store.load_from_disk(run_id)
    whole = saved is not None and (saved.panel_output is None) == (result.panel_output is None)
    cache.store(run_id, saved if saved is not None and whole else result)
    return _build_run_response(run_id, result, row_count, population_source)


def _validate_run_dispatch(body: RunRequest) -> None:
    """Validate request fields that depend on route-level dispatch semantics."""
    has_set = bool(body.portfolio_name) or body.policies is not None
    if has_set and body.template_name:
        raise Refusal(
            Text("Two things to simulate", "Deux choses à simuler"),
            Text(
                "The request gives a policy set (portfolio_name or policies) and a template (template_name)",
                "La demande donne un ensemble de politiques (portfolio_name ou policies) et un modèle "
                "(template_name)",
            ),
            Text("Give only one of them", "N'en donnez qu'un"),
        )
    if has_set or _is_about_decisions_only(body):
        return
    if not body.policy and _policy_type(body.template_name or "") is None:
        name = body.template_name or ""
        raise Refusal(
            Text("No policy to simulate", "Aucune politique à simuler"),
            Text(
                f"No template is called '{name}', and no policy was given",
                f"Aucun modèle ne s'appelle « {name} », et aucune politique n'a été donnée",
            ),
            Text(
                "Pick a template from the catalogue, or give a policy",
                "Prenez un modèle du catalogue, ou donnez une politique",
            ),
            status_code=404,
        )


def _check_first_year(year: int, population: Population) -> None:
    """Refuse a year before the data: the figures would be those of the data, under another date."""
    if (first := min(population.recipe.get("years") or [year])) > year:
        raise Refusal(
            Text(f"The year {year} cannot be simulated", f"L'année {year} ne peut pas être simulée"),
            Text(
                f"The population '{population.id}' describes {first}, and nothing here says what came before",
                f"La population « {population.id} » décrit {first}, et rien ici ne dit ce qui précède",
            ),
            Text(f"Start in {first} or later", f"Commencez en {first} ou plus tard"),
        )


def _households(population_path: Path | None) -> pa.Table | None:
    """Return the table of households of a population."""
    from reformlab.interfaces.api import load_population

    return load_population(population_path).tables["default"] if population_path else None


def _single_policy(body: RunRequest) -> PolicyConfig:
    """Return the policy of a run that has no set: a template, or the parameters given."""
    from reformlab.interfaces.api import resolve_policy
    from reformlab.templates.packs import find_template
    from reformlab.templates.schema import PolicyConfig

    template = find_template(body.template_name or "")
    return PolicyConfig(resolve_policy(_scenario_config(body, None)), template.name if template else "")


def _scenario_config(
    body: RunRequest, population_path: Path | None, population_source: Origin | None = None
) -> ScenarioConfig:
    """Describe a run of one policy: the template, and the parameters that replace its own."""
    from reformlab.interfaces.api import ScenarioConfig

    return ScenarioConfig(
        template_name=body.template_name or "",
        policy=body.policy,
        start_year=body.start_year,
        end_year=body.end_year,
        population_path=population_path,
        seed=body.seed,
        population_id=body.population_id,
        population_source=population_source,
        policy_type=body.policy_type,
    )


def _investment_run(
    body: RunRequest, configs: Sequence[PolicyConfig], population_path: Path | None
) -> InvestmentRun:
    """Compute what households decide during the run, or refuse with the reason."""
    from reformlab.interfaces.api import load_population
    from reformlab.investment import InvestmentRun, load_decisions, read_decision
    from reformlab.population.library import BEST_DOCUMENTED
    from reformlab.templates.schema import CarbonTaxParameters

    what = Text(
        "The investment decisions of households cannot be simulated",
        "Les décisions d'investissement des ménages ne peuvent pas être simulées",
    )
    fix = Text(
        f"Choose the population '{BEST_DOCUMENTED.en}', or run without these decisions",
        f"Choisissez la population « {BEST_DOCUMENTED.fr} », ou simulez sans ces décisions",
    )
    if population_path is None:
        raise Refusal(what, Text("No population was chosen", "Aucune population n'a été choisie"), fix)
    decisions = load_decisions(population_path.parent) if body.investment_decisions else ()
    if body.investment_decisions and not decisions:
        why = Text(
            "This population does not describe cars and heating systems",
            "Cette population ne décrit pas les voitures et les chauffages",
        )
        raise Refusal(what, why, fix)
    decisions += tuple(read_decision(written) for written in body.decisions)
    taxes = [config.policy for config in configs if isinstance(config.policy, CarbonTaxParameters)]
    if len(taxes) < len(configs):
        raise Refusal(
            what,
            Text(
                "Among the policies, only a carbon tax changes what households decide. For an aid, change "
                "a value of the decision",
                "Parmi les politiques, seule une taxe carbone change ce que les ménages décident. Pour une "
                "aide, changez une valeur de la décision",
            ),
            KEEP_CARBON_TAXES,
        )
    run = InvestmentRun(
        decisions,
        load_population(population_path).tables["default"],
        tuple(taxes),
        range(body.start_year, body.end_year + 1),
        changes=body.decision_changes,
    )
    try:
        run.entry  # noqa: B018 - computed here, it is kept: what is wrong is refused before the run starts
    except ValueError as exc:  # a year without a rate: the same answer as without these decisions
        fix = Text(
            "Correct the policy or the years simulated", "Corrigez la politique ou les années simulées"
        )
        raise Refusal(CANNOT_BE_COMPUTED, said(exc), fix) from exc
    return run


def _with_comparison(
    result: SimulationResult,
    body: RunRequest,
    adapter: ComputationAdapter,
    population_path: Path | None,
) -> SimulationResult:
    """Say what the effects are compared with, and compute it when it is current law."""
    from reformlab.interfaces.api import compare_with_current_law
    from reformlab.templates.carbon_tax.current_law import comparison_entry, comparison_point

    # A reform of the income tax comes with its comparison: the law of the year, whatever the choice
    if body.compare_with == "current_law" or comparison_point(result.manifest.assumptions) == "tax_law":
        return compare_with_current_law(result, adapter, population_path=population_path, seed=body.seed)
    assumptions = [*result.manifest.assumptions, comparison_entry("no_carbon_tax")]
    return replace(result, manifest=replace(result.manifest, assumptions=assumptions))


def _with_groups(result: SimulationResult, body: RunRequest) -> SimulationResult:
    """Add the results by group, and leave out the households if the request says so."""
    from reformlab.interfaces.api import keep_groups
    from reformlab.interfaces.errors import SimulationError

    try:
        return keep_groups(result, body.keep, body.group_by)
    except SimulationError:
        if body.keep == "groups" or body.group_by:
            raise
        # A household without income, for example: the run is still there to read and to export.
        logger.info("event=no_groups", exc_info=True)
        return result


def _policy_type(template_name: str) -> str | None:
    """Return the policy type of a shipped template, None for any other name."""
    from reformlab.templates.packs import find_template

    template = find_template(template_name)
    if template is None:
        return None
    return template.policy.policy_type


def _persist_run_outputs(
    *,
    store: ResultStore,
    body: RunRequest,
    run_id: str,
    started_at: str,
    finished_at: str,
    template_name: str,
    result: SimulationResult | None,
    status: str,
    row_count: int,
    policies: tuple[PolicyConfig, ...],
    population: Population | None,
) -> None:
    """Persist run metadata and available artifacts without masking execution errors."""
    from reformlab.server.result_store import ResultMetadata

    try:
        run_kind = "scenario" if body.portfolio_name is None and body.policies is None else "portfolio"
        store.save_metadata(
            run_id,
            ResultMetadata(
                run_id=run_id,
                timestamp=started_at,
                run_kind=run_kind,
                template_name=template_name or None,
                policy_type=_policy_type(template_name) or body.policy_type,
                portfolio_name=body.portfolio_name,
                start_year=body.start_year,
                end_year=body.end_year,
                population_id=body.population_id,
                seed=body.seed,
                row_count=row_count,
                manifest_id=result.manifest.manifest_id if result else "",
                scenario_id=result.scenario_id if result else "",
                adapter_version=result.manifest.adapter_version if result else "unknown",
                started_at=started_at,
                finished_at=finished_at,
                status=status,
                policies=[item.model_dump() for item in policy_items(policies)],
                population_name=population.recipe["title"] if population else None,
                population_source=population.origin if population else None,
                keep=body.keep,
                investment_decisions=body.with_decisions,
                compare_with=body.compare_with,
            ),
        )
    except Exception:
        logger.exception("event=metadata_save_failed run_id=%s", run_id)

    if result is not None and result.panel_output is not None and body.keep == "households":
        try:
            store.save_panel(run_id, result.panel_output)
        except Exception:
            logger.exception("event=panel_save_failed run_id=%s", run_id)
    if result is not None and result.groups is not None:
        try:
            store.save_groups(run_id, result.groups)
        except Exception:
            logger.exception("event=groups_save_failed run_id=%s", run_id)
    if result is not None:
        try:
            store.save_manifest(run_id, result.manifest.with_integrity_hash().to_json())
        except Exception:
            logger.exception("event=manifest_save_failed run_id=%s", run_id)


def _build_run_response(
    run_id: str,
    result: SimulationResult,
    row_count: int,
    population_source: Origin | None,
) -> RunResponse:
    """Build the stable API response for a completed run."""
    return RunResponse(
        run_id=run_id,
        success=result.success,
        scenario_id=result.scenario_id,
        years=sorted(result.yearly_states.keys()),
        row_count=row_count,
        manifest_id=result.manifest.manifest_id,
        population_source=population_source,
    )


def _requested_policy_set(body: RunRequest) -> PolicyPortfolio | None:
    """Return the policies composed on screen, or else the saved set the request names."""
    if _is_about_decisions_only(body):
        return _todays_carbon_tax(body)
    if body.policies is not None:
        unnamed = Text("Unsaved policies", "Politiques non enregistrées")
        return build_policy_set(body.portfolio_name or unnamed, "", body.policies)
    return get_policy_sets().get(str(body.portfolio_name)) if body.portfolio_name else None


def _is_about_decisions_only(body: RunRequest) -> bool:
    """Say whether the run has no policy but what it changes in the decisions, or none at all."""
    saved_set = body.portfolio_name and body.policies is None
    return body.with_decisions and not (body.template_name or body.policy or body.policies or saved_set)


def _todays_carbon_tax(body: RunRequest) -> PolicyPortfolio:
    """Return the carbon tax in force: a run that changes only decisions keeps it."""
    from reformlab.templates.carbon_tax.current_law import current_law
    from reformlab.templates.portfolios.portfolio import PolicyPortfolio
    from reformlab.templates.schema import PolicyConfig

    name = Text("Carbon tax in force", "Taxe carbone en vigueur")
    law = current_law(range(body.start_year, body.end_year + 1))
    return PolicyPortfolio(name=name, policies=(PolicyConfig(law, name),))


def _ensure_live_ready(portfolio: PolicyPortfolio) -> None:
    """Reject live runs of a set that contains policies without a simulation."""
    from reformlab.server.routes.templates import KEEP_SIMULATED, LIVE_READY_TYPES, NOT_SIMULATED

    names = [in_both(policy.name or policy.policy.policy_type) for policy in portfolio.policies]
    unavailable = listed(
        [
            Text(f"'{name.en}'", f"« {name.fr} »")
            for name, policy in zip(names, portfolio.policies, strict=True)
            if policy.policy.policy_type not in LIVE_READY_TYPES
        ]
    )
    if unavailable.en:
        raise Refusal(
            Text("These policies cannot be simulated", "Ces politiques ne peuvent pas être simulées"),
            Text(f"{unavailable.en}: {NOT_SIMULATED.en}", f"{unavailable.fr} : {NOT_SIMULATED.fr}"),
            KEEP_SIMULATED,
        )


@router.get("/group-columns", response_model=GroupColumnsResponse)
async def group_columns(population_id: str) -> GroupColumnsResponse:
    """List the columns of a population that can group the results of a run."""
    from reformlab.orchestrator.panel import kinds_of_household, meaning, values_of

    found = get_population_library().find(population_id)
    population, words = _households(found.data_path), found.recipe.get("values", {})
    assert population is not None
    columns = [
        GroupColumn(
            name=shown, meaning=meaning(name), values=values_of(population[name]), labels=words.get(name, {})
        )
        for shown, name in kinds_of_household(population).items()
    ]
    return GroupColumnsResponse(rows=population.num_rows, columns=columns)


@router.post("/memory-check", response_model=MemoryCheckResponse)
async def memory_check(body: MemoryCheckRequest) -> MemoryCheckResponse:
    """Pre-flight memory estimation for a simulation configuration."""
    from reformlab.interfaces.api import ScenarioConfig, check_memory_requirements
    from reformlab.population.table import PopulationError

    # Resolve population path from population_id so memory estimate uses
    # the actual row count instead of the 100k default.
    population_path = None
    if body.population_id:
        try:
            population_path = get_population_library().find(body.population_id).data_path
        except PopulationError:
            pass  # The run itself will say why; the estimate then takes the default size

    scenario_config = ScenarioConfig(
        template_name="",  # The policy does not change the size of a run
        policy={},
        start_year=body.start_year,
        end_year=body.end_year,
        population_path=population_path,
    )

    result = check_memory_requirements(scenario_config)

    return MemoryCheckResponse(
        should_warn=result.should_warn,
        estimated_gb=result.estimate.estimated_gb,
        available_gb=result.estimate.available_gb,
        message=result.message,
    )
