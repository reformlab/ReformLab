# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Reads the wanted columns of a public CSV file, and says which one is gone when its format changed."""

from __future__ import annotations

import csv
import io
import itertools

import pyarrow as pa
import pyarrow.csv as pcsv

from reformlab.population.loaders.errors import DataSourceValidationError


def read_columns(
    raw: bytes,
    *,
    source: str,
    columns: tuple[tuple[str, str], ...],
    schema: pa.Schema,
    encodings: tuple[str, ...],
    separator: str,
    null_markers: tuple[str, ...],
    decimal_point: str = ".",
    skip_rows: int = 0,
) -> pa.Table:
    """Return the ``columns`` of a CSV file under their project names, with the types of ``schema``.

    ``columns`` holds ``(name in the file, project name)`` pairs. The first of ``encodings`` that reads
    the file and finds every column is used. ``source`` names the dataset in error messages.
    """
    wanted = [name for name, _ in columns]
    closest: list[str] = []
    for encoding in encodings:
        try:
            text = raw.decode(encoding).removeprefix("\ufeff")
        except UnicodeDecodeError:
            continue
        lines = csv.reader(io.StringIO(text), delimiter=separator)
        try:
            header = next(itertools.islice(lines, skip_rows, None), [])
        except csv.Error:  # bytes that are not text in this encoding, such as those of UTF-16
            continue
        if set(wanted) <= set(header):
            break
        if not closest or len(set(wanted) & set(header)) > len(set(wanted) & set(closest)):
            closest = header
    else:
        if not closest:
            raise DataSourceValidationError(
                summary="Unreadable file",
                reason=f"{source} is empty or is not text in {' or '.join(encodings)}",
                fix="Check what the publisher now serves at the address of the dataset",
            )
        missing = [name for name in wanted if name not in closest]
        raise DataSourceValidationError(
            summary="The publisher changed the format of the file",
            reason=f"{source} has no column {', '.join(repr(name) for name in missing)}. "
            f"Its columns are: {', '.join(closest[:40])}",
            fix="Update the column names of this dataset in reformlab/population/loaders",
        )

    try:
        table = pcsv.read_csv(
            io.BytesIO(text.encode()),
            read_options=pcsv.ReadOptions(skip_rows=skip_rows),
            parse_options=pcsv.ParseOptions(delimiter=separator, newlines_in_values=True),
            convert_options=pcsv.ConvertOptions(
                null_values=list(null_markers),
                column_types={name: schema.field(project_name).type for name, project_name in columns},
                include_columns=wanted,
                decimal_point=decimal_point,
            ),
        )
    except pa.ArrowInvalid as exc:
        raise DataSourceValidationError(
            summary="Unreadable value in the file",
            reason=f"{source}: {exc}",
            fix="Check the values and the decimal mark of the file, then update this dataset in "
            "reformlab/population/loaders",
        ) from exc
    if table.num_rows == 0:
        raise DataSourceValidationError(
            summary="The file has no rows",
            reason=f"{source} holds the names of its columns and nothing else",
            fix="Check what the publisher now serves at the address of the dataset",
        )
    return table.rename_columns([project_name for _, project_name in columns])
