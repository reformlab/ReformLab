# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Tests for the INSEE data source loader.

Covers protocol compliance, schema correctness, CSV parsing (including
ZIP extraction, encoding fallback, suppressed value handling), factory
functions, and the full CachedLoader download lifecycle.

Implements Story 11.2 (Implement INSEE data source loader).
"""

from __future__ import annotations

import io
import logging
import urllib.error
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pyarrow as pa
import pytest

from reformlab.population.loaders.base import DataSourceLoader, SourceConfig
from reformlab.population.loaders.cache import SourceCache
from reformlab.population.loaders.errors import DataSourceValidationError
from reformlab.population.loaders.insee import (
    _DATASET_SCHEMAS,
    AVAILABLE_DATASETS,
    INSEE_CATALOG,
    INSEEDataset,
    INSEELoader,
    get_insee_loader,
    make_insee_config,
)

# ====================================================================
# Helpers
# ====================================================================


def _make_zip(csv_bytes: bytes, filename: str = "data.csv") -> bytes:
    """Create a ZIP archive containing a single CSV file."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(filename, csv_bytes)
    return buf.getvalue()


def _make_zip_multi(files: dict[str, bytes]) -> bytes:
    """Create a ZIP archive containing multiple files."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buf.getvalue()


def _mock_urlopen(data: bytes) -> MagicMock:
    """Create a mock context manager for urllib.request.urlopen."""
    mock_response = MagicMock()
    mock_response.read.return_value = data
    mock_response.__enter__ = MagicMock(return_value=mock_response)
    mock_response.__exit__ = MagicMock(return_value=False)
    return mock_response


# ====================================================================
# AC #1, #2: Protocol compliance
# ====================================================================


class TestINSEELoaderProtocol:
    """INSEELoader satisfies DataSourceLoader protocol."""

    def test_isinstance_check(self, source_cache: SourceCache) -> None:
        """Given an INSEELoader instance, it satisfies DataSourceLoader."""
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        assert isinstance(loader, DataSourceLoader)

    def test_has_download_method(self, source_cache: SourceCache) -> None:
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        assert callable(getattr(loader, "download", None))

    def test_has_status_method(self, source_cache: SourceCache) -> None:
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        assert callable(getattr(loader, "status", None))

    def test_has_schema_method(self, source_cache: SourceCache) -> None:
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        assert callable(getattr(loader, "schema", None))


# ====================================================================
# AC #1: Schema correctness
# ====================================================================


class TestINSEELoaderSchema:
    """schema() returns valid pa.Schema with expected fields and types."""

    def test_commune_schema_fields(self, source_cache: SourceCache) -> None:
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        schema = loader.schema()
        assert isinstance(schema, pa.Schema)
        expected_names = [
            "commune_code", "nb_fiscal_households", "median_income",
            "decile_1", "decile_2", "decile_3", "decile_4",
            "decile_6", "decile_7", "decile_8", "decile_9",
        ]
        assert schema.names == expected_names

    def test_commune_schema_types(self, source_cache: SourceCache) -> None:
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        schema = loader.schema()
        assert schema.field("commune_code").type == pa.utf8()
        assert schema.field("nb_fiscal_households").type == pa.float64()
        assert schema.field("median_income").type == pa.float64()
        for i in (1, 2, 3, 4, 6, 7, 8, 9):
            assert schema.field(f"decile_{i}").type == pa.float64()

    def test_iris_declared_schema_fields(self, source_cache: SourceCache) -> None:
        loader = get_insee_loader("filosofi_2021_iris_declared", cache=source_cache)
        schema = loader.schema()
        assert "iris_code" in schema.names
        assert "median_declared_income" in schema.names

    def test_iris_disposable_schema_fields(self, source_cache: SourceCache) -> None:
        loader = get_insee_loader("filosofi_2021_iris_disposable", cache=source_cache)
        schema = loader.schema()
        assert "iris_code" in schema.names
        assert "median_disposable_income" in schema.names

    def test_all_datasets_have_schemas(self) -> None:
        for ds_id in AVAILABLE_DATASETS:
            assert ds_id in _DATASET_SCHEMAS, f"Missing schema for {ds_id}"


# ====================================================================
# AC #1: _fetch() parsing
# ====================================================================


class TestINSEELoaderFetch:
    """_fetch() correctly parses CSV fixtures into pa.Table."""

    def test_commune_csv_parsing(
        self,
        source_cache: SourceCache,
        filosofi_commune_csv_bytes: bytes,
    ) -> None:
        """Given fixture CSV, _fetch returns correctly parsed pa.Table."""
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        config = make_insee_config("filosofi_2021_commune")

        zip_bytes = _make_zip(filosofi_commune_csv_bytes, "FILO2021_DISP_COM.csv")

        with patch("urllib.request.urlopen", return_value=_mock_urlopen(zip_bytes)):
            table = loader._fetch(config)

        assert isinstance(table, pa.Table)
        assert table.num_rows == 3
        assert table.schema.names == loader.schema().names

        # Check commune_code column
        codes = table.column("commune_code").to_pylist()
        assert codes[0] == "01001"
        assert codes[1] == "75056"

        # Check numeric values
        medians = table.column("median_income").to_pylist()
        assert medians[0] == 25820.0
        assert medians[1] == 29730.0

    def test_iris_declared_csv_parsing(
        self,
        source_cache: SourceCache,
        insee_fixture_dir: Path,
    ) -> None:
        """Given IRIS declared fixture CSV, _fetch returns correctly parsed pa.Table."""
        loader = get_insee_loader("filosofi_2021_iris_declared", cache=source_cache)
        config = make_insee_config("filosofi_2021_iris_declared")
        csv_bytes = (insee_fixture_dir / "filosofi_2021_iris_declared.csv").read_bytes()
        zip_bytes = _make_zip(csv_bytes, "BASE_TD_FILO_IRIS_2021_DEC.csv")

        with patch("urllib.request.urlopen", return_value=_mock_urlopen(zip_bytes)):
            table = loader._fetch(config)

        assert table.num_rows == 5
        assert table.column("iris_code").to_pylist()[0] == "010040101"
        # The last three neighbourhoods are written ns, nd, and a real value
        assert table.column("median_declared_income").to_pylist() == [19330.0, 16830.0, None, None, 10560.0]

    def test_iris_disposable_csv_parsing(
        self,
        source_cache: SourceCache,
        insee_fixture_dir: Path,
    ) -> None:
        """Given IRIS disposable fixture CSV, _fetch returns correctly parsed pa.Table."""
        loader = get_insee_loader("filosofi_2021_iris_disposable", cache=source_cache)
        config = make_insee_config("filosofi_2021_iris_disposable")
        csv_bytes = (insee_fixture_dir / "filosofi_2021_iris_disposable.csv").read_bytes()
        zip_bytes = _make_zip(csv_bytes, "BASE_TD_FILO_IRIS_2021_DISP.csv")

        with patch("urllib.request.urlopen", return_value=_mock_urlopen(zip_bytes)):
            table = loader._fetch(config)

        assert table.num_rows == 5
        # Verify disposable values differ from declared fixture values
        assert table.column("median_disposable_income").to_pylist() == [20350.0, 18570.0, None, None, 14690.0]


# ====================================================================
# AC #1: ZIP extraction
# ====================================================================


class TestINSEELoaderFetchZip:
    """ZIP-wrapped CSV extraction works correctly."""

    def test_zip_extraction(
        self,
        source_cache: SourceCache,
        filosofi_commune_csv_bytes: bytes,
    ) -> None:
        """Given a ZIP-wrapped CSV, extraction succeeds."""
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        config = make_insee_config("filosofi_2021_commune")
        zip_bytes = _make_zip(filosofi_commune_csv_bytes, "FILO2021_DISP_COM.csv")

        with patch("urllib.request.urlopen", return_value=_mock_urlopen(zip_bytes)):
            table = loader._fetch(config)

        assert table.num_rows == 3

    def test_zip_without_the_data_file_raises(self, source_cache: SourceCache) -> None:
        """The error names the file that is gone and those the archive holds."""
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        config = make_insee_config("filosofi_2021_commune")
        zip_bytes = _make_zip_multi({"readme.txt": b"hello"})

        with patch("urllib.request.urlopen", return_value=_mock_urlopen(zip_bytes)):
            with pytest.raises(DataSourceValidationError, match="DISP_COM.csv'. It holds: readme.txt"):
                loader._fetch(config)

    def test_zip_with_several_csv_reads_the_named_one(
        self,
        source_cache: SourceCache,
        filosofi_commune_csv_bytes: bytes,
    ) -> None:
        """INSEE ships the data with a dictionary, and declared with disposable income."""
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        config = make_insee_config("filosofi_2021_commune")
        zip_bytes = _make_zip_multi({
            "FILO2021_DEC_COM.csv": b"CODGEO;Q221\n75056;1\n",
            "FILO2021_DISP_COM.csv": filosofi_commune_csv_bytes,
            "meta_FILO2021_DISP_COM.csv": b"COD_VAR;LIB_VAR\n",
        })

        with patch("urllib.request.urlopen", return_value=_mock_urlopen(zip_bytes)):
            table = loader._fetch(config)

        assert table.column("median_income").to_pylist()[1] == 29730.0

    def test_invalid_zip_raises(self, source_cache: SourceCache) -> None:
        """Given invalid ZIP data, raises DataSourceValidationError."""
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        config = make_insee_config("filosofi_2021_commune")

        with patch("urllib.request.urlopen", return_value=_mock_urlopen(b"not a zip")):
            with pytest.raises(DataSourceValidationError, match="Invalid ZIP archive"):
                loader._fetch(config)


# ====================================================================
# AC #1: Encoding fallback
# ====================================================================


class TestINSEELoaderFetchEncodingFallback:
    """Latin-1 fallback when UTF-8 decode fails."""

    def test_latin1_fallback(self, source_cache: SourceCache) -> None:
        """Given Latin-1 encoded CSV, encoding fallback succeeds."""
        # Raw bytes with Latin-1 byte 0xe9 (é), which is not UTF-8
        bad_utf8_csv = (
            b"CODGEO;LIBGEO;NBMEN21;Q221;D121;D221;D321;D421;D621;D721;D821;D921\n"
            b"01001;L'Abergement-Cl\xe9menciat;330;22050,5;12180;14790;17120;19460;24950;28420;33500;42890\n"
        )
        zip_bytes = _make_zip(bad_utf8_csv, "FILO2021_DISP_COM.csv")

        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        config = make_insee_config("filosofi_2021_commune")

        with patch("urllib.request.urlopen", return_value=_mock_urlopen(zip_bytes)):
            table = loader._fetch(config)

        assert table.num_rows == 1
        assert table.column("median_income").to_pylist() == [22050.5]


# ====================================================================
# AC #1: Suppressed value handling
# ====================================================================


class TestINSEELoaderFetchSuppressedValues:
    """INSEE null markers ('s', 'nd') produce null values in output."""

    def test_suppressed_values_become_null(
        self,
        source_cache: SourceCache,
        filosofi_commune_csv_bytes: bytes,
    ) -> None:
        """Rows with 's' and 'nd' in numeric columns produce nulls."""
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        config = make_insee_config("filosofi_2021_commune")
        zip_bytes = _make_zip(filosofi_commune_csv_bytes, "FILO2021_DISP_COM.csv")

        with patch("urllib.request.urlopen", return_value=_mock_urlopen(zip_bytes)):
            table = loader._fetch(config)

        # A small municipality has a median but no deciles, a smaller one has neither
        assert table.column("median_income").to_pylist() == [25820.0, 29730.0, None]
        for i in (1, 2, 3, 4, 6, 7, 8, 9):
            values = table.column(f"decile_{i}").to_pylist()
            assert values[0] is None and values[1] is not None and values[2] is None, f"decile_{i}"

    def test_non_suppressed_values_are_present(
        self,
        source_cache: SourceCache,
        filosofi_commune_csv_bytes: bytes,
    ) -> None:
        """Non-suppressed rows have actual numeric values."""
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        config = make_insee_config("filosofi_2021_commune")
        zip_bytes = _make_zip(filosofi_commune_csv_bytes, "FILO2021_DISP_COM.csv")

        with patch("urllib.request.urlopen", return_value=_mock_urlopen(zip_bytes)):
            table = loader._fetch(config)

        # Paris, as INSEE publishes it
        assert table.column("median_income")[1].as_py() == 29730.0
        assert table.column("decile_1")[1].as_py() == 11240.0
        assert table.column("nb_fiscal_households")[1].as_py() == 1007247.0


# ====================================================================
# AC #1: HTTP error handling
# ====================================================================


class TestINSEELoaderFetchHTTPError:
    """Network errors are caught and re-raised as OSError."""

    def test_http_404_raises_oserror(self, source_cache: SourceCache) -> None:
        """HTTPError (404) is re-raised as OSError."""
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        config = make_insee_config("filosofi_2021_commune")

        with patch(
            "urllib.request.urlopen",
            side_effect=urllib.error.HTTPError(
                config.url, 404, "Not Found", {}, None  # type: ignore[arg-type]
            ),
        ):
            with pytest.raises(OSError, match="Failed to download"):
                loader._fetch(config)

    def test_urlerror_raises_oserror(self, source_cache: SourceCache) -> None:
        """URLError is re-raised as OSError."""
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        config = make_insee_config("filosofi_2021_commune")

        with patch(
            "urllib.request.urlopen",
            side_effect=urllib.error.URLError("Connection refused"),
        ):
            with pytest.raises(OSError, match="Failed to download"):
                loader._fetch(config)

    def test_connection_error_raises_oserror(self, source_cache: SourceCache) -> None:
        """Generic OSError is re-raised as OSError."""
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        config = make_insee_config("filosofi_2021_commune")

        with patch(
            "urllib.request.urlopen",
            side_effect=ConnectionResetError("Connection reset"),
        ):
            with pytest.raises(OSError, match="Failed to download"):
                loader._fetch(config)


# ====================================================================
# AC #1: Full download() integration via CachedLoader
# ====================================================================


class TestINSEELoaderDownloadIntegration:
    """Full download() cycle: cache miss → fetch → cache → cache hit."""

    def test_cache_miss_then_hit(
        self,
        source_cache: SourceCache,
        filosofi_commune_csv_bytes: bytes,
    ) -> None:
        """First download fetches from network, second reads from cache."""
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        config = make_insee_config("filosofi_2021_commune")
        zip_bytes = _make_zip(filosofi_commune_csv_bytes, "FILO2021_DISP_COM.csv")

        # First call: cache miss → fetch
        with patch("urllib.request.urlopen", return_value=_mock_urlopen(zip_bytes)) as mock_url:
            pop1, manifest1 = loader.download(config)
            assert mock_url.called

        assert pop1.primary_table.num_rows == 3

        # Second call: cache hit → no network
        with patch("urllib.request.urlopen") as mock_url2:
            pop2, manifest2 = loader.download(config)
            mock_url2.assert_not_called()

        assert pop2.primary_table.num_rows == 3
        assert pop2.primary_table.schema.equals(pop1.primary_table.schema)


# ====================================================================
# AC #2, #3: Catalog and factory
# ====================================================================


class TestINSEELoaderCatalog:
    """AVAILABLE_DATASETS and get_insee_loader catalog behavior."""

    def test_available_datasets_has_minimum(self) -> None:
        """At least 3 income distribution datasets are available."""
        assert len(AVAILABLE_DATASETS) >= 3

    def test_available_datasets_contents(self) -> None:
        assert "filosofi_2021_commune" in AVAILABLE_DATASETS
        assert "filosofi_2021_iris_declared" in AVAILABLE_DATASETS
        assert "filosofi_2021_iris_disposable" in AVAILABLE_DATASETS

    def test_catalog_entries_are_insee_datasets(self) -> None:
        for ds_id, ds in INSEE_CATALOG.items():
            assert isinstance(ds, INSEEDataset)
            assert ds.dataset_id == ds_id
            assert ds.url.startswith("https://")

    def test_get_insee_loader_returns_loader(self, source_cache: SourceCache) -> None:
        for ds_id in AVAILABLE_DATASETS:
            loader = get_insee_loader(ds_id, cache=source_cache)
            assert isinstance(loader, INSEELoader)
            assert isinstance(loader, DataSourceLoader)

    def test_get_insee_loader_invalid_id_raises(self, source_cache: SourceCache) -> None:
        """Invalid dataset ID raises DataSourceValidationError with suggestions."""
        with pytest.raises(DataSourceValidationError, match="Unknown INSEE dataset") as exc_info:
            get_insee_loader("nonexistent_dataset", cache=source_cache)
        assert "filosofi_2021_commune" in str(exc_info.value)

    def test_get_insee_loader_default_logger(self, source_cache: SourceCache) -> None:
        """When logger is None, a default logger is used."""
        loader = get_insee_loader("filosofi_2021_commune", cache=source_cache)
        assert loader._logger.name == "reformlab.population.loaders.insee"

    def test_get_insee_loader_custom_logger(self, source_cache: SourceCache) -> None:
        """Custom logger is passed through."""
        custom_logger = logging.getLogger("test.custom")
        loader = get_insee_loader(
            "filosofi_2021_commune",
            cache=source_cache,
            logger=custom_logger,
        )
        assert loader._logger is custom_logger


# ====================================================================
# AC #1, #2: make_insee_config
# ====================================================================


class TestMakeInseeConfig:
    """make_insee_config produces correct SourceConfig."""

    def test_commune_config(self) -> None:
        config = make_insee_config("filosofi_2021_commune")
        assert isinstance(config, SourceConfig)
        assert config.provider == "insee"
        assert config.dataset_id == "filosofi_2021_commune"
        assert config.url == INSEE_CATALOG["filosofi_2021_commune"].url
        assert config.description == INSEE_CATALOG["filosofi_2021_commune"].description

    def test_config_with_params(self) -> None:
        config = make_insee_config("filosofi_2021_commune", year="2021")
        assert config.params == {"year": "2021"}

    def test_all_catalog_entries_produce_valid_config(self) -> None:
        for ds_id in AVAILABLE_DATASETS:
            config = make_insee_config(ds_id)
            assert config.provider == "insee"
            assert config.dataset_id == ds_id

    def test_invalid_id_raises(self) -> None:
        with pytest.raises(DataSourceValidationError, match="Unknown INSEE dataset"):
            make_insee_config("nonexistent_dataset")


# ====================================================================
# INSEEDataset frozen dataclass
# ====================================================================


class TestINSEEDataset:
    """INSEEDataset is a frozen dataclass with correct defaults."""

    def test_frozen(self) -> None:
        ds = INSEEDataset(dataset_id="test", description="test", url="https://example.com", file_format="csv")
        with pytest.raises(AttributeError):
            ds.dataset_id = "changed"  # type: ignore[misc]

    def test_defaults(self) -> None:
        ds = INSEEDataset(dataset_id="test", description="test", url="https://example.com", file_format="csv")
        assert ds.encoding == "utf-8"
        assert ds.separator == ";"
        assert ds.decimal_point == ","
        assert ds.null_markers == ("s", "so", "nd", "ns", "")
        assert ds.file_in_zip == ""
        assert ds.columns == ()
