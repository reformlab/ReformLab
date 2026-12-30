# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Population dataset listing and explorer routes — Story 20.7."""

from __future__ import annotations

import itertools
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

# Story 21.2 / AC7: Import canonical evidence literal types from reformlab.data
from reformlab.data import (  # type: ignore[attr-defined]
    DataAssetAccessMode,
    DataAssetOrigin,
    DataAssetTrustStatus,
    compare_populations,
)
from reformlab.data.descriptor import DataAssetDescriptor
from reformlab.data.weights import WEIGHT_COLUMN, household_weights, weighted_quantile
from reformlab.server.dependencies import get_result_store
from reformlab.server.models import (
    ColumnProfile,
    ColumnProfileBoolean,
    ColumnProfileCategorical,
    ColumnProfileEntry,
    ColumnProfileNumeric,
    InvestmentDecisionsResponse,
    InvestmentParameter,
    NumericColumnComparison,
    PopulationComparisonResponse,
    PopulationCrosstabResponse,
    PopulationLibraryItem,
    PopulationPreviewColumnInfo,
    PopulationPreviewResponse,
    PopulationProfileResponse,
    PopulationUploadResponse,
)
from reformlab.server.population_resolver import PopulationResolutionError, PopulationResolver

if TYPE_CHECKING:
    from reformlab.server.result_store import ResultStore

logger = logging.getLogger(__name__)

# Population endpoint constants
PREVIEW_DEFAULT_LIMIT = 100
PREVIEW_MAX_LIMIT = 100
CROSSTAB_MAX_COMBINATIONS = 1000
HISTOGRAM_BINS = 20
CATEGORICAL_TOP_VALUES = 50
# Story 21.2 code review fix: Maximum upload size to prevent memory exhaustion (100 MB)
MAX_UPLOAD_SIZE = 100 * 1024 * 1024

router = APIRouter()

# Supported data file extensions
_DATA_EXTENSIONS = {".csv", ".parquet"}

# Known ReformLab columns for upload validation
_KNOWN_COLUMNS = {
    "household_id",
    "person_id",
    "income",
    "disposable_income",
    "age",
    "decile",
    "region",
    "has_children",
    "employment_status",
    "education_level",
}

# Required columns
_REQUIRED_COLUMNS = {"household_id"}

# Environment variable for uploaded populations directory
_UPLOADED_DIR_ENV = "REFORMLAB_UPLOADED_POPULATIONS_DIR"


def _get_uploaded_dir() -> Path:
    """Get the uploaded populations directory, creating if needed."""
    uploaded_dir = Path(os.environ.get(_UPLOADED_DIR_ENV, "~/.reformlab/uploaded-populations")).expanduser()
    uploaded_dir.mkdir(parents=True, exist_ok=True)
    return uploaded_dir


def _get_data_dir() -> Path:
    """Get the data populations directory."""
    data_dir_env = os.environ.get("REFORMLAB_DATA_DIR", "data")
    return Path(data_dir_env) / "populations"


# =============================================================================
# Population file resolution
# =============================================================================


def _find_population_file(population_id: str) -> Path | None:
    """Return the file of a population, the same one a run would use."""
    try:
        return PopulationResolver(_get_data_dir(), _get_uploaded_dir()).resolve(population_id).data_path
    except PopulationResolutionError:
        return None


def _get_population_origin(
    population_id: str,
    file_path: Path | None,
) -> Literal["built-in", "generated", "uploaded"]:
    """Determine the origin of a population."""
    if file_path is None:
        return "built-in"

    uploaded_dir = _get_uploaded_dir()

    # Uploaded populations share their directory with the ones merged on screen
    if file_path.parent == uploaded_dir:
        meta = _read_uploaded_metadata(population_id) or {}
        return "generated" if meta.get("origin") == "generated" else "uploaded"

    # Check for manifest file (generated population)
    data_dir = _get_data_dir()
    manifest_path = data_dir / f"{population_id}.manifest.json"
    if manifest_path.exists():
        return "generated"

    return "built-in"


def _map_to_canonical_evidence(
    legacy_origin: Literal["built-in", "generated", "uploaded"],
) -> tuple[DataAssetOrigin, DataAssetAccessMode, DataAssetTrustStatus]:
    """Map legacy origin tag to canonical evidence classification.

    Story 21.2 / AC4: Mapping rules for population evidence fields.
    Legacy origin field is preserved separately for UI compatibility.

    Returns:
        (canonical_origin, access_mode, trust_status) tuple

    Raises:
        HTTPException: If legacy_origin is not a recognized value (fail-fast)
    """
    if legacy_origin == "built-in":
        return ("synthetic-public", "bundled", "exploratory")
    elif legacy_origin == "generated":
        return ("synthetic-public", "bundled", "exploratory")
    elif legacy_origin == "uploaded":
        # User-uploaded data lacks official provenance, classified as synthetic-public
        return ("synthetic-public", "bundled", "exploratory")
    else:
        raise HTTPException(
            status_code=422,
            detail={
                "what": "Unknown population origin",
                "why": f"Legacy origin {legacy_origin!r} is not recognized",
                "fix": "Use one of: built-in, generated, uploaded",
            },
        )


def _load_population_table(file_path: Path) -> pa.Table:
    """Load a population file as a PyArrow table."""
    if file_path.suffix.lower() == ".parquet":
        return pa.parquet.read_table(file_path)
    else:  # CSV
        return pa.csv.read_csv(file_path)


def _table_size(path: Path) -> tuple[int, int]:
    """Return the rows and columns of a population file, or zeros when it cannot be read."""
    try:
        table = _load_population_table(path)
    except Exception:
        return 0, 0
    return table.num_rows, table.num_columns


# =============================================================================
# Origin detection helpers
# =============================================================================


def _read_generated_metadata(population_id: str) -> dict[str, Any] | None:
    """Read metadata from a generated population manifest."""
    data_dir = _get_data_dir()
    manifest_path = data_dir / f"{population_id}.manifest.json"

    if not manifest_path.exists():
        return None

    try:
        result: dict[str, Any] = json.loads(manifest_path.read_text())
        return result
    except (json.JSONDecodeError, OSError):
        return None


def _read_uploaded_metadata(population_id: str) -> dict[str, Any] | None:
    """Read metadata from an uploaded population sidecar."""
    uploaded_dir = _get_uploaded_dir()
    meta_path = uploaded_dir / f"{population_id}.meta.json"

    if not meta_path.exists():
        return None

    try:
        result: dict[str, Any] = json.loads(meta_path.read_text())
        return result
    except (json.JSONDecodeError, OSError):
        return None


def _get_canonical_evidence_from_metadata(
    metadata: dict[str, Any] | None,
    legacy_origin: Literal["built-in", "generated", "uploaded"],
) -> tuple[DataAssetOrigin, DataAssetAccessMode, DataAssetTrustStatus]:
    """Get canonical evidence fields from metadata with defaults for legacy files.

    Story 21.2 / Task 9: Legacy metadata without canonical fields loads with
    appropriate defaults via the mapping function.
    """
    if metadata and all(k in metadata for k in ("canonical_origin", "access_mode", "trust_status")):
        canonical_origin = metadata["canonical_origin"]
        access_mode = metadata["access_mode"]
        trust_status = metadata["trust_status"]

        valid_origins = DataAssetOrigin.__args__
        valid_modes = DataAssetAccessMode.__args__
        valid_statuses = DataAssetTrustStatus.__args__

        if canonical_origin not in valid_origins:
            logger.warning(
                "event=invalid_metadata field=canonical_origin value=%s using_fallback=true",
                canonical_origin,
            )
            return _map_to_canonical_evidence(legacy_origin)
        if access_mode not in valid_modes:
            logger.warning(
                "event=invalid_metadata field=access_mode value=%s using_fallback=true",
                access_mode,
            )
            return _map_to_canonical_evidence(legacy_origin)
        if trust_status not in valid_statuses:
            logger.warning(
                "event=invalid_metadata field=trust_status value=%s using_fallback=true",
                trust_status,
            )
            return _map_to_canonical_evidence(legacy_origin)

        return (canonical_origin, access_mode, trust_status)

    return _map_to_canonical_evidence(legacy_origin)


def _read_descriptor_from_folder(population_id: str, data_dir: Path) -> dict[str, Any] | None:
    """Read descriptor.json from a population folder."""
    pop_folder = data_dir / population_id
    if not pop_folder.is_dir():
        return None

    descriptor_path = pop_folder / "descriptor.json"
    if not descriptor_path.exists():
        return None

    try:
        result: dict[str, Any] = json.loads(descriptor_path.read_text())
        return result
    except (json.JSONDecodeError, OSError):
        return None


def _display_name(population_id: str) -> str:
    """Return the name of a population as its descriptor gives it, or one made from its ID."""
    described = _read_descriptor_from_folder(population_id, _get_data_dir())
    described = described or _read_uploaded_metadata(population_id) or {}
    name: str | None = described.get("name") or described.get("original_filename")
    return name or population_id.replace("-", " ").title()


# =============================================================================
# Extended list endpoint with origin detection — Task 20.7.1
# =============================================================================


def _scan_populations_with_origin() -> list[PopulationLibraryItem]:
    """Scan all population directories and return PopulationLibraryItem list."""
    items: list[PopulationLibraryItem] = []

    data_dir = _get_data_dir()
    uploaded_dir = _get_uploaded_dir()

    # Track seen IDs to avoid duplicates
    seen_ids: set[str] = set()

    # Scan built-in and generated populations
    if data_dir.exists():
        # Story 21.4 / Task 2.6: First scan folder-based populations (with descriptor.json)
        for pop_folder in sorted(data_dir.iterdir()):
            if not pop_folder.is_dir():
                continue

            pop_id = pop_folder.name
            data_file = _find_population_file(pop_id)
            # A single file with the same name comes first: the scan below lists it
            if data_file is None or data_file.parent.resolve() != pop_folder.resolve():
                continue
            seen_ids.add(pop_id)

            # Check for descriptor.json in folder
            descriptor = _read_descriptor_from_folder(pop_id, data_dir)

            households, column_count = _table_size(data_file)

            # Derive display name and metadata
            name = pop_id.replace("-", " ").title()

            parts = pop_id.split("-")
            source = parts[0] if parts else "unknown"
            year = next((int(p) for p in parts if len(p) == 4 and p.isdigit()), 0)

            # Determine canonical evidence from descriptor or use defaults
            if descriptor and all(k in descriptor for k in ("origin", "access_mode", "trust_status")):
                canonical_origin = descriptor["origin"]
                access_mode = descriptor["access_mode"]
                trust_status = descriptor["trust_status"]
                # Use descriptor name if available
                if descriptor.get("name"):
                    name = descriptor["name"]
            else:
                canonical_origin, access_mode, trust_status = _map_to_canonical_evidence("built-in")

            # Folder-based populations are treated as "built-in" origin
            origin: Literal["built-in", "generated", "uploaded"] = "built-in"

            items.append(
                PopulationLibraryItem(
                    id=pop_id,
                    name=name,
                    households=households,
                    source=source,
                    year=year,
                    origin=origin,
                    canonical_origin=canonical_origin,
                    access_mode=access_mode,
                    trust_status=trust_status,
                    column_count=column_count,
                    created_date=None,
                )
            )

        # Then scan file-based populations (existing behavior for backward compatibility)
        for path in sorted(data_dir.iterdir()):
            if path.suffix.lower() not in _DATA_EXTENSIONS:
                continue

            pop_id = path.stem
            if pop_id in seen_ids:
                continue
            seen_ids.add(pop_id)

            # Determine origin
            origin = _get_population_origin(pop_id, path)
            created_date: str | None = None
            households, column_count = _table_size(path)

            # Load metadata based on origin
            if origin == "generated":
                meta = _read_generated_metadata(pop_id)
                if meta:
                    created_date = meta.get("generated_at")
            elif origin == "uploaded":
                meta = _read_uploaded_metadata(pop_id)
                if meta:
                    created_date = meta.get("created_date")

            # Derive display name from filename
            name = pop_id.replace("-", " ").title()

            # Derive source and year from filename (legacy parsing)
            parts = pop_id.split("-")
            source = parts[0] if parts else "unknown"
            year = next((int(p) for p in parts if len(p) == 4 and p.isdigit()), 0)

            # Story 21.4 / Task 2.6: Check for descriptor.json in population folder first
            descriptor = _read_descriptor_from_folder(pop_id, data_dir)
            if descriptor and all(k in descriptor for k in ("origin", "access_mode", "trust_status")):
                # Use canonical evidence from descriptor.json
                canonical_origin = descriptor["origin"]
                access_mode = descriptor["access_mode"]
                trust_status = descriptor["trust_status"]
            else:
                # Story 21.2 / AC3, AC4: Map legacy origin to canonical evidence fields
                canonical_origin, access_mode, trust_status = _map_to_canonical_evidence(origin)

            items.append(
                PopulationLibraryItem(
                    id=pop_id,
                    name=name,
                    households=households,
                    source=source,
                    year=year,
                    origin=origin,  # Legacy field preserved for UI compatibility
                    canonical_origin=canonical_origin,  # Story 21.2 / AC1
                    access_mode=access_mode,
                    trust_status=trust_status,
                    column_count=column_count,
                    created_date=created_date,
                )
            )

    # Scan uploaded populations
    if uploaded_dir.exists():
        for meta_path in sorted(uploaded_dir.glob("*.meta.json")):
            # meta_path.stem returns filename without .json, so we get "pop-id.meta"
            # We need to strip the ".meta" suffix too
            pop_id = meta_path.stem.removesuffix(".meta")
            if pop_id in seen_ids:
                continue
            seen_ids.add(pop_id)

            # Read metadata (pass the path directly to avoid re-reading env var)
            try:
                meta = json.loads(meta_path.read_text()) if meta_path.exists() else None
            except (json.JSONDecodeError, OSError):
                meta = None

            if not meta:
                logger.warning(
                    "Failed to read metadata for uploaded population '%s' from '%s'",
                    pop_id,
                    meta_path,
                )
                continue

            data_path = uploaded_dir / f"{pop_id}.csv"
            if not data_path.exists():
                data_path = uploaded_dir / f"{pop_id}.parquet"
            households, column_count = _table_size(data_path)

            # Story 21.2 / Task 9: Get canonical evidence from metadata with defaults
            # for legacy files
            canonical_origin, access_mode, trust_status = _get_canonical_evidence_from_metadata(
                meta,
                "uploaded",
            )
            origin = "generated" if meta.get("origin") == "generated" else "uploaded"

            items.append(
                PopulationLibraryItem(
                    id=pop_id,
                    name=meta.get("original_filename", pop_id),
                    households=households,
                    source=origin,
                    year=0,
                    origin=origin,  # Legacy field preserved for UI compatibility
                    canonical_origin=canonical_origin,  # Story 21.2 / AC1
                    access_mode=access_mode,
                    trust_status=trust_status,
                    column_count=column_count,
                    created_date=meta.get("created_date"),
                    merge_assumptions=meta.get("how", {}).get("assumptions", []),
                )
            )

    return items


@router.get("", response_model=dict[str, list[PopulationLibraryItem]])
async def list_populations() -> dict[str, list[PopulationLibraryItem]]:
    """List available population datasets with origin tags — AC-1, #1."""
    populations = _scan_populations_with_origin()
    return {"populations": populations}


# =============================================================================
# Comparison endpoint — Story 21.4 (MUST be before /{population_id} routes)
# =============================================================================


@router.get("/compare", response_model=PopulationComparisonResponse)
async def compare_populations_endpoint(
    observed_id: str,
    synthetic_id: str,
) -> PopulationComparisonResponse:
    """Compare observed and synthetic populations — Story 21.4 / AC4, AC8.

    Validates:
    - Both populations exist (404 if not found)
    - One is observed (open-official) and one is synthetic (synthetic-public) (422 if invalid pairing)
    - Schemas have at least one common numeric column (400 if no overlap)

    Returns comparison metrics with trust labels for both assets.
    """
    # Helper function to get descriptor from metadata
    def _get_descriptor(pop_id: str, data_file: Path) -> DataAssetDescriptor:
        """Get DataAssetDescriptor from descriptor.json or create default.

        Raises HTTPException 422 if descriptor.json exists but is malformed.
        """
        # Check for folder-based descriptor.json
        if data_file.parent.is_dir():
            descriptor_path = data_file.parent / "descriptor.json"
            if descriptor_path.exists():
                try:
                    desc_data = json.loads(descriptor_path.read_text())
                    return DataAssetDescriptor.from_json(desc_data)
                except json.JSONDecodeError as e:
                    raise HTTPException(
                        status_code=422,
                        detail={
                            "what": f"Malformed descriptor.json for population '{pop_id}'",
                            "why": f"Invalid JSON: {e}",
                            "fix": "Fix the JSON syntax in descriptor.json",
                        },
                    )
                except Exception as e:
                    raise HTTPException(
                        status_code=422,
                        detail={
                            "what": f"Invalid descriptor.json for population '{pop_id}'",
                            "why": f"Validation error: {e}",
                            "fix": "Ensure descriptor.json conforms to DataAssetDescriptor schema",
                        },
                    )

        # No descriptor.json file - create descriptor based on scan metadata
        items = _scan_populations_with_origin()
        for item in items:
            if item.id == pop_id:
                return DataAssetDescriptor(
                    asset_id=pop_id,
                    name=item.name,
                    description=item.name,
                    data_class="structural",
                    origin=item.canonical_origin,
                    access_mode=item.access_mode,
                    trust_status=item.trust_status,
                )

        # Fallback to default (should not happen for known populations)
        return DataAssetDescriptor(
            asset_id=pop_id,
            name=pop_id,
            description=f"Population {pop_id}",
            data_class="structural",
            origin="synthetic-public",
            access_mode="bundled",
            trust_status="exploratory",
        )

    # Validate both populations exist
    observed_file = _find_population_file(observed_id)
    synthetic_file = _find_population_file(synthetic_id)

    if observed_file is None:
        raise HTTPException(
            status_code=404,
            detail={
                "what": f"Observed population '{observed_id}' not found",
                "why": "No population file exists for this ID",
                "fix": "Choose a population of the library",
            },
        )

    if synthetic_file is None:
        raise HTTPException(
            status_code=404,
            detail={
                "what": f"Synthetic population '{synthetic_id}' not found",
                "why": "No population file exists for this ID",
                "fix": "Choose a population of the library",
            },
        )

    # Get descriptors
    observed_descriptor = _get_descriptor(observed_id, observed_file)
    synthetic_descriptor = _get_descriptor(synthetic_id, synthetic_file)

    # Validate one is observed and one is synthetic (strict parameter semantics)
    if observed_descriptor.origin != "open-official":
        raise HTTPException(
            status_code=422,
            detail={
                "what": "Invalid observed population origin",
                "why": (
                    f"The observed_id parameter must refer to an open-official population, "
                    f"got origin '{observed_descriptor.origin}'"
                ),
                "fix": "Use an observed (open-official) population for observed_id parameter",
            },
        )

    if synthetic_descriptor.origin != "synthetic-public":
        raise HTTPException(
            status_code=422,
            detail={
                "what": "Invalid synthetic population origin",
                "why": (
                    f"The synthetic_id parameter must refer to a synthetic-public population, "
                    f"got origin '{synthetic_descriptor.origin}'"
                ),
                "fix": "Use a synthetic (synthetic-public) population for synthetic_id parameter",
            },
        )

    # Load tables
    try:
        observed_table = _load_population_table(observed_file)
        synthetic_table = _load_population_table(synthetic_file)
    except Exception as e:
        logger.exception("Failed to load population tables for comparison")
        raise HTTPException(
            status_code=500,
            detail={
                "what": "Failed to load population data",
                "why": str(e),
                "fix": "Ensure population files are valid CSV or Parquet files",
            },
        )

    # Perform comparison
    try:
        comparison = compare_populations(
            observed_table,
            synthetic_table,
            observed_descriptor,
            synthetic_descriptor,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail={
                "what": "Cannot compare populations",
                "why": str(e),
                "fix": "Ensure both populations have at least one common numeric column",
            },
        )

    # Convert domain models to API response
    numeric_comparison_response = {
        col_name: NumericColumnComparison(
            column_name=comp.column_name,
            observed_mean=comp.observed_mean,
            synthetic_mean=comp.synthetic_mean,
            relative_diff_pct=comp.relative_diff_pct,
            observed_median=comp.observed_median,
            synthetic_median=comp.synthetic_median,
            observed_std=comp.observed_std,
            synthetic_std=comp.synthetic_std,
            observed_p10=comp.observed_p10,
            synthetic_p10=comp.synthetic_p10,
            observed_p50=comp.observed_p50,
            synthetic_p50=comp.synthetic_p50,
            observed_p90=comp.observed_p90,
            synthetic_p90=comp.synthetic_p90,
        )
        for col_name, comp in comparison.numeric_comparison.items()
    }

    return PopulationComparisonResponse(
        observed_asset_id=comparison.observed_asset_id,
        synthetic_asset_id=comparison.synthetic_asset_id,
        row_counts=comparison.row_counts,
        column_counts=comparison.column_counts,
        common_numeric_columns=comparison.common_numeric_columns,
        numeric_comparison=numeric_comparison_response,
        trust_labels=comparison.trust_labels,
    )


# =============================================================================
# Preview endpoint — Task 20.7.2
# =============================================================================


def _map_arrow_type_to_string(arrow_type: pa.DataType) -> str:
    """Map PyArrow type to string type identifier."""
    if pa.types.is_integer(arrow_type):
        return "integer"
    elif pa.types.is_floating(arrow_type):
        return "float"
    elif pa.types.is_string(arrow_type) or pa.types.is_large_string(arrow_type):
        return "string"
    elif pa.types.is_boolean(arrow_type):
        return "boolean"
    else:
        return "string"


@router.get("/{population_id}/preview", response_model=PopulationPreviewResponse)
async def preview_population(
    population_id: str,
    offset: int = 0,
    limit: int = PREVIEW_DEFAULT_LIMIT,
    sort_by: str | None = None,
    order: Literal["asc", "desc"] = "asc",
) -> PopulationPreviewResponse:
    """Get a paginated preview of population rows — AC-1, #3."""
    file_path = _find_population_file(population_id)

    if file_path is None:
        raise HTTPException(
            status_code=404,
            detail={
                "what": f"Population '{population_id}' not found",
                "why": "No population file exists for this ID",
                "fix": "Choose a population of the library",
            },
        )

    # Enforce max limit
    limit = min(limit, PREVIEW_MAX_LIMIT)

    try:
        table = _load_population_table(file_path)

        # Apply sorting if requested
        if sort_by:
            if sort_by not in table.column_names:
                raise HTTPException(
                    status_code=400,
                    detail={
                        "what": f"Column '{sort_by}' not found",
                        "why": "The specified column does not exist in this population",
                        "fix": "Choose a column that the population has",
                    },
                )

            sort_order = "ascending" if order == "asc" else "descending"
            table = table.sort_by([(sort_by, sort_order)])

        # Apply pagination
        total_rows = table.num_rows
        end_idx = min(offset + limit, total_rows)
        table = table.slice(offset, end_idx - offset)

        # Convert rows to list of dicts
        rows = table.to_pylist()

        # Build column info
        columns = []
        for i, name in enumerate(table.column_names):
            arrow_type = table.schema[i].type
            columns.append(
                PopulationPreviewColumnInfo(
                    name=name,
                    type=_map_arrow_type_to_string(arrow_type),
                    description="",
                )
            )

        return PopulationPreviewResponse(
            id=population_id,
            name=_display_name(population_id),
            rows=rows,
            columns=columns,
            total_rows=total_rows,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Failed to preview population '%s'", population_id)
        raise HTTPException(
            status_code=500,
            detail={
                "what": "Failed to load population preview",
                "why": str(e),
                "fix": "Check that the file is a valid CSV or Parquet file",
            },
        )


# =============================================================================
# Profile endpoint — Task 20.7.3
# =============================================================================


def _compute_numeric_profile(table: pa.Table, column_name: str) -> ColumnProfileNumeric:
    """Compute profile statistics for a numeric column."""
    column = table.column(column_name)
    count = len(column)
    null_count = column.null_count
    null_pct = (null_count / count * 100) if count > 0 else 0

    # Get non-null values for statistics
    valid_data = column.drop_null()

    if valid_data.length == 0:
        # All nulls
        return ColumnProfileNumeric(
            type="numeric",
            count=count,
            nulls=null_count,
            null_pct=null_pct,
            min=0,
            max=0,
            mean=0,
            median=0,
            std=0,
            percentiles={},
            histogram_buckets=[],
        )

    # Compute statistics
    min_val = pc.min(valid_data).as_py()
    max_val = pc.max(valid_data).as_py()
    mean_val = float(pc.mean(valid_data).as_py())

    # pc.quantile returns an array with one element
    median_array = pc.quantile(valid_data, q=0.5)
    median_val = float(median_array[0].as_py())

    # pc.stddev also returns a scalar
    std_val = 0.0
    if len(valid_data) > 1:
        std_result = pc.stddev(valid_data)
        std_val = float(std_result.as_py() if hasattr(std_result, "as_py") else std_result)

    # Compute percentiles
    percentiles = {}
    for p in [1, 5, 10, 25, 50, 75, 90, 95, 99]:
        q = p / 100
        try:
            result_array = pc.quantile(valid_data, q=q)
            percentiles[f"p{p}"] = float(result_array[0].as_py())
        except Exception:
            percentiles[f"p{p}"] = 0

    # Compute histogram (20 equal-width bins)
    histogram_buckets = []
    if max_val > min_val:
        bin_width = (max_val - min_val) / HISTOGRAM_BINS
        for i in range(HISTOGRAM_BINS):
            bin_start = min_val + i * bin_width
            bin_end = min_val + (i + 1) * bin_width

            # Count values in this bin
            # Last bin includes the max value
            if i == HISTOGRAM_BINS - 1:
                mask = pc.greater_equal(valid_data, bin_start)
            else:
                mask = pc.and_(
                    pc.greater_equal(valid_data, bin_start),
                    pc.less(valid_data, bin_end),
                )
            count_val = pc.sum(mask.cast(pa.int32())).as_py()

            histogram_buckets.append({
                "bin_start": float(bin_start),
                "bin_end": float(bin_end),
                "count": int(count_val) if count_val is not None else 0,
            })

    return ColumnProfileNumeric(
        type="numeric",
        count=count,
        nulls=null_count,
        null_pct=null_pct,
        min=float(min_val),
        max=float(max_val),
        mean=mean_val,
        median=median_val,
        std=std_val,
        percentiles=percentiles,
        histogram_buckets=histogram_buckets,
    )


def _compute_categorical_profile(table: pa.Table, column_name: str) -> ColumnProfileCategorical:
    """Compute profile statistics for a categorical column."""
    column = table.column(column_name)
    count = len(column)
    null_count = column.null_count
    null_pct = (null_count / count * 100) if count > 0 else 0

    # Compute value counts
    valid_data = column.drop_null()
    cardinality = len(valid_data.unique())

    counts = sorted(valid_data.value_counts().to_pylist(), key=lambda entry: entry["counts"], reverse=True)
    value_counts_list = [
        {"value": str(entry["values"]), "count": entry["counts"]} for entry in counts[:CATEGORICAL_TOP_VALUES]
    ]

    return ColumnProfileCategorical(
        type="categorical",
        count=count,
        nulls=null_count,
        null_pct=null_pct,
        cardinality=cardinality,
        value_counts=value_counts_list,
    )


def _compute_boolean_profile(table: pa.Table, column_name: str) -> ColumnProfileBoolean:
    """Compute profile statistics for a boolean column."""
    column = table.column(column_name)
    count = len(column)
    null_count = column.null_count
    null_pct = (null_count / count * 100) if count > 0 else 0

    # Count true and false values
    valid_data = column.drop_null()
    true_count = 0
    false_count = 0

    if len(valid_data) > 0:
        try:
            true_count = int(pc.sum(valid_data.cast(pa.int32())).as_py())
            false_count = len(valid_data) - true_count
        except Exception:
            pass

    return ColumnProfileBoolean(
        type="boolean",
        count=count,
        nulls=null_count,
        null_pct=null_pct,
        true_count=true_count,
        false_count=false_count,
    )


def _count_households(profile: ColumnProfile, column: pa.ChunkedArray, weights: np.ndarray) -> ColumnProfile:
    """Return the same profile with each row counted as the households it stands for."""
    present = column.is_valid().to_numpy() & (weights > 0)
    held, total = weights[present], float(weights.sum())
    missing = total - float(held.sum())
    figures: dict[str, Any] = {
        "count": round(total),
        "nulls": round(missing),
        "null_pct": missing / total * 100 if total else 0,
    }
    if isinstance(profile, ColumnProfileBoolean):
        true = float(weights[column.fill_null(False).to_numpy() & present].sum())
        figures |= {"true_count": round(true), "false_count": round(float(held.sum()) - true)}
    elif isinstance(profile, ColumnProfileCategorical):
        sums = pa.table({"value": column, "weight": weights}).filter(pa.array(present)).group_by("value")
        by_value = sums.aggregate([("weight", "sum")]).to_pylist()
        counts = sorted(by_value, key=lambda entry: entry["weight_sum"], reverse=True)
        figures["cardinality"] = len(counts)
        figures["value_counts"] = [
            {"value": str(entry["value"]), "count": round(entry["weight_sum"])}
            for entry in counts[:CATEGORICAL_TOP_VALUES]
        ]
    elif len(held):
        values = pc.cast(column, pa.float64()).to_numpy()[present]
        mean = float(np.average(values, weights=held))
        figures |= {
            "min": float(values.min()),
            "max": float(values.max()),
            "mean": mean,
            "median": weighted_quantile(values, held, 0.5),
            "std": float(np.sqrt(np.average((values - mean) ** 2, weights=held))),
            "percentiles": {
                name: weighted_quantile(values, held, int(name[1:]) / 100) for name in profile.percentiles
            },
            "histogram_buckets": [],
        }
        if values.max() > values.min():
            bars, edges = np.histogram(values, bins=HISTOGRAM_BINS, weights=held)
            figures["histogram_buckets"] = [
                {"bin_start": float(edges[i]), "bin_end": float(edges[i + 1]), "count": round(float(bar))}
                for i, bar in enumerate(bars)
            ]
    return profile.model_copy(update=figures)


def _household_weights(table: pa.Table) -> np.ndarray:
    """Return the households each row stands for.

    Raises:
        ValueError: If the file does not say, with the reason.
    """
    if WEIGHT_COLUMN not in table.column_names:
        raise ValueError(f"It has no column {WEIGHT_COLUMN} with the households each row stands for")
    try:
        weights = household_weights(table)
    except (ValueError, pa.ArrowInvalid) as exc:
        raise ValueError(f"Its column {WEIGHT_COLUMN} must hold a number, 0 or more, in every row") from exc
    if not weights.sum() > 0:
        raise ValueError(f"Its column {WEIGHT_COLUMN} says that no row stands for any household")
    return weights


@router.get("/{population_id}/profile", response_model=PopulationProfileResponse)
async def profile_population(population_id: str) -> PopulationProfileResponse:
    """Get per-column profile statistics — AC-1, #3."""
    file_path = _find_population_file(population_id)

    if file_path is None:
        raise HTTPException(
            status_code=404,
            detail={
                "what": f"Population '{population_id}' not found",
                "why": "No population file exists for this ID",
                "fix": "Choose a population of the library",
            },
        )

    try:
        table = _load_population_table(file_path)
        weights = why_rows = None
        try:
            weights = _household_weights(table)
        except ValueError as exc:
            why_rows = str(exc)
        columns = []

        for col_name in table.column_names:
            column = table.column(col_name)
            arrow_type = column.type

            # Determine profile type based on PyArrow type
            if pa.types.is_integer(arrow_type) or pa.types.is_floating(arrow_type):
                profile: ColumnProfile = _compute_numeric_profile(table, col_name)
            elif pa.types.is_boolean(arrow_type):
                profile = _compute_boolean_profile(table, col_name)
            else:
                # String or other types are treated as categorical
                profile = _compute_categorical_profile(table, col_name)

            columns.append(
                ColumnProfileEntry(
                    name=col_name,
                    profile=profile,
                    households=(
                        _count_households(profile, column, weights)
                        if weights is not None and col_name != WEIGHT_COLUMN
                        else None
                    ),
                )
            )

        return PopulationProfileResponse(
            id=population_id,
            columns=columns,
            why_rows=why_rows,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Failed to profile population '%s'", population_id)
        raise HTTPException(
            status_code=500,
            detail={
                "what": "Failed to compute population profile",
                "why": str(e),
                "fix": "Check that the file is a valid CSV or Parquet file",
            },
        )


# =============================================================================
# Crosstab endpoint — Task 20.7.4
# =============================================================================


@router.get("/{population_id}/crosstab", response_model=PopulationCrosstabResponse)
async def crosstab_population(
    population_id: str,
    col_a: str,
    col_b: str,
    count: Literal["rows", "households"] = "rows",
) -> PopulationCrosstabResponse:
    """Count the rows, or the households they stand for, by pair of values of two columns."""
    file_path = _find_population_file(population_id)

    if file_path is None:
        raise HTTPException(
            status_code=404,
            detail={
                "what": f"Population '{population_id}' not found",
                "why": "No population file exists for this ID",
                "fix": "Choose a population of the library",
            },
        )

    try:
        table = _load_population_table(file_path)

        # Validate columns exist
        if col_a not in table.column_names:
            raise HTTPException(
                status_code=400,
                detail={
                    "what": f"Column '{col_a}' not found",
                    "why": "The specified column does not exist in this population",
                    "fix": "Choose a column that the population has",
                },
            )

        if col_b not in table.column_names:
            raise HTTPException(
                status_code=400,
                detail={
                    "what": f"Column '{col_b}' not found",
                    "why": "The specified column does not exist in this population",
                    "fix": "Choose a column that the population has",
                },
            )

        # Compute cross-tabulation using groupby
        try:
            weights = _household_weights(table) if count == "households" else None
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={
                    "what": "The households of this population cannot be counted",
                    "why": str(exc),
                    "fix": f"Count the rows of the file, or correct the column {WEIGHT_COLUMN} in it",
                },
            ) from exc
        try:
            if weights is None:
                grouped = table.group_by([col_a, col_b]).aggregate(
                    [(col_a, "count", pc.CountOptions(mode="all"))]  # Rows without a value count too
                )
            else:
                pairs = pa.table({"a": table.column(col_a), "b": table.column(col_b), "weight": weights})
                sums = pairs.group_by(["a", "b"]).aggregate([("weight", "sum")])
                households = pc.cast(pc.round(sums.column("weight_sum")), pa.int64())
                grouped = pa.table(
                    [sums.column("a"), sums.column("b"), households], names=[col_a, col_b, f"{col_a}_count"]
                )

            # Sort by count descending
            sorted_table = grouped.sort_by([(col_a + "_count", "descending")])

            # Limit to max combinations
            total_rows = sorted_table.num_rows
            truncated = total_rows > CROSSTAB_MAX_COMBINATIONS
            limited_table = sorted_table.slice(0, min(CROSSTAB_MAX_COMBINATIONS, total_rows))

            # Convert to list of dicts
            data = []
            for i in range(limited_table.num_rows):
                row = {}
                for j, name in enumerate(limited_table.column_names):
                    val = limited_table[j][i].as_py()
                    row[name] = val
                data.append(row)

            return PopulationCrosstabResponse(
                col_a=col_a,
                col_b=col_b,
                data=data,
                truncated=truncated,
            )

        except Exception as e:
            logger.exception("Failed to compute crosstab for population '%s'", population_id)
            raise HTTPException(
                status_code=500,
                detail={
                    "what": "Failed to compute cross-tabulation",
                    "why": str(e),
                    "fix": "Ensure both columns contain compatible data types",
                },
            )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Failed to crosstab population '%s'", population_id)
        raise HTTPException(
            status_code=500,
            detail={
                "what": "Failed to load population for crosstab",
                "why": str(e),
                "fix": "Check that the file is a valid CSV or Parquet file",
            },
        )


# =============================================================================
# Upload endpoint — Task 20.7.5
# =============================================================================


@router.get("/{population_id}/investment-decisions", response_model=InvestmentDecisionsResponse)
async def describe_investment_decisions(population_id: str) -> InvestmentDecisionsResponse:
    """Say whether households can buy cars and heating systems, and with which values."""
    from reformlab.investment.calibration import CALIBRATION_FILE, ROLES, load_calibration

    file_path = _find_population_file(population_id)
    if file_path is None:
        raise HTTPException(
            status_code=404,
            detail={
                "what": f"Population '{population_id}' not found",
                "why": "No population file exists for this ID",
                "fix": "Check available populations via GET /api/populations",
            },
        )
    path = file_path.parent / CALIBRATION_FILE
    if not path.exists():
        return InvestmentDecisionsResponse(
            available=False, why="This population does not describe cars and heating systems."
        )
    calibration = load_calibration(path)
    return InvestmentDecisionsResponse(
        available=True,
        first_year=calibration.first_year,
        parameters=[
            InvestmentParameter(
                **{**entry, "role": ROLES[entry["role"]]},
                tested_range=calibration.tested_range(entry["name"]),
            )
            for entry in calibration.parameters
        ],
        assumptions=list(calibration.assumptions),
    )


@router.post("/upload", response_model=PopulationUploadResponse)
async def upload_population(
    file: UploadFile = File(...),
) -> PopulationUploadResponse:
    """Upload a CSV or Parquet file as a new population — AC-1, #3."""
    # Validate file extension
    filename = file.filename or "upload"
    ext = Path(filename).suffix.lower()

    if ext not in _DATA_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail={
                "what": "Invalid file type",
                "why": "Only CSV and Parquet files are supported",
                "fix": "Upload a .csv or .parquet file",
            },
        )

    # Generate unique population ID
    population_id = f"uploaded-{uuid.uuid4()}"
    uploaded_dir = _get_uploaded_dir()

    # Save file with size limit to prevent memory exhaustion
    data_file = uploaded_dir / f"{population_id}{ext}"
    try:
        # Story 21.2 code review fix: Stream file to disk with size limit
        chunk_size = 64 * 1024  # 64 KB chunks
        total_size = 0
        with data_file.open("wb") as f:
            while chunk := file.file.read(chunk_size):
                total_size += len(chunk)
                if total_size > MAX_UPLOAD_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail={
                            "what": "File too large",
                            "why": f"Maximum upload size is {MAX_UPLOAD_SIZE // (1024 * 1024)} MB",
                            "fix": "Upload a smaller file or split into multiple files",
                        },
                    )
                f.write(chunk)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Failed to save uploaded file")
        raise HTTPException(
            status_code=500,
            detail={
                "what": "Failed to save uploaded file",
                "why": str(e),
                "fix": "Try uploading the file again",
            },
        )

    # Load and validate
    try:
        table = _load_population_table(data_file)
        row_count = table.num_rows
        column_count = table.num_columns
        column_names = set(table.column_names)

        # Validate columns
        matched_columns = list(column_names & _KNOWN_COLUMNS)
        unrecognized_columns = list(column_names - _KNOWN_COLUMNS)
        missing_required = list(_REQUIRED_COLUMNS - column_names)

        valid = len(missing_required) == 0

        # Create metadata sidecar with evidence fields (Story 21.2 / AC3)
        canonical_origin, access_mode, trust_status = _map_to_canonical_evidence("uploaded")
        meta = {
            "id": population_id,
            "origin": "uploaded",  # Legacy field preserved
            # Story 21.2 / AC3: Canonical evidence fields
            "canonical_origin": canonical_origin,
            "access_mode": access_mode,
            "trust_status": trust_status,
            "created_date": datetime.now(timezone.utc).isoformat(),
            "original_filename": filename,
            "file_path": str(data_file),
        }

        meta_file = uploaded_dir / f"{population_id}.meta.json"
        meta_file.write_text(json.dumps(meta, indent=2))

        return PopulationUploadResponse(
            id=population_id,
            name=filename,
            row_count=row_count,
            column_count=column_count,
            matched_columns=matched_columns,
            unrecognized_columns=unrecognized_columns,
            missing_required=missing_required,
            valid=valid,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Failed to validate uploaded file")
        # Clean up data file on error
        try:
            data_file.unlink()
        except Exception:
            pass
        raise HTTPException(
            status_code=400,
            detail={
                "what": "Failed to parse uploaded file",
                "why": str(e),
                "fix": "Ensure the file is a valid CSV or Parquet file",
            },
        )


def save_generated_population(table: pa.Table, name: str, how: dict[str, Any]) -> str:
    """Keep a population merged on screen, with how it was made. Return its ID.

    A name already taken gets a number, so that the library tells the merges apart.
    """
    population_id = f"merged-{uuid.uuid4()}"
    taken = {item.name for item in _scan_populations_with_origin()}
    names = itertools.chain([name], (f"{name} ({number})" for number in itertools.count(2)))
    canonical_origin, access_mode, trust_status = _map_to_canonical_evidence("generated")
    meta = {
        "id": population_id,
        "origin": "generated",
        "canonical_origin": canonical_origin,
        "access_mode": access_mode,
        "trust_status": trust_status,
        "created_date": datetime.now(timezone.utc).isoformat(),
        "original_filename": next(candidate for candidate in names if candidate not in taken),
        "how": how,
    }
    uploaded_dir = _get_uploaded_dir()
    pq.write_table(table, uploaded_dir / f"{population_id}.parquet")
    (uploaded_dir / f"{population_id}.meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return population_id


# =============================================================================
# Delete endpoint — Task 20.7.6
# =============================================================================


@router.delete("/{population_id}", status_code=204)
async def delete_population(
    population_id: str,
    store: ResultStore = Depends(get_result_store),
) -> None:
    """Delete an uploaded or generated population — AC-1."""
    file_path = _find_population_file(population_id)

    if file_path is None:
        raise HTTPException(
            status_code=404,
            detail={
                "what": f"Population '{population_id}' not found",
                "why": "No population file exists for this ID",
                "fix": "Choose a population of the library",
            },
        )

    origin = _get_population_origin(population_id, file_path)

    if origin == "built-in":
        raise HTTPException(
            status_code=403,
            detail={
                "what": "Cannot delete built-in population",
                "why": "Built-in populations are protected and cannot be deleted",
                "fix": "Only uploaded and generated populations can be deleted",
            },
        )

    # Delete data file and sidecar
    try:
        file_path.unlink()
    except Exception:
        pass

    uploaded_dir = _get_uploaded_dir()

    for sidecar in (
        uploaded_dir / f"{population_id}.meta.json",
        _get_data_dir() / f"{population_id}.manifest.json",
    ):
        sidecar.unlink(missing_ok=True)

    return None
