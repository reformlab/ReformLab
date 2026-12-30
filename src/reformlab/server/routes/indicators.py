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
    CrossMetricItem,
    IndicatorRequest,
    IndicatorResponse,
    PortfolioComparisonRequest,
    PortfolioComparisonResponse,
)
from reformlab.server.result_store import ResultNotFound

if TYPE_CHECKING:
    from reformlab.interfaces.result import SimulationResult
    from reformlab.server.population_resolver import PopulationResolver
    from reformlab.server.result_store import ResultMetadata, ResultStore

logger = logging.getLogger(__name__)

router = APIRouter()

INDICATOR_TYPES = ("distributional", "fiscal", "geographic")


def _refused(what: str, why: str, fix: str) -> HTTPException:
    return HTTPException(status_code=422, detail={"what": what, "why": why, "fix": fix})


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
                "why": "This run failed, or its rows are no longer stored",
                "fix": "Run the simulation again, or select another run",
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
    from reformlab.investment import recorded_investment
    from reformlab.server.population_resolver import PopulationResolutionError
    from reformlab.templates.carbon_tax.current_law import current_law_rate

    metadata = _metadata_or_404(body.run_id, store)
    result = _result_or_409(body.run_id, cache, store)
    assert result.panel_output is not None
    try:
        rows = household_effects(result.panel_output.table)
    except ValueError as exc:
        raise _refused(
            f"No effect on households for run '{body.run_id}'",
            str(exc),
            "Run a carbon tax on a population with one row per household",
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
    from reformlab.investment import recorded_investment

    _metadata_or_404(body.run_id, store)
    result = _result_or_409(body.run_id, cache, store)
    recorded = recorded_investment(result.manifest.assumptions)
    if recorded is None:
        raise _refused(
            f"No cars and heating systems for run '{body.run_id}'",
            "It was run without investment decisions",
            "Turn on investment decisions in the scenario, then run it again",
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
    from reformlab.governance.hashing import hash_file
    from reformlab.interfaces.api import load_population
    from reformlab.interfaces.errors import ConfigurationError
    from reformlab.investment import recorded_investment, recorded_run
    from reformlab.server.population_resolver import PopulationResolutionError
    from reformlab.templates.carbon_tax import (
        SENSITIVITY_FILE,
        carbon_tax_sensitivity,
        load_variants,
    )
    from reformlab.templates.carbon_tax.current_law import current_law, current_law_rate
    from reformlab.templates.policy_format import policy_from_dict
    from reformlab.templates.schema import CarbonTaxParameters

    metadata = _metadata_or_404(body.run_id, store)
    result = cache.get_or_load(body.run_id, store)

    def unavailable(why: str, fix: str) -> HTTPException:
        return _refused(f"No sensitivity range for run '{body.run_id}'", why, fix)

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
        policy = policy_from_dict(entry["policy"], entry["policy_type"])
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
                    **{f"mean_tax_d{i}": tax for i, tax in enumerate(outcome.mean_tax_by_decile, 1)},
                    **{f"mean_effect_d{i}": gain for i, gain in enumerate(outcome.mean_effect_by_decile, 1)},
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
    """Compute an indicator from the results of a run."""
    if indicator_type == "welfare":
        raise _refused(
            "Winners and losers need two runs",
            "They compare the income of each household in both",
            "Use POST /api/comparison/portfolios with the two runs",
        )
    if indicator_type not in INDICATOR_TYPES:
        raise _refused(
            f"No indicator is called '{indicator_type}'",
            f"There are {', '.join(INDICATOR_TYPES)}",
            "Choose one of them",
        )
    _metadata_or_404(body.run_id, store)
    result = _result_or_409(body.run_id, cache, store)
    options: dict[str, Any] = {"by_year": body.by_year}
    if indicator_type == "distributional":
        options["income_field"] = body.income_field
    indicators = result.indicators(indicator_type, **options)
    return IndicatorResponse(
        indicator_type=indicator_type,
        data=indicators.to_table().to_pydict(),
        metadata=indicators.metadata,
        warnings=indicators.warnings,
        excluded_count=indicators.excluded_count,
    )


comparison_router = APIRouter()

# Names of the columns of a comparison: a run cannot have one of them as its name.
_COLUMN_NAMES = frozenset({"field_name", "decile", "year", "metric", "value", "region"})
_COLUMN_PREFIXES = ("delta_", "pct_delta_")


def _labels(runs: list[ResultMetadata]) -> list[str]:
    """Return the name shown for each run: its policy set or its template, numbered if repeated."""
    names = [run.portfolio_name or run.template_name or run.run_id[:8] for run in runs]
    counts = [names[:i].count(name) + 1 for i, name in enumerate(names)]
    return [name if count == 1 else f"{name}_{count}" for name, count in zip(names, counts, strict=True)]


@comparison_router.post("/portfolios", response_model=PortfolioComparisonResponse)
async def compare_portfolio_runs(
    body: PortfolioComparisonRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> PortfolioComparisonResponse:
    """Compare the indicators of two to five runs, with the first one or the one chosen."""
    from reformlab.indicators.portfolio_comparison import (
        PortfolioComparisonConfig,
        PortfolioComparisonInput,
        compare_portfolios,
    )

    run_ids = body.run_ids
    if not 2 <= len(run_ids) <= 5:
        raise _refused(f"{len(run_ids)} runs to compare", "It takes 2 to 5", "Select 2 to 5 runs")
    if repeated := sorted({run_id for run_id in run_ids if run_ids.count(run_id) > 1}):
        raise _refused(f"The same run is given twice: {repeated}", "A run is compared once", "Remove it")
    if body.baseline_run_id is not None and body.baseline_run_id not in run_ids:
        raise _refused(
            f"baseline_run_id '{body.baseline_run_id}' is not one of the runs",
            "The others are compared with one of them",
            "Set baseline_run_id to one of the run_ids, or leave it out to use the first one",
        )
    labels = _labels([_metadata_or_404(run_id, store) for run_id in run_ids])
    inputs = [
        PortfolioComparisonInput(label=label, panel=panel)
        for label, run_id in zip(labels, run_ids, strict=True)
        if (panel := _result_or_409(run_id, cache, store).panel_output) is not None
    ]
    if unsafe := [name for name in labels if name in _COLUMN_NAMES or name.startswith(_COLUMN_PREFIXES)]:
        raise _refused(
            f"These names cannot be compared: {unsafe}",
            "The table of the comparison has columns with these names",
            "Save the policy set under another name, then run it again",
        )
    config = PortfolioComparisonConfig(
        baseline_label=labels[run_ids.index(body.baseline_run_id)] if body.baseline_run_id else None,
        indicator_types=tuple(name for name in body.indicator_types if name != "welfare"),
        include_welfare=body.include_welfare,
        include_deltas=body.include_deltas,
        include_pct_deltas=body.include_pct_deltas,
    )
    try:
        result = compare_portfolios(inputs, config)
    except ValueError as exc:
        raise _refused("These runs cannot be compared", str(exc), "Select runs that succeeded") from exc
    return PortfolioComparisonResponse(
        comparisons={
            name: ComparisonData(columns=item.table.column_names, data=item.table.to_pydict())
            for name, item in result.comparisons.items()
        },
        cross_metrics=[
            CrossMetricItem(
                criterion=item.criterion,
                best_portfolio=item.best_portfolio,
                value=item.value,
                all_values=dict(item.all_values),
            )
            for item in result.cross_metrics
        ],
        portfolio_labels=list(result.portfolio_labels),
        metadata=result.metadata,
        warnings=result.warnings,
    )
