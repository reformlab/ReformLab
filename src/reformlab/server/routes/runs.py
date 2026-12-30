# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Simulation execution routes."""

from __future__ import annotations

import logging
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast

from fastapi import APIRouter, Depends, HTTPException

from reformlab.server.dependencies import (
    ResultCache,
    get_adapter,
    get_population_resolver,
    get_registry,
    get_result_cache,
    get_result_store,
)
from reformlab.server.models import (
    MemoryCheckRequest,
    MemoryCheckResponse,
    RunRequest,
    RunResponse,
)
from reformlab.server.routes.portfolios import _build_portfolio

if TYPE_CHECKING:
    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.interfaces.api import ScenarioConfig, SimulationResult
    from reformlab.server.result_store import ResultStore
    from reformlab.templates.carbon_tax.investment import InvestmentRun
    from reformlab.templates.portfolios.portfolio import PolicyPortfolio
    from reformlab.templates.registry import ScenarioRegistry

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("", response_model=RunResponse)
async def run_simulation(
    body: RunRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
    registry: ScenarioRegistry = Depends(get_registry),
) -> RunResponse:
    """Execute a simulation synchronously and return the result.

    MVP: Blocks until simulation completes (<10s for 100k households).
    Auto-saves run metadata to persistent store on both success and failure.

    Dispatch logic:
    - ``policies`` provided → simulate this set, saved or not; ``portfolio_name``
      is then only its name
    - ``portfolio_name`` alone → load this saved set and simulate all its policies
    - ``template_name`` provided → existing single-policy path
    - A set and a template provided → 422 error
    """
    _validate_run_dispatch(body)

    policy_set = _requested_policy_set(body, registry)
    if policy_set and body.runtime_mode == "live":
        _ensure_live_ready(policy_set)

    adapter = _select_adapter(body)
    population_path, population_source = _resolve_population(body.population_id)
    template_name = body.template_name or ""
    law_adapter = adapter
    investment = _investment_run(body, policy_set, population_path) if body.investment_decisions else None
    if investment is not None:
        try:
            adapter, law_adapter = investment.adapters(adapter)
        except ValueError as exc:  # a year without a rate: the same answer as without purchases
            raise HTTPException(
                status_code=422,
                detail={
                    "what": "Carbon tax cannot be computed",
                    "why": str(exc),
                    "fix": "Correct the policy parameters or the years simulated.",
                },
            ) from exc

    run_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc).isoformat()
    result: SimulationResult | None = None
    status = "failed"
    row_count = 0
    portfolio_policy_count: int | None = None

    try:
        if policy_set:
            from reformlab.interfaces.api import run_policy_set

            portfolio_policy_count = policy_set.policy_count
            result = run_policy_set(
                policy_set,
                adapter,
                start_year=body.start_year,
                end_year=body.end_year,
                seed=body.seed,
                population_path=population_path,
                population_id=body.population_id,
                population_source=population_source,
                runtime_mode=body.runtime_mode,
            )
        else:
            result = _run_single_scenario(
                body=body,
                adapter=adapter,
                population_path=population_path,
                population_source=population_source,
            )

        if body.runtime_mode == "live":
            result = _with_comparison(result, body, law_adapter, population_path)
        if investment is not None:
            assumptions = [*result.manifest.assumptions, investment.entry()]
            result = replace(result, manifest=replace(result.manifest, assumptions=assumptions))

        _log_runtime_mode_mismatch(result, body.runtime_mode, run_id)
        result = _with_population_provenance(
            result,
            population_id=body.population_id,
            population_source=population_source,
        )

        cache.store(run_id, result)
        status = "completed" if result.success else "failed"
        row_count = result.panel_output.table.num_rows if result.panel_output else 0
    finally:
        finished_at = datetime.now(timezone.utc).isoformat()
        _persist_run_outputs(
            store=store,
            body=body,
            run_id=run_id,
            started_at=started_at,
            finished_at=finished_at,
            template_name=template_name,
            result=result,
            status=status,
            row_count=row_count,
            population_source=population_source,
            portfolio_policy_count=portfolio_policy_count,
        )

    if result is None:
        # Re-raise will have already propagated; this branch is unreachable
        # but satisfies type checker
        raise RuntimeError("Simulation failed with no result")  # pragma: no cover

    return _build_run_response(run_id, result, row_count, population_source)


def _validate_run_dispatch(body: RunRequest) -> None:
    """Validate request fields that depend on route-level dispatch semantics."""
    has_set = bool(body.portfolio_name) or body.policies is not None
    if has_set and body.template_name:
        raise HTTPException(
            status_code=422,
            detail={
                "what": "Ambiguous run request",
                "why": "Both a policy set (portfolio_name or policies) and template_name provided",
                "fix": "Specify a policy set or template_name, not both",
            },
        )
    if not has_set and not body.policy and _policy_type(body.template_name or "") is None:
        raise HTTPException(
            status_code=404,
            detail={
                "what": "No policy to simulate",
                "why": f"No template is called '{body.template_name or ''}', and no policy was given",
                "fix": "Pick a template from the catalogue, or save a policy set and run it",
            },
        )


def _select_adapter(body: RunRequest) -> ComputationAdapter:
    """Select the computation adapter for live or replay execution."""
    if body.runtime_mode != "replay":
        # Story 23.4 / AC-1: Default live adapter via global singleton
        return get_adapter()

    # Story 23.4 / AC-2: Replay mode creates its own precomputed adapter
    try:
        from reformlab.server.dependencies import _create_replay_adapter

        return _create_replay_adapter()
    except (FileNotFoundError, ValueError, OSError) as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "what": "Replay mode unavailable",
                "why": f"No precomputed output files found: {str(exc)}",
                "fix": (
                    "Run in live mode (default) or ensure "
                    "precomputed data files exist in the data directory"
                ),
            },
        ) from exc


def _resolve_population(population_id: str | None) -> tuple[Path | None, str | None]:
    """Resolve a request population ID into an executable data path and source."""
    if not population_id:
        return None, None

    from reformlab.server.population_resolver import PopulationResolutionError

    resolver = get_population_resolver()
    try:
        resolved = resolver.resolve(population_id)
    except PopulationResolutionError as exc:
        raise HTTPException(
            status_code=404,
            detail=exc.args[0],  # Already {"what", "why", "fix"} format
        ) from exc
    return resolved.data_path, resolved.source


def _run_single_scenario(
    *,
    body: RunRequest,
    adapter: ComputationAdapter,
    population_path: Path | None,
    population_source: str | None,
) -> SimulationResult:
    """Execute the single-policy scenario path."""
    from reformlab.interfaces.api import RunConfig, run_scenario

    run_config = RunConfig(
        scenario=_scenario_config(body, population_path, population_source),
        seed=body.seed,
        runtime_mode=body.runtime_mode,
    )
    return run_scenario(run_config, adapter=adapter)


def _scenario_config(
    body: RunRequest, population_path: Path | None, population_source: str | None = None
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
        exogenous_series=body.exogenous_series,  # Story 21.6 / AC2
        population_id=body.population_id,  # Story 23.3 / AC-2
        population_source=population_source,  # Story 23.3 / AC-2
        policy_type=body.policy_type,
    )


def _investment_run(
    body: RunRequest, policy_set: PolicyPortfolio | None, population_path: Path | None
) -> InvestmentRun:
    """Prepare what households buy during the run, or refuse with the reason."""
    from reformlab.interfaces.api import load_population, resolve_policy
    from reformlab.templates.carbon_tax.investment import INVESTMENT_FILE, InvestmentRun, load_investment
    from reformlab.templates.schema import CarbonTaxParameters

    def refused(why: str, fix: str) -> HTTPException:
        what = "Investment decisions cannot be simulated"
        return HTTPException(status_code=422, detail={"what": what, "why": why, "fix": fix})

    fix = "Choose the population fr-deciles-2017, or run without investment decisions"
    if population_path is None:
        raise refused("No population was chosen", fix)
    path = population_path.parent / INVESTMENT_FILE
    if not path.exists():
        raise refused(f"Population '{body.population_id}' does not describe cars and heating systems", fix)
    if body.runtime_mode != "live":
        raise refused("Outputs computed elsewhere are only read back", "Run in live mode")
    policies = [config.policy for config in policy_set.policies] if policy_set else []
    if policy_set is None:
        policies = [resolve_policy(_scenario_config(body, population_path))]
    taxes = [policy for policy in policies if isinstance(policy, CarbonTaxParameters)]
    if len(taxes) < len(policies):
        raise refused("Only a carbon tax changes what households buy here", "Keep only carbon taxes")
    try:
        return InvestmentRun(
            load_investment(path),
            load_population(population_path).tables["default"],
            tuple(taxes),
            range(body.start_year, body.end_year + 1),
        )
    except ValueError as exc:
        raise refused(str(exc), "Start the run later, or run without investment decisions") from exc


def _with_comparison(
    result: SimulationResult,
    body: RunRequest,
    adapter: ComputationAdapter,
    population_path: Path | None,
) -> SimulationResult:
    """Say what the effects are compared with, and compute it when it is current law."""
    from reformlab.interfaces.api import compare_with_current_law
    from reformlab.templates.carbon_tax.current_law import comparison_entry

    if body.compare_with == "current_law":
        return compare_with_current_law(result, adapter, population_path=population_path, seed=body.seed)
    assumptions = [*result.manifest.assumptions, comparison_entry("no_carbon_tax")]
    return replace(result, manifest=replace(result.manifest, assumptions=assumptions))


def _log_runtime_mode_mismatch(
    result: SimulationResult,
    requested_mode: Literal["live", "replay"],
    run_id: str,
) -> None:
    """Log when execution silently downgraded or changed runtime mode."""
    actual_mode = result.metadata.get("runtime_mode")
    if actual_mode is not None and actual_mode != requested_mode:
        logger.error(
            "event=runtime_mode_mismatch requested=%s actual=%s run_id=%s",
            requested_mode,
            actual_mode,
            run_id,
        )


def _with_population_provenance(
    result: SimulationResult,
    *,
    population_id: str | None,
    population_source: str | None,
) -> SimulationResult:
    """Patch population provenance into the manifest before cache/disk writes."""

    updated_manifest = replace(
        result.manifest,
        population_id=population_id or "",
        population_source=population_source or "",
    )
    return replace(result, manifest=updated_manifest)


def _exogenous_series_summary(
    result: SimulationResult | None,
) -> tuple[str | None, list[str] | None]:
    """Return deterministic exogenous-series hash fields for run metadata."""
    if result is None or not result.manifest.exogenous_series:
        return None, None

    import hashlib

    exog_names = list(result.manifest.exogenous_series)
    hash_input = "|".join(sorted(exog_names))
    exog_hash = hashlib.sha256(hash_input.encode("utf-8")).hexdigest()
    return exog_hash, exog_names


def _policy_type(template_name: str) -> str | None:
    """Return the policy type of a shipped template, None for any other name."""
    from reformlab.templates.packs import find_template

    template = find_template(template_name)
    if template is None or template.policy_type is None:
        return None
    return template.policy_type.value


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
    population_source: str | None,
    portfolio_policy_count: int | None,
) -> None:
    """Persist run metadata and available artifacts without masking execution errors."""
    from reformlab.server.result_store import ResultMetadata

    exog_hash, exog_names = _exogenous_series_summary(result)

    try:
        run_kind = "portfolio" if body.portfolio_name else "scenario"
        runtime_mode = result.manifest.runtime_mode if result else "live"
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
                runtime_mode=runtime_mode,
                started_at=started_at,
                finished_at=finished_at,
                status=status,
                portfolio_policy_count=portfolio_policy_count,
                exogenous_series_hash=exog_hash,
                exogenous_series_names=exog_names,
                population_source=population_source,
            ),
        )
    except Exception:
        logger.exception("event=metadata_save_failed run_id=%s", run_id)

    if result is not None and result.panel_output is not None:
        try:
            store.save_panel(run_id, result.panel_output)
        except Exception:
            logger.exception("event=panel_save_failed run_id=%s", run_id)
    if result is not None:
        try:
            store.save_manifest(run_id, result.manifest.with_integrity_hash().to_json())
        except Exception:
            logger.exception("event=manifest_save_failed run_id=%s", run_id)


def _trust_warnings(result: SimulationResult) -> list[str]:
    """Generate trust warnings for exploratory evidence assets."""
    if not result.manifest.evidence_assets:
        return []

    exploratory_assets = [
        asset.get("name", asset.get("asset_id", "unknown"))
        for asset in result.manifest.evidence_assets
        if asset.get("trust_status") in ("exploratory", "demo-only", "validation-pending")
    ]
    if not exploratory_assets:
        return []
    return [
        f"Run uses exploratory data sources: {', '.join(exploratory_assets)}. "
        "Results should not be used for production decision support."
    ]


def _build_run_response(
    run_id: str,
    result: SimulationResult,
    row_count: int,
    population_source: str | None,
) -> RunResponse:
    """Build the stable API response for a completed run."""
    return RunResponse(
        run_id=run_id,
        success=result.success,
        scenario_id=result.scenario_id,
        years=sorted(result.yearly_states.keys()),
        row_count=row_count,
        manifest_id=result.manifest.manifest_id,
        trust_warnings=_trust_warnings(result),
        # Story 23.1 / AC-4: Runtime mode from manifest
        runtime_mode=cast(Literal["live", "replay"], result.manifest.runtime_mode),
        # Story 23.2 / AC-5: Population source from resolver
        population_source=cast(
            "Literal['bundled', 'uploaded', 'generated'] | None", population_source
        ),
    )


def _requested_policy_set(body: RunRequest, registry: ScenarioRegistry) -> PolicyPortfolio | None:
    """Return the policies composed on screen, or else the saved set the request names."""
    from reformlab.templates.portfolios.portfolio import PolicyPortfolio
    from reformlab.templates.registry import ScenarioNotFoundError

    if body.policies is not None:
        return _build_portfolio(
            name=body.portfolio_name or "Unsaved policy set",
            description="",
            policies=body.policies,
        )
    if not body.portfolio_name:
        return None

    try:
        entry = registry.get(body.portfolio_name)
    except ScenarioNotFoundError:
        raise HTTPException(
            status_code=404,
            detail={
                "what": f"Policy set '{body.portfolio_name}' not found",
                "why": "It was deleted, or never saved",
                "fix": "Choose or compose another policy set in step 1, then run again",
            },
        )
    if not isinstance(entry, PolicyPortfolio):
        raise HTTPException(
            status_code=422,
            detail={
                "what": "Not a portfolio",
                "why": f"Registry entry '{body.portfolio_name}' is a scenario, not a portfolio",
                "fix": "Use template_name for single-policy scenarios",
            },
        )
    return entry


def _ensure_live_ready(portfolio: PolicyPortfolio) -> None:
    """Reject live runs of a set that contains replay-only policy types."""
    from reformlab.server.routes.templates import LIVE_READY_TYPES

    unavailable: list[str] = []
    for index, policy_cfg in enumerate(portfolio.policies):
        policy_type = policy_cfg.policy_type.value if policy_cfg.policy_type else "missing policy_type"
        if policy_type not in LIVE_READY_TYPES:
            unavailable.append(f"policy[{index}] '{policy_cfg.name or policy_type}' ({policy_type})")

    if unavailable:
        raise HTTPException(
            status_code=422,
            detail={
                "what": "This policy set cannot be simulated",
                "why": f"'{portfolio.name}' has policies without a simulation: {', '.join(unavailable)}",
                "fix": (
                    "Remove them from the set. Policy types that can be simulated: "
                    f"{', '.join(sorted(LIVE_READY_TYPES))}"
                ),
            },
        )


@router.post("/memory-check", response_model=MemoryCheckResponse)
async def memory_check(body: MemoryCheckRequest) -> MemoryCheckResponse:
    """Pre-flight memory estimation for a simulation configuration."""
    from reformlab.interfaces.api import ScenarioConfig, check_memory_requirements

    # Resolve population path from population_id so memory estimate uses
    # the actual row count instead of the 100k default.
    population_path = None
    if body.population_id:
        try:
            resolver = get_population_resolver()
            resolved = resolver.resolve(body.population_id)
            population_path = resolved.data_path
        except Exception:
            pass  # Fall back to default estimate

    scenario_config = ScenarioConfig(
        template_name=body.template_name,
        policy=body.policy,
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
