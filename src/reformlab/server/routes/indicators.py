# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Indicator computation routes."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import numpy as np
from fastapi import APIRouter, Depends, HTTPException

from reformlab.data.weights import WEIGHT_COLUMN
from reformlab.server.dependencies import (
    ResultCache,
    get_population_resolver,
    get_result_cache,
    get_result_store,
)
from reformlab.server.models import (
    ComparisonData,
    ComparisonRequest,
    CrossMetricItem,
    IndicatorRequest,
    IndicatorResponse,
    PortfolioComparisonRequest,
    PortfolioComparisonResponse,
)
from reformlab.server.result_store import ResultNotFound

if TYPE_CHECKING:
    from reformlab.interfaces.api import SimulationResult
    from reformlab.server.population_resolver import PopulationResolver
    from reformlab.server.result_store import ResultMetadata, ResultStore

logger = logging.getLogger(__name__)

router = APIRouter()

VALID_INDICATOR_TYPES = {"distributional", "geographic", "welfare", "fiscal"}


def _indicator_result_to_response(
    indicator_type: str, result: Any
) -> IndicatorResponse:
    """Convert an IndicatorResult to an IndicatorResponse."""
    table = result.to_table()
    data: dict[str, list[Any]] = table.to_pydict()

    return IndicatorResponse(
        indicator_type=indicator_type,
        data=data,
        metadata=result.metadata,
        warnings=result.warnings,
        excluded_count=result.excluded_count,
    )


def _metadata_or_404(run_id: str, store: ResultStore) -> ResultMetadata:
    """Return the run's metadata, or raise a 404 when the run is unknown."""
    try:
        return store.get_metadata(run_id)
    except ResultNotFound:
        raise HTTPException(
            status_code=404,
            detail={
                "what": f"Run '{run_id}' not found",
                "why": "No metadata record exists for this run_id",
                "fix": "Check the run_id and ensure the simulation has been executed",
            },
        )


def _result_or_409(run_id: str, cache: ResultCache, store: ResultStore) -> SimulationResult:
    """Return the run's result, or raise a 409 when its households are gone."""
    result = cache.get_or_load(run_id, store)
    if result is None or result.panel_output is None:
        raise HTTPException(
            status_code=409,
            detail={
                "what": f"Run '{run_id}' data is not available",
                "why": "The simulation result has been evicted from the in-memory cache",
                "fix": "Re-run the simulation or select runs with data_available=true",
            },
        )
    return result


@router.post("/effects", response_model=IndicatorResponse)
async def compute_effects(
    body: IndicatorRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
    resolver: PopulationResolver = Depends(get_population_resolver),
) -> IndicatorResponse:
    """Mean change in household income, by year and tenth of income (0 = all households)."""
    from reformlab.indicators.effects import household_effects
    from reformlab.server.population_resolver import PopulationResolutionError
    from reformlab.templates.carbon_tax.current_law import current_law_rate
    from reformlab.templates.carbon_tax.investment import recorded_investment

    metadata = _metadata_or_404(body.run_id, store)
    result = _result_or_409(body.run_id, cache, store)
    assert result.panel_output is not None
    try:
        rows = household_effects(result.panel_output.table)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "what": f"No effect on households for run '{body.run_id}'",
                "why": str(exc),
                "fix": "Run a carbon tax on a population with one row per household",
            },
        ) from exc
    try:
        about = resolver.resolve(metadata.population_id or "").metadata
    except PopulationResolutionError:  # deleted since the run: the figures still hold
        about = {}
    fiscal = result.indicators("fiscal", by_year=True).to_table().to_pylist()
    revenue = {row["year"]: row["value"] for row in fiscal if row["metric"] == "revenue"}
    # What households gain is what the State loses, and the other way round.
    totals = [(row["year"], row["decile"], row.pop("total_effect")) for row in rows]
    budget = {year: -total for year, decile, total in totals if decile == 0}
    law_rate = current_law_rate(result.manifest.assumptions)
    return IndicatorResponse(
        indicator_type="effects",
        data={
            **{key: [row[key] for row in rows] for key in rows[0]},
            "revenue": [revenue.get(row["year"]) for row in rows],
            "budget": [budget[row["year"]] for row in rows],
        },
        metadata={
            "population_name": about.get("name") or metadata.population_id,
            "population_years": about.get("years") or [],
            # Without weights, revenue covers the rows of the file, not a country.
            "weighted": WEIGHT_COLUMN in result.panel_output.table.column_names,
            "compared_with": "no_carbon_tax" if law_rate is None else "current_law",
            "current_law_rate": law_rate,
            "investment_decisions": recorded_investment(result.manifest.assumptions) is not None,
        },
        warnings=[],
        excluded_count=0,
    )


@router.post("/investment", response_model=IndicatorResponse)
async def read_investment(
    body: IndicatorRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> IndicatorResponse:
    """Cars and heating systems of households each year, in %, with the policies and with today's law."""
    from reformlab.templates.carbon_tax.investment import recorded_investment

    _metadata_or_404(body.run_id, store)
    result = _result_or_409(body.run_id, cache, store)
    recorded = recorded_investment(result.manifest.assumptions)
    if recorded is None:
        raise HTTPException(
            status_code=422,
            detail={
                "what": f"No cars and heating systems for run '{body.run_id}'",
                "why": "It was run without investment decisions",
                "fix": "Turn on investment decisions in the scenario, then run it again",
            },
        )
    rows: list[dict[str, Any]] = []
    for year, equipment in recorded["equipment"].items():
        for name, shares in equipment.items():
            percent = {key: np.multiply(share, 100).tolist() for key, share in shares.items()}
            for key in ("policies", "current_law"):
                by_tenth = percent.pop(f"{key}_by_tenth")
                percent |= {f"{key}_d{tenth}": share for tenth, share in enumerate(by_tenth, start=1)}
            rows.append({"equipment": name, "year": int(year), **percent})
    return IndicatorResponse(
        indicator_type="investment",
        data={key: [row[key] for row in rows] for key in rows[0]},
        metadata={
            "current_law_rate": recorded["current_law_rate"],
            "assumptions": recorded["assumptions"],
            "reading": "lowest and highest: one documented value changed at a time",
        },
        warnings=[],
        excluded_count=0,
    )


@router.post("/sensitivity", response_model=IndicatorResponse)
async def compute_sensitivity(
    body: IndicatorRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
    resolver: PopulationResolver = Depends(get_population_resolver),
) -> IndicatorResponse:
    """Rerun carbon taxes with each documented variant of the population's inputs."""
    from reformlab.computation.types import deserialize_policy
    from reformlab.governance.hashing import hash_file
    from reformlab.interfaces.api import load_population
    from reformlab.interfaces.errors import ConfigurationError
    from reformlab.server.population_resolver import PopulationResolutionError
    from reformlab.templates.carbon_tax import (
        SENSITIVITY_FILE,
        carbon_tax_sensitivity,
        load_variants,
    )
    from reformlab.templates.carbon_tax.current_law import current_law, current_law_rate
    from reformlab.templates.carbon_tax.investment import recorded_investment, recorded_run
    from reformlab.templates.schema import CarbonTaxParameters

    metadata = _metadata_or_404(body.run_id, store)
    result = cache.get_or_load(body.run_id, store)

    def unavailable(why: str, fix: str) -> HTTPException:
        what = f"No sensitivity range for run '{body.run_id}'"
        return HTTPException(status_code=422, detail={"what": what, "why": why, "fix": fix})

    if result is None or metadata.status != "completed":
        raise unavailable("It needs a completed run", "Run the simulation again")
    recorded_policy = result.manifest.policy
    entries: list[dict[str, Any]] = [{"policy_type": metadata.policy_type, "policy": recorded_policy}]
    if metadata.run_kind == "portfolio":
        entries = recorded_policy.get("policies", [])
    if not entries:
        raise unavailable("This run did not record its policies", "Run the simulation again")
    policies: list[CarbonTaxParameters] = []
    for entry in entries:
        policy = deserialize_policy(entry["policy"], entry["policy_type"])
        if not isinstance(policy, CarbonTaxParameters):
            raise unavailable("Only carbon taxes have one", "Select a run with only carbon taxes")
        policies.append(policy)
    try:
        data_path = resolver.resolve(metadata.population_id or "").data_path
    except PopulationResolutionError as exc:
        raise unavailable(str(exc.args[0]["why"]), "Restore the population, then retry") from exc
    variants_path = data_path.parent / SENSITIVITY_FILE
    if not variants_path.exists():
        raise unavailable(
            f"Population '{metadata.population_id}' documents no alternative inputs",
            f"Use a population with a {SENSITIVITY_FILE} file, such as fr-deciles-2017",
        )

    recorded = result.manifest.data_hashes.get("population")
    if recorded is None:
        raise unavailable(
            "This run did not record which version of the population file it used",
            "Run the simulation again",
        )
    if not data_path.exists() or recorded != hash_file(data_path):
        raise unavailable(
            "The population file is not the one this run used, so the range would not match it",
            "Run the simulation again",
        )

    years = range(metadata.start_year, metadata.end_year + 1)
    law_rate = current_law_rate(result.manifest.assumptions)
    reference = [] if law_rate is None else [current_law(years, law_rate)]
    try:
        population = load_population(data_path).tables["default"]
        variants = load_variants(variants_path)
        if recorded_decisions := recorded_investment(result.manifest.assumptions):
            run = recorded_run(recorded_decisions, population, policies, years)
            outcomes = run.sensitivity(variants, reference)
        else:
            outcomes = {
                year: carbon_tax_sensitivity(population, policies, year, variants, reference=reference)
                for year in years
            }
    except (ValueError, KeyError, ConfigurationError) as exc:
        raise unavailable(str(exc), f"Correct the population or its {SENSITIVITY_FILE}") from exc
    rows: list[dict[str, Any]] = []
    for year in years:
        for outcome in outcomes[year]:
            rows.append(
                {
                    "year": year,
                    "variant": outcome.variant.name,
                    "label": outcome.variant.label,
                    "source": outcome.variant.source,
                    "revenue": outcome.revenue,
                    "budget": outcome.budget,
                    "mean_tax": outcome.mean_tax,
                    "mean_effect_d0": outcome.mean_effect,
                    **{
                        f"mean_tax_d{i}": value
                        for i, value in enumerate(outcome.mean_tax_by_decile, start=1)
                    },
                    **{
                        f"mean_effect_d{i}": value
                        for i, value in enumerate(outcome.mean_effect_by_decile, start=1)
                    },
                }
            )

    return IndicatorResponse(
        indicator_type="sensitivity",
        data={key: [row[key] for row in rows] for key in rows[0]},
        metadata={
            "population_id": metadata.population_id,
            "compared_with": "no_carbon_tax" if law_rate is None else "current_law",
            "reading": "range of sensitivity to documented inputs, not a confidence interval",
        },
        warnings=[],
        excluded_count=0,
    )


@router.post("/{indicator_type}", response_model=IndicatorResponse)
async def compute_indicator(
    indicator_type: str,
    body: IndicatorRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> IndicatorResponse:
    """Compute an indicator from a cached simulation result."""
    if indicator_type not in VALID_INDICATOR_TYPES:
        raise HTTPException(
            status_code=422,
            detail={
                "what": f"Invalid indicator type '{indicator_type}'",
                "why": f"Must be one of: {sorted(VALID_INDICATOR_TYPES)}",
                "fix": "Use a valid indicator type from the list",
            },
        )

    if indicator_type == "welfare":
        raise HTTPException(
            status_code=422,
            detail={
                "what": "Welfare indicator requires two simulation runs",
                "why": "Welfare compares a baseline and reform run; a single run_id is insufficient",
                "fix": "Use POST /api/comparison with baseline_run_id and reform_run_id instead",
            },
        )

    # Step 1: Check ResultStore metadata (404 if completely unknown)
    _metadata_or_404(body.run_id, store)

    # Step 2: Check cache or disk (409 if no panel data)
    result = _result_or_409(body.run_id, cache, store)

    kwargs: dict[str, Any] = {}
    if indicator_type == "distributional":
        kwargs["income_field"] = body.income_field
        kwargs["by_year"] = body.by_year
    elif indicator_type in ("geographic", "fiscal"):
        kwargs["by_year"] = body.by_year

    indicator_result = result.indicators(indicator_type, **kwargs)
    return _indicator_result_to_response(indicator_type, indicator_result)


comparison_router = APIRouter()

# ---------------------------------------------------------------------------
# Reserved label validation helpers
# ---------------------------------------------------------------------------

_RESERVED_LABEL_NAMES = frozenset(
    {"field_name", "decile", "year", "metric", "value", "region"}
)
_RESERVED_LABEL_PREFIXES = ("delta_", "pct_delta_")


def _is_safe_label(label: str) -> bool:
    """Return False if label conflicts with reserved column names/prefixes."""
    if label in _RESERVED_LABEL_NAMES:
        return False
    for prefix in _RESERVED_LABEL_PREFIXES:
        if label.startswith(prefix):
            return False
    return True


def _derive_label(run_id: str, store: ResultStore) -> str:
    """Derive a human-readable label for a run from its stored metadata."""
    try:
        meta = store.get_metadata(run_id)
        if meta.portfolio_name:
            return meta.portfolio_name
        if meta.template_name:
            return meta.template_name
        return run_id[:8]
    except ResultNotFound:
        return run_id[:8]


def _deduplicate_labels(labels: list[str]) -> list[str]:
    """Append _2, _3, ... suffixes to resolve duplicate labels."""
    seen: dict[str, int] = {}
    result: list[str] = []
    for label in labels:
        count = seen.get(label, 0)
        seen[label] = count + 1
        if count == 0:
            result.append(label)
        else:
            result.append(f"{label}_{count + 1}")
    return result


@comparison_router.post("/portfolios", response_model=PortfolioComparisonResponse)
async def compare_portfolio_runs(
    body: PortfolioComparisonRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> PortfolioComparisonResponse:
    """Compare indicator results across multiple portfolio simulation runs.

    AC-1: validates 2–5 run IDs, rejects duplicates
    AC-2: returns per-indicator comparison data for all selected runs
    AC-5: returns cross-comparison aggregate metrics
    """
    from reformlab.indicators.portfolio_comparison import (
        PortfolioComparisonConfig,
        PortfolioComparisonInput,
        compare_portfolios,
    )

    # 1. Validate run count
    if len(body.run_ids) < 2 or len(body.run_ids) > 5:
        raise HTTPException(
            status_code=422,
            detail={
                "what": f"Invalid number of run_ids: {len(body.run_ids)}",
                "why": "Comparison requires 2–5 run IDs",
                "fix": "Provide between 2 and 5 run_ids in the request body",
            },
        )

    # 1b. Validate baseline_run_id is in run_ids (if provided)
    if body.baseline_run_id is not None and body.baseline_run_id not in body.run_ids:
        raise HTTPException(
            status_code=422,
            detail={
                "what": f"baseline_run_id '{body.baseline_run_id}' is not in run_ids",
                "why": "The baseline run must be one of the selected run_ids",
                "fix": "Set baseline_run_id to one of the provided run_ids, or omit it to use the first run",
            },
        )

    # 1c. Validate no duplicates
    if len(body.run_ids) != len(set(body.run_ids)):
        seen: set[str] = set()
        dupes = [r for r in body.run_ids if r in seen or seen.add(r)]  # type: ignore[func-returns-value]
        raise HTTPException(
            status_code=422,
            detail={
                "what": f"Duplicate run_ids detected: {dupes}",
                "why": "Each run_id must be unique in the comparison request",
                "fix": "Remove duplicate run_ids from the request body",
            },
        )

    # 2. Resolve each run from store and cache/disk
    sim_results = []
    for run_id in body.run_ids:
        # Check store first (404 if completely unknown)
        try:
            store.get_metadata(run_id)
        except ResultNotFound:
            raise HTTPException(
                status_code=404,
                detail={
                    "what": f"Run '{run_id}' not found",
                    "why": "No metadata record exists for this run_id",
                    "fix": "Check the run_id and ensure the simulation has been executed",
                },
            )

        # Check cache or disk (409 if no panel data available)
        sim_result = cache.get_or_load(run_id, store)
        if sim_result is None or sim_result.panel_output is None:
            raise HTTPException(
                status_code=409,
                detail={
                    "what": f"Run '{run_id}' data is not available",
                    "why": "The simulation result has been evicted from the in-memory cache",
                    "fix": "Re-run the simulation or select runs with data_available=true",
                },
            )
        sim_results.append((run_id, sim_result))

    # 3. Derive labels
    raw_labels = [_derive_label(run_id, store) for run_id, _ in sim_results]
    labels = _deduplicate_labels(raw_labels)

    # 4. Validate labels (reserved names/prefixes)
    unsafe = [label for label in labels if not _is_safe_label(label)]
    if unsafe:
        raise HTTPException(
            status_code=422,
            detail={
                "what": f"Derived portfolio labels conflict with reserved names: {unsafe}",
                "why": "Labels cannot match reserved column names or use delta_/pct_delta_ prefixes",
                "fix": "Rename the portfolio or scenario so its derived label is not reserved",
            },
        )

    # 5. Build PortfolioComparisonInput list
    inputs = [
        PortfolioComparisonInput(label=label, panel=sim_result.panel_output)  # type: ignore[arg-type]
        for label, (_, sim_result) in zip(labels, sim_results)
    ]

    # 6. Resolve baseline label
    baseline_label: str | None = None
    if body.baseline_run_id is not None:
        idx = next(
            (i for i, (run_id, _) in enumerate(sim_results) if run_id == body.baseline_run_id),
            None,
        )
        if idx is not None:
            baseline_label = labels[idx]

    # 7. Run comparison
    indicator_types_tuple = tuple(body.indicator_types)
    # Remove "welfare" from indicator_types since it's controlled by include_welfare
    filtered_types = tuple(t for t in indicator_types_tuple if t != "welfare")

    config = PortfolioComparisonConfig(
        baseline_label=baseline_label,
        indicator_types=filtered_types,
        include_welfare=body.include_welfare,
        include_deltas=body.include_deltas,
        include_pct_deltas=body.include_pct_deltas,
    )

    try:
        result = compare_portfolios(inputs, config)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "what": "Portfolio comparison failed",
                "why": str(exc),
                "fix": "Check run_ids and ensure all runs completed successfully",
            },
        ) from exc

    # 8. Serialize result
    comparison_data: dict[str, ComparisonData] = {}
    for ind_type, comp_result in result.comparisons.items():
        table_dict: dict[str, list[Any]] = {
            k: list(v) for k, v in comp_result.table.to_pydict().items()
        }
        comparison_data[ind_type] = ComparisonData(
            columns=comp_result.table.schema.names,
            data=table_dict,
        )

    cross_metrics_list = [
        CrossMetricItem(
            criterion=m.criterion,
            best_portfolio=m.best_portfolio,
            value=m.value,
            all_values=dict(m.all_values),
        )
        for m in result.cross_metrics
    ]

    return PortfolioComparisonResponse(
        comparisons=comparison_data,
        cross_metrics=cross_metrics_list,
        portfolio_labels=list(result.portfolio_labels),
        metadata=result.metadata,
        warnings=result.warnings,
    )


@comparison_router.post("", response_model=IndicatorResponse)
async def compute_comparison(
    body: ComparisonRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> IndicatorResponse:
    """Compute welfare comparison between baseline and reform runs."""
    # Two-step lookup for baseline
    try:
        store.get_metadata(body.baseline_run_id)
    except ResultNotFound:
        raise HTTPException(
            status_code=404,
            detail={
                "what": f"Baseline run '{body.baseline_run_id}' not found",
                "why": "No metadata record exists for this run_id",
                "fix": "Check the baseline_run_id and ensure the simulation has been executed",
            },
        )

    baseline = cache.get_or_load(body.baseline_run_id, store)
    if baseline is None or baseline.panel_output is None:
        raise HTTPException(
            status_code=409,
            detail={
                "what": f"Baseline run '{body.baseline_run_id}' data is not available",
                "why": "The simulation result has been evicted from the in-memory cache",
                "fix": "Re-run the simulation or select runs with data_available=true",
            },
        )

    # Two-step lookup for reform
    try:
        store.get_metadata(body.reform_run_id)
    except ResultNotFound:
        raise HTTPException(
            status_code=404,
            detail={
                "what": f"Reform run '{body.reform_run_id}' not found",
                "why": "No metadata record exists for this run_id",
                "fix": "Check the reform_run_id and ensure the simulation has been executed",
            },
        )

    reform = cache.get_or_load(body.reform_run_id, store)
    if reform is None or reform.panel_output is None:
        raise HTTPException(
            status_code=409,
            detail={
                "what": f"Reform run '{body.reform_run_id}' data is not available",
                "why": "The simulation result has been evicted from the in-memory cache",
                "fix": "Re-run the simulation or select runs with data_available=true",
            },
        )

    indicator_result = baseline.indicators(
        "welfare",
        reform_result=reform,
        welfare_field=body.welfare_field,
        threshold=body.threshold,
    )
    return _indicator_result_to_response("welfare", indicator_result)
