# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What an engine receives and returns."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import pyarrow as pa

if TYPE_CHECKING:
    from reformlab.templates.schema import PolicyParameters


@dataclass(frozen=True)
class PopulationData:
    """The households: a table named ``default`` with one row each, or tables of persons and groups."""

    tables: dict[str, pa.Table]
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_table(cls, table: pa.Table, entity_type: str = "default") -> PopulationData:
        return cls(tables={entity_type: table})

    @property
    def primary_table(self) -> pa.Table:
        """Return the first table, or the only one."""
        if not self.tables:
            raise ValueError("PopulationData has no tables")
        return next(iter(self.tables.values()))

    @property
    def row_count(self) -> int:
        return sum(table.num_rows for table in self.tables.values())

    def __repr__(self) -> str:
        return f"PopulationData(entities={list(self.tables)}, rows={self.row_count})"


@dataclass(frozen=True)
class PolicyConfig:
    """A policy, and the name that messages and results give it."""

    policy: PolicyParameters
    name: str = ""


@dataclass(frozen=True)
class ComputationResult:
    """Results of one year.

    ``output_fields`` is the table to read. When an engine gives results for several kinds of
    entities (persons, tax households...), ``entity_tables`` has one table for each.
    """

    output_fields: pa.Table
    adapter_version: str
    period: int
    metadata: dict[str, Any] = field(default_factory=dict)
    entity_tables: dict[str, pa.Table] = field(default_factory=dict)
