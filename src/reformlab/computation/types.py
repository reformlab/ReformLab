# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

import pyarrow as pa

# Story 23.1 / AC-1, AC-2: Runtime mode literal type
RuntimeMode = Literal["live", "replay"]

if TYPE_CHECKING:
    from reformlab.templates.schema import PolicyParameters

type OutputFields = pa.Table


@dataclass(frozen=True)
class PopulationData:
    """Wraps a population dataset with metadata.

    The underlying data is a PyArrow Table keyed by entity type
    (e.g. ``"individu"``, ``"menage"``).  A single-entity dataset
    can use the default ``"default"`` key.

    **Narrow Scope (Story 21.3 / AC5):**
    This type stays narrow — governance metadata (asset_id, origin, trust status,
    etc.) lives in the ``DataAssetDescriptor`` envelope, not here. The ``metadata``
    dict carries only runtime/technical metadata (e.g., ingestion timestamps,
    schema hashes), not governance data.
    """

    tables: dict[str, pa.Table]
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_table(
        cls, table: pa.Table, entity_type: str = "default"
    ) -> PopulationData:
        """Wrap a flat PyArrow table as a single-entity PopulationData.

        Args:
            table: The PyArrow table to wrap.
            entity_type: Entity key for the table (default: ``"default"``).
        """
        return cls(tables={entity_type: table}, metadata={})

    @property
    def primary_table(self) -> pa.Table:
        """Return the first (or only) entity table regardless of key name."""
        if not self.tables:
            msg = "PopulationData has no tables"
            raise ValueError(msg)
        return next(iter(self.tables.values()))

    @property
    def row_count(self) -> int:
        """Total rows across all entity tables."""
        return sum(t.num_rows for t in self.tables.values())

    def __repr__(self) -> str:
        entities = list(self.tables.keys())
        meta_keys = list(self.metadata.keys()) if self.metadata else []
        return (
            f"PopulationData(entities={entities}, "
            f"rows={self.row_count}, "
            f"metadata_keys={meta_keys})"
        )


@dataclass(frozen=True)
class PolicyConfig:
    """Scenario parameters for a single computation period.

    The ``policy`` field carries a typed ``PolicyParameters`` object
    at runtime. Adapters and orchestrator steps receive the full typed
    policy; manifests record it with ``policy_to_dict()``.
    """

    policy: PolicyParameters
    name: str = ""
    description: str = ""


@dataclass(frozen=True)
class ComputationResult:
    """Result returned by a ComputationAdapter.compute() call.

    Attributes:
        output_fields: Mapped output data as a PyArrow Table. When all output
            variables belong to a single entity, this is that entity's table.
            When variables span multiple entities, this contains the person-entity
            table (primary entity).
        adapter_version: Version string of the adapter that produced the result.
        period: The computation period (e.g. year).
        metadata: Timing, row count, and other run-level information.
        entity_tables: Per-entity output tables keyed by entity plural name
            (e.g. ``"individus"``, ``"foyers_fiscaux"``). Empty dict when all
            outputs belong to a single entity (backward-compatible default).
            Story 9.2: Handle multi-entity output arrays.
    """

    output_fields: OutputFields
    adapter_version: str
    period: int
    metadata: dict[str, Any] = field(default_factory=dict)
    entity_tables: dict[str, pa.Table] = field(default_factory=dict)
