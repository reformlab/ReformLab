# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""INSEE institutional data source loader.

Downloads, caches, and schema-validates key INSEE Filosofi income
distribution datasets (commune-level and IRIS-level). Concrete
implementation of the ``DataSourceLoader`` protocol via ``CachedLoader``.

This is the first concrete loader in the population subsystem, establishing
the pattern for Eurostat, ADEME, and SDES loaders (Story 11.3).

Implements Story 11.2 (Implement INSEE data source loader).
References: FR36 (download and cache public datasets), FR37 (browse
available datasets).
"""

from __future__ import annotations

import http.client
import io
import logging
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

import pyarrow as pa

from reformlab.computation.ingestion import DataSchema
from reformlab.data.descriptor import DatasetDescriptor
from reformlab.population.loaders.base import CachedLoader, SourceConfig
from reformlab.population.loaders.csv_columns import read_columns
from reformlab.population.loaders.errors import DataSourceValidationError

if TYPE_CHECKING:
    from reformlab.population.loaders.cache import SourceCache


# ====================================================================
# INSEE dataset metadata
# ====================================================================


@dataclass(frozen=True)
class INSEEDataset:
    """Metadata for a known INSEE dataset.

    The ``columns`` field defines the raw-to-project column rename mapping.
    Each inner tuple is ``(raw_insee_column_name, project_column_name)``.
    ``file_in_zip`` names the data file among those of the archive.
    """

    dataset_id: str
    description: str
    url: str
    file_format: Literal["csv", "zip"]
    encoding: str = "utf-8"
    separator: str = ";"
    decimal_point: str = ","
    # s: statistical secrecy, so: not applicable, nd and ns: not available, not significant.
    null_markers: tuple[str, ...] = ("s", "so", "nd", "ns", "")
    columns: tuple[tuple[str, str], ...] = ()
    file_in_zip: str = ""


# ====================================================================
# Dataset catalog
# ====================================================================

# The 5th decile is the median: the files give it once, under the name of the median.
_DECILES = (1, 2, 3, 4, 6, 7, 8, 9)

_FILOSOFI_2021_COMMUNE_COLUMNS: tuple[tuple[str, str], ...] = (
    ("CODGEO", "commune_code"),
    ("NBMEN21", "nb_fiscal_households"),
    ("Q221", "median_income"),
    *((f"D{d}21", f"decile_{d}") for d in _DECILES),
)

_FILOSOFI_2021_IRIS_DECLARED_COLUMNS: tuple[tuple[str, str], ...] = (
    ("IRIS", "iris_code"),
    ("DEC_MED21", "median_declared_income"),
    *((f"DEC_D{d}21", f"decile_{d}") for d in _DECILES),
)

_FILOSOFI_2021_IRIS_DISPOSABLE_COLUMNS: tuple[tuple[str, str], ...] = (
    ("IRIS", "iris_code"),
    ("DISP_MED21", "median_disposable_income"),
    *((f"DISP_D{d}21", f"decile_{d}") for d in _DECILES),
)


INSEE_CATALOG: dict[str, INSEEDataset] = {
    "filosofi_2021_commune": INSEEDataset(
        dataset_id="filosofi_2021_commune",
        description="Standard of living by municipality in 2021 (Filosofi): disposable income per "
        "consumption unit, median and deciles",
        url="https://www.insee.fr/fr/statistiques/fichier/7756855/indic-struct-distrib-revenu-2021-COMMUNES_csv.zip",
        file_format="zip",
        file_in_zip="FILO2021_DISP_COM.csv",
        columns=_FILOSOFI_2021_COMMUNE_COLUMNS,
    ),
    "filosofi_2021_iris_declared": INSEEDataset(
        dataset_id="filosofi_2021_iris_declared",
        description="Declared income by neighbourhood (IRIS) in 2021 (Filosofi): per consumption unit, "
        "before benefits and taxes, median and deciles",
        url="https://www.insee.fr/fr/statistiques/fichier/8229323/BASE_TD_FILO_IRIS_2021_DEC_CSV.zip",
        file_format="zip",
        file_in_zip="BASE_TD_FILO_IRIS_2021_DEC.csv",
        columns=_FILOSOFI_2021_IRIS_DECLARED_COLUMNS,
    ),
    "filosofi_2021_iris_disposable": INSEEDataset(
        dataset_id="filosofi_2021_iris_disposable",
        description="Standard of living by neighbourhood (IRIS) in 2021 (Filosofi): disposable income per "
        "consumption unit, median and deciles",
        url="https://www.insee.fr/fr/statistiques/fichier/8229323/BASE_TD_FILO_IRIS_2021_DISP_CSV.zip",
        file_format="zip",
        file_in_zip="BASE_TD_FILO_IRIS_2021_DISP.csv",
        columns=_FILOSOFI_2021_IRIS_DISPOSABLE_COLUMNS,
    ),
}

INSEE_AVAILABLE_DATASETS: tuple[str, ...] = tuple(sorted(INSEE_CATALOG.keys()))
"""Available INSEE dataset identifiers for discovery."""

AVAILABLE_DATASETS = INSEE_AVAILABLE_DATASETS
"""Backward-compatible alias for ``INSEE_AVAILABLE_DATASETS``."""


# ====================================================================
# Per-dataset PyArrow schemas
# ====================================================================


_DECILE_FIELDS = [pa.field(f"decile_{d}", pa.float64()) for d in _DECILES]

_DATASET_SCHEMAS: dict[str, pa.Schema] = {
    "filosofi_2021_commune": pa.schema([
        pa.field("commune_code", pa.utf8()),
        pa.field("nb_fiscal_households", pa.float64()),
        pa.field("median_income", pa.float64()),
        *_DECILE_FIELDS,
    ]),
    "filosofi_2021_iris_declared": pa.schema([
        pa.field("iris_code", pa.utf8()),
        pa.field("median_declared_income", pa.float64()),
        *_DECILE_FIELDS,
    ]),
    "filosofi_2021_iris_disposable": pa.schema([
        pa.field("iris_code", pa.utf8()),
        pa.field("median_disposable_income", pa.float64()),
        *_DECILE_FIELDS,
    ]),
}


# ====================================================================
# INSEELoader
# ====================================================================

# Network-error types caught in _fetch and re-raised as OSError
_NETWORK_ERRORS: tuple[type[Exception], ...] = (
    urllib.error.URLError,
    OSError,
    http.client.HTTPException,
)

_HTTP_TIMEOUT_SECONDS = 300
"""Timeout for INSEE HTTP downloads (5 minutes, accommodates large IRIS files)."""


class INSEELoader(CachedLoader):
    """Concrete loader for INSEE institutional data sources.

    Extends ``CachedLoader`` with INSEE-specific CSV parsing, ZIP extraction,
    encoding fallback (UTF-8 → Latin-1), and null marker handling (``"s"``,
    ``"nd"``).

    Each loader instance handles one ``INSEEDataset``. Use ``get_insee_loader``
    factory to construct from a catalog dataset ID.
    """

    def __init__(
        self,
        *,
        cache: SourceCache,
        logger: logging.Logger,
        dataset: INSEEDataset,
    ) -> None:
        self._dataset = dataset
        super().__init__(cache=cache, logger=logger)

    def schema(self) -> pa.Schema:
        """Return the expected PyArrow schema for this loader's dataset."""
        return _DATASET_SCHEMAS[self._dataset.dataset_id]

    def descriptor(self) -> DatasetDescriptor:
        """Return the ``DatasetDescriptor`` for this loader's INSEE dataset."""
        ds = self._dataset
        pa_schema = self.schema()
        all_cols = tuple(pa_schema.names)
        return DatasetDescriptor(
            dataset_id=ds.dataset_id,
            provider="insee",
            description=ds.description,
            schema=DataSchema(
                schema=pa_schema,
                required_columns=all_cols,
            ),
            url=ds.url,
            column_mapping=ds.columns,
            encoding=ds.encoding,
            separator=ds.separator,
            null_markers=ds.null_markers,
            file_format=ds.file_format,
        )

    def _fetch(self, config: SourceConfig) -> pa.Table:
        """Download and parse an INSEE dataset from its URL.

        Handles ZIP-wrapped CSVs, encoding fallback, and INSEE null markers.
        Re-raises all network errors as ``OSError`` so ``CachedLoader.download()``
        can handle stale-cache fallback.
        """
        self._logger.debug(
            "event=fetch_start provider=%s dataset_id=%s url=%s",
            config.provider,
            self._dataset.dataset_id,
            config.url,
        )

        try:
            with urllib.request.urlopen(config.url, timeout=_HTTP_TIMEOUT_SECONDS) as response:  # noqa: S310
                raw_bytes = response.read()
        except _NETWORK_ERRORS as exc:
            raise OSError(
                f"Failed to download insee/{self._dataset.dataset_id} "
                f"from {config.url}: {exc}"
            ) from exc

        # Extract CSV from ZIP if needed
        csv_bytes = self._extract_csv_bytes(raw_bytes)

        # Parse CSV with encoding fallback
        table = self._parse_csv(csv_bytes)

        self._logger.debug(
            "event=fetch_complete provider=%s dataset_id=%s url=%s rows=%d columns=%d",
            config.provider,
            self._dataset.dataset_id,
            config.url,
            table.num_rows,
            table.num_columns,
        )
        return table

    def _extract_csv_bytes(self, raw_bytes: bytes) -> bytes:
        """Extract CSV bytes, handling ZIP-wrapped files."""
        if self._dataset.file_format != "zip":
            return raw_bytes

        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                if self._dataset.file_in_zip not in zf.namelist():
                    raise DataSourceValidationError(
                        summary="The publisher changed the content of the archive",
                        reason=f"insee/{self._dataset.dataset_id} has no file "
                        f"'{self._dataset.file_in_zip}'. It holds: {', '.join(zf.namelist())}",
                        fix="Update file_in_zip for this dataset in reformlab/population/loaders/insee.py",
                    )
                return zf.read(self._dataset.file_in_zip)
        except zipfile.BadZipFile as exc:
            raise DataSourceValidationError(
                summary="Invalid ZIP archive",
                reason=f"Downloaded file for insee/{self._dataset.dataset_id} "
                f"is not a valid ZIP archive: {exc}",
                fix="Check the INSEE download URL — the file may have moved or changed format",
            ) from exc

    def _parse_csv(self, csv_bytes: bytes) -> pa.Table:
        """Parse CSV bytes into a pa.Table. UTF-8 first, then Latin-1."""
        ds = self._dataset
        return read_columns(
            csv_bytes,
            source=f"insee/{ds.dataset_id}",
            columns=ds.columns,
            schema=self.schema(),
            encodings=(ds.encoding, "latin-1"),
            separator=ds.separator,
            null_markers=ds.null_markers,
            decimal_point=ds.decimal_point,
        )


# ====================================================================
# Factory and helper functions
# ====================================================================


def get_insee_loader(
    dataset_id: str,
    *,
    cache: SourceCache,
    logger: logging.Logger | None = None,
) -> INSEELoader:
    """Factory: construct an ``INSEELoader`` from a catalog dataset ID.

    Parameters
    ----------
    dataset_id : str
        A key from ``AVAILABLE_DATASETS`` (e.g. ``"filosofi_2021_commune"``).
    cache : SourceCache
        Cache infrastructure for downloaded data.
    logger : logging.Logger | None
        Optional logger. Defaults to ``reformlab.population.loaders.insee``.

    Raises
    ------
    DataSourceValidationError
        If ``dataset_id`` is not in the catalog.
    """
    if dataset_id not in INSEE_CATALOG:
        raise DataSourceValidationError(
            summary="Unknown INSEE dataset",
            reason=f"Requested dataset '{dataset_id}' is not in the INSEE catalog",
            fix=f"Available datasets: {', '.join(INSEE_AVAILABLE_DATASETS)}",
        )
    if logger is None:
        logger = logging.getLogger("reformlab.population.loaders.insee")
    return INSEELoader(
        cache=cache,
        logger=logger,
        dataset=INSEE_CATALOG[dataset_id],
    )


def make_insee_config(dataset_id: str, **params: str) -> SourceConfig:
    """Convenience: construct a ``SourceConfig`` from a catalog dataset ID.

    Parameters
    ----------
    dataset_id : str
        A key from ``AVAILABLE_DATASETS``.
    **params : str
        Additional query parameters for the download request.

    Raises
    ------
    DataSourceValidationError
        If ``dataset_id`` is not in the catalog.
    """
    if dataset_id not in INSEE_CATALOG:
        raise DataSourceValidationError(
            summary="Unknown INSEE dataset",
            reason=f"Requested dataset '{dataset_id}' is not in the INSEE catalog",
            fix=f"Available datasets: {', '.join(INSEE_AVAILABLE_DATASETS)}",
        )
    ds = INSEE_CATALOG[dataset_id]
    return SourceConfig(
        provider="insee",
        dataset_id=ds.dataset_id,
        url=ds.url,
        params=params,
        description=ds.description,
    )
