# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The results of a run: one row per household and year."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq

from reformlab.computation.result_normalizer import normalize_computation_result
from reformlab.orchestrator.runner import YearState
from reformlab.orchestrator.steps import COMPUTATION_RESULT_KEY


@dataclass(frozen=True)
class PanelOutput:
    """The table of results, with the columns ``household_id`` and ``year``."""

    table: pa.Table

    @classmethod
    def from_years(cls, states: Mapping[int, YearState]) -> PanelOutput:
        """Put the results of each year one under the other.

        Raises:
            NormalizationError: If the results have no column that the indicators can read.
        """
        tables = []
        for year, state in sorted(states.items()):
            table = normalize_computation_result(state.data[COMPUTATION_RESULT_KEY])
            if "household_id" not in table.column_names:  # OpenFisca returns no identifier
                table = table.append_column("household_id", pa.array(range(table.num_rows)))
            if "year" in table.column_names:
                table = table.drop_columns(["year"])
            tables.append(table.append_column("year", pa.array([year] * table.num_rows)))
        return cls(pa.concat_tables(tables, promote_options="permissive"))

    @property
    def shape(self) -> tuple[int, int]:
        return (self.table.num_rows, self.table.num_columns)

    def to_csv(self, path: str | Path) -> Path:
        pa_csv.write_csv(self.table, path)
        return Path(path)

    def to_parquet(self, path: str | Path, about: Mapping[str, str] | None = None) -> Path:
        """Write the table, and in the file what ``about`` says of it."""
        known = self.table.schema.metadata or {}
        added = {key.encode(): value.encode() for key, value in (about or {}).items()}
        pq.write_table(self.table.replace_schema_metadata({**known, **added}), path)
        return Path(path)
