# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Tests of the reader that the four public data loaders share."""

from __future__ import annotations

from typing import Any

import pyarrow as pa
import pytest

from reformlab.population.loaders.csv_columns import read_columns
from reformlab.population.loaders.errors import DataSourceValidationError

_COLUMNS = (("Code", "code"), ("Médiane", "median"))
_SCHEMA = pa.schema([pa.field("code", pa.utf8()), pa.field("median", pa.float64())])


def _read(raw: bytes, **options: Any) -> pa.Table:
    settings: dict[str, Any] = {
        "source": "insee/incomes",
        "columns": _COLUMNS,
        "schema": _SCHEMA,
        "encodings": ("utf-8",),
        "separator": ";",
        "null_markers": ("s", ""),
        "decimal_point": ",",
        **options,
    }
    return read_columns(raw, **settings)


def test_keeps_the_wanted_columns_under_their_project_names() -> None:
    table = _read("Autre;Médiane;Code\nx;1,5;01001\nx;3,61E-05;01002\nx;s;01003\n".encode())
    assert table.to_pylist() == [
        {"code": "01001", "median": 1.5},
        {"code": "01002", "median": 3.61e-05},
        {"code": "01003", "median": None},
    ]


def test_a_renamed_column_is_named_in_the_error() -> None:
    with pytest.raises(DataSourceValidationError) as error:
        _read("Code;MED21\n01001;1,5\n".encode())
    assert error.value.summary == "The publisher changed the format of the file"
    assert error.value.reason == "insee/incomes has no column 'Médiane'. Its columns are: Code, MED21"
    assert "reformlab/population/loaders" in error.value.fix


def test_names_the_missing_column_in_the_encoding_that_reads_the_others() -> None:
    with pytest.raises(DataSourceValidationError) as error:
        _read("Médiane;CODGEO\n1,5;01001\n".encode(), encodings=("windows-1252", "utf-8"))
    assert error.value.reason == "insee/incomes has no column 'Code'. Its columns are: Médiane, CODGEO"


def test_a_file_without_rows_is_refused() -> None:
    with pytest.raises(DataSourceValidationError, match="holds the names of its columns and nothing else"):
        _read("Code;Médiane\n".encode())


@pytest.mark.parametrize("raw", [b"", b"\xff\xfe\xff", "Code;Médiane\r\n01001;1,5\r\n".encode("utf-16-be")])
def test_an_empty_or_unreadable_file_is_refused(raw: bytes) -> None:
    with pytest.raises(DataSourceValidationError, match="insee/incomes is empty or is not text in utf-8"):
        _read(raw)


def test_a_number_that_is_not_one_is_refused_with_the_name_of_the_source() -> None:
    with pytest.raises(DataSourceValidationError, match="insee/incomes: .*1.5"):
        _read("Code;Médiane\n01001;1.5\n".encode())


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "windows-1252"])
def test_finds_the_encoding_in_which_the_columns_exist(encoding: str) -> None:
    raw = "Code;Médiane\n01001;1,5\n".encode(encoding)
    assert _read(raw, encodings=("utf-8", "windows-1252")).num_rows == 1
    assert _read(raw, encodings=("windows-1252", "utf-8")).num_rows == 1


def test_a_line_break_inside_quotes_does_not_cut_the_row() -> None:
    table = _read('Code;Autre;Médiane\n"01001";"two\nlines";1,5\n'.encode())
    assert table.to_pylist() == [{"code": "01001", "median": 1.5}]
