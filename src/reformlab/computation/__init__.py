# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
from __future__ import annotations

from reformlab.computation.adapter import ComputationAdapter
from reformlab.computation.compat_matrix import (
    CompatibilityInfo,
    get_compatibility_info,
    load_matrix,
)
from reformlab.computation.exceptions import ApiMappingError, CompatibilityError
from reformlab.computation.ingestion import (
    DEFAULT_OPENFISCA_OUTPUT_SCHEMA,
    DataSchema,
    IngestionError,
    IngestionResult,
    TypeMismatch,
    ingest,
    ingest_csv,
    ingest_parquet,
)
from reformlab.computation.openfisca_api_adapter import OpenFiscaApiAdapter
from reformlab.computation.types import (
    ComputationResult,
    OutputFields,
    PolicyConfig,
    PopulationData,
    RuntimeMode,
)

__all__ = [
    "ApiMappingError",
    "CompatibilityInfo",
    "ComputationAdapter",
    "ComputationResult",
    "CompatibilityError",
    "OpenFiscaApiAdapter",
    "DEFAULT_OPENFISCA_OUTPUT_SCHEMA",
    "DataSchema",
    "IngestionError",
    "IngestionResult",
    "OutputFields",
    "PolicyConfig",
    "PopulationData",
    "RuntimeMode",
    "TypeMismatch",
    "ingest",
    "ingest_csv",
    "ingest_parquet",
    "get_compatibility_info",
    "load_matrix",
]
