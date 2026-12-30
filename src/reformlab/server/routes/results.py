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
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from reformlab.governance.replication import export_replication_package
from reformlab.investment import recorded_investment
from reformlab.server.dependencies import ResultCache, get_result_cache, get_result_store
from reformlab.server.models import PortfolioPolicyItem, ResultDetailResponse, ResultListItem
from reformlab.server.result_store import ResultMetadata, ResultNotFound, ResultStore, ResultStoreError

logger = logging.getLogger(__name__)

router = APIRouter()

_FILES = {
    "csv": ("text/csv", "csv"),
    "parquet": ("application/octet-stream", "parquet"),
    "replication": ("application/zip", "zip"),
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _metadata(run_id: str, store: ResultStore) -> ResultMetadata:
    """Return what is stored about a run, or answer 404 for an unknown one."""
    try:
        return store.get_metadata(run_id)
    except ResultNotFound:
        raise HTTPException(
            status_code=404,
            detail={
                "what": f"Result not found: {run_id!r}",
                "why": "No metadata file exists for this run ID",
                "fix": "Check the run ID or re-run the simulation",
            },
        )
    except ResultStoreError:
        raise HTTPException(
            status_code=400,
            detail={
                "what": f"Invalid run_id: {run_id!r}",
                "why": "run_id contains disallowed characters",
                "fix": "Use a valid run ID obtained from POST /api/runs",
            },
        )


def _metadata_to_list_item(
    meta: ResultMetadata,
    data_available: bool,
) -> ResultListItem:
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
        population_name=meta.population_name,
    )


def _metadata_to_detail(
    meta: ResultMetadata,
    cache: ResultCache,
    store: ResultStore,
) -> ResultDetailResponse:
    """Build a ResultDetailResponse, enriching with cache/disk data if available."""
    result = cache.get_or_load(meta.run_id, store)
    kept = result.kept if result is not None else None
    columns = kept.schema.names if kept is not None else None

    return ResultDetailResponse(
        run_id=meta.run_id,
        timestamp=meta.timestamp,
        run_kind=meta.run_kind,
        start_year=meta.start_year,
        end_year=meta.end_year,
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
    """
    return [
        _metadata_to_list_item(
            meta, data_available=store.has_results(meta.run_id) or cache.has_results(meta.run_id)
        )
        for meta in store.list_results()
    ]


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
    return _metadata_to_detail(_metadata(run_id, store), cache, store)


# ---------------------------------------------------------------------------
# DELETE /api/results/{run_id}
# ---------------------------------------------------------------------------


@router.delete("/{run_id}", status_code=204)
async def delete_result(
    run_id: str,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> None:
    """Delete a simulation result from the persistent store and cache."""
    _metadata(run_id, store)
    store.delete_result(run_id)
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
    _metadata(run_id, store)
    result = cache.get_or_load(run_id, store)
    if result is None or result.kept is None:
        raise HTTPException(
            status_code=409,
            detail={
                "what": "Full result data is not available",
                "why": "This run failed, or its rows are no longer stored",
                "fix": "Run the simulation again, then export it",
            },
        )
    households = result.households("A file with one row per household").table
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
