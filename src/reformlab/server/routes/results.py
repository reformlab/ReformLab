# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Results CRUD routes.

Exposes saved simulation run metadata via REST endpoints. Full SimulationResult
objects are served from the in-memory ResultCache when available, or read from disk.

Endpoint table:
    GET    /api/results                       — list all saved results (metadata)
    GET    /api/results/{run_id}              — get result detail
    DELETE /api/results/{run_id}              — delete from store and cache
    GET    /api/results/{run_id}/export/{file_format} — download every row, or what replicates the run
"""

from __future__ import annotations

import io
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, cast

import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import ValidationError

from reformlab.governance.replication import export_replication_package
from reformlab.interfaces.result import A_FILE
from reformlab.investment import recorded_investment
from reformlab.server.dependencies import (
    ResultCache,
    get_result_cache,
    get_result_store,
    metadata_of,
    no_run,
    result_of,
    unreadable,
)
from reformlab.server.models import PortfolioPolicyItem, ResultDetailResponse, ResultListItem
from reformlab.server.result_store import (
    VERSION,
    ResultMetadata,
    ResultNotFound,
    ResultStore,
    UnreadableRun,
)
from reformlab.templates.current_law import ComparisonPoint
from reformlab.templates.household_policies import POLICIES
from reformlab.text import Text

logger = logging.getLogger(__name__)

router = APIRouter()

_OLDER = Text("Made with an earlier version: run it again", "Faite avec une version antérieure : relancez-la")
_DAMAGED = Text("Its files are damaged: run it again", "Ses fichiers sont abîmés : relancez-la")

_FILES = {
    "csv": ("text/csv", "csv"),
    "parquet": ("application/octet-stream", "parquet"),
    "replication": ("application/zip", "zip"),
}


def _metadata_to_list_item(
    meta: ResultMetadata,
    data_available: bool,
) -> ResultListItem:
    types = sorted({policy["policy_type"] for policy in meta.policies})
    return ResultListItem(
        run_id=meta.run_id,
        timestamp=meta.timestamp,
        run_kind=meta.run_kind,
        start_year=meta.start_year,
        end_year=meta.end_year,
        population_id=meta.population_id,
        row_count=meta.row_count,
        status=meta.status,
        data_available=data_available,
        keep=meta.keep,
        template_name=meta.template_name,
        policy_type=meta.policy_type,
        portfolio_name=meta.portfolio_name,
        policies=[PortfolioPolicyItem(**policy) for policy in meta.policies],
        policy_names=[POLICIES[type_].name for type_ in types],
        population_name=meta.population_name,
        investment_decisions=meta.investment_decisions,
        compare_with=cast("ComparisonPoint | None", meta.compare_with),
    )


def _list_item(run: ResultMetadata | UnreadableRun, cache: ResultCache, store: ResultStore) -> ResultListItem:
    if isinstance(run, ResultMetadata):
        available = store.has_results(run.run_id) or cache.has_results(run.run_id)
        try:
            return _metadata_to_list_item(run, available)
        except (ValueError, TypeError, KeyError) as exc:  # a record with values that no run has
            logger.warning("event=saved_run_unreadable run_id=%s error=%s", run.run_id, exc)
            name = run.portfolio_name or run.template_name
            run = UnreadableRun(run.run_id, run.timestamp, name, older=False, policies=run.policies)
    return ResultListItem(
        run_id=run.run_id,
        timestamp=run.timestamp,
        problem=_OLDER if run.older else _DAMAGED,
        run_kind="",
        start_year=None,
        end_year=None,
        population_id=None,
        row_count=0,
        status="unreadable",
        data_available=False,
        keep="",
        portfolio_name=run.name,
        policies=_policies(run),
        policy_names=[],
        population_name=None,
        investment_decisions=None,
        compare_with=None,
    )


def _policies(run: UnreadableRun) -> list[PortfolioPolicyItem]:
    """Return what a run simulated when its record still says it, to know it among those of the same name."""
    try:
        return [PortfolioPolicyItem(**policy) for policy in run.policies]
    except (ValueError, TypeError):
        return []


def _metadata_to_detail(
    meta: ResultMetadata,
    cache: ResultCache,
    store: ResultStore,
) -> ResultDetailResponse:
    """Build a ResultDetailResponse, enriching with cache/disk data if available."""
    result = cache.get_or_load(meta.run_id, store) if meta.version == VERSION else None
    kept = result.kept if result is not None else None
    columns = kept.schema.names if kept is not None else None

    return ResultDetailResponse(
        run_id=meta.run_id,
        timestamp=meta.timestamp,
        run_kind=meta.run_kind,
        start_year=meta.start_year,
        end_year=meta.end_year,
        step_years=meta.step_years,
        population_id=meta.population_id,
        seed=meta.seed,
        row_count=meta.row_count,
        manifest_id=meta.manifest_id,
        scenario_id=meta.scenario_id,
        adapter_version=meta.adapter_version,
        started_at=meta.started_at,
        finished_at=meta.finished_at,
        status=meta.status,
        data_available=kept is not None,
        keep=meta.keep,
        template_name=meta.template_name,
        policy_type=meta.policy_type,
        portfolio_name=meta.portfolio_name,
        investment_decisions=recorded_investment(result.manifest.assumptions) is not None if result else None,
        columns=columns,
        column_count=len(columns) if columns is not None else None,
        population_source=cast(
            "Literal['bundled', 'uploaded'] | None",
            meta.population_source if meta.population_source in ("bundled", "uploaded") else None,
        ),
    )


# ---------------------------------------------------------------------------
# GET /api/results
# ---------------------------------------------------------------------------


@router.get("", response_model=list[ResultListItem])
async def list_results(
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> list[ResultListItem]:
    """List all saved simulation results in reverse chronological order.

    data_available is True for any run whose results are on disk or in memory. They are not read.
    A run that cannot be read is there too, with its name, its date and what to do.
    """
    return [_list_item(run, cache, store) for run in store.list_results()]


# ---------------------------------------------------------------------------
# GET /api/results/{run_id}
# ---------------------------------------------------------------------------


@router.get("/{run_id}", response_model=ResultDetailResponse)
async def get_result(
    run_id: str,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> ResultDetailResponse:
    """Return detail for a single simulation result.

    If the SimulationResult is in cache or on disk, full data (indicators,
    columns) is included with data_available=True. Otherwise metadata-only
    with data_available=False.
    """
    try:
        return _metadata_to_detail(metadata_of(run_id, store), cache, store)
    except ValidationError as exc:
        raise unreadable() from exc


# ---------------------------------------------------------------------------
# DELETE /api/results/{run_id}
# ---------------------------------------------------------------------------


@router.delete("/{run_id}", status_code=204)
async def delete_result(
    run_id: str,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> None:
    """Delete a simulation result from the persistent store and cache, even one that cannot be read."""
    try:
        store.delete_result(run_id)
    except ResultNotFound as exc:
        raise no_run(run_id) from exc
    cache.delete(run_id)
    logger.info("event=result_deleted run_id=%s", run_id)


# ---------------------------------------------------------------------------
# GET /api/results/{run_id}/export/{file_format}
# ---------------------------------------------------------------------------


@router.get("/{run_id}/export/{file_format}")
def export_result(
    run_id: str,
    file_format: Literal["csv", "parquet", "replication"],
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> Response:
    """Send every row of a result, one per household and year, as a file.

    ``replication`` is a ZIP file: these rows and the manifest, to check the run or to do it again.
    Returns 404 for an unknown run, 409 for a run without rows, such as one that failed or one
    that only kept its results by group.
    """
    result = result_of(run_id, cache, store)
    households = result.households(A_FILE).table
    buffer = io.BytesIO()
    if file_format == "csv":
        pa_csv.write_csv(households, buffer)
    elif file_format == "parquet":
        pq.write_table(households, buffer)
    else:
        with TemporaryDirectory() as folder:
            buffer.write(export_replication_package(result, Path(folder)).read_bytes())
    media_type, extension = _FILES[file_format]
    return Response(  # in one piece: sent line by line, 100,000 households take over a minute
        buffer.getvalue(),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="reformlab-{run_id[:8]}.{extension}"'},
    )
