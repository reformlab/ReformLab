# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Population validation for incumbent technology columns.

Validates that incumbent technology columns in population data match
the alternatives defined in a TechnologySet. Returns warnings for
missing columns and raises errors for unknown alternative IDs.

Story 28.2 / AC-2: Validation function for incumbent technology columns.
"""

from __future__ import annotations

import pyarrow as pa

from reformlab.computation.types import PopulationData
from reformlab.discrete_choice.errors import DiscreteChoiceError
from reformlab.discrete_choice.technology_set import TechnologySet


def validate_population_for_technology_set(
    population: PopulationData,
    technology_set: TechnologySet | None,
    *,
    entity_key: str = "menage",
) -> list[str]:
    """Return a list of human-readable warnings; raise on hard schema errors.

    Validates incumbent technology columns (e.g., ``incumbent_heating``,
    ``incumbent_vehicle``) in the population data against the alternatives
    defined in the technology set.

    Story 28.2 / AC-2: Validation function for incumbent technology columns.

    Args:
        population: Population data to validate.
        technology_set: Technology set with domain alternatives. If None,
            returns empty warnings (short-circuit for disabled decisions).
        entity_key: Entity table key to validate (default: "menage").

    Returns:
        List of warning messages (empty if no warnings). Warnings are
        non-blocking — the orchestrator records them in the manifest
        but proceeds with execution.

    Raises:
        DiscreteChoiceError: If incumbent column contains unknown
            alternative IDs (fail-loud data contract violation).
    """
    warnings: list[str] = []

    # Story 28.2 / AC-8: Short-circuit if technology_set is None
    if technology_set is None:
        return warnings

    # Check each enabled domain
    for domain_name, domain_config in technology_set.domains.items():
        if not domain_config.enabled:
            continue

        incumbent_col_name = f"incumbent_{domain_name}"

        # Get entity table
        if entity_key not in population.tables:
            warnings.append(
                f"Entity key '{entity_key}' not found in population. "
                f"Cannot validate {incumbent_col_name}."
            )
            continue

        table = population.tables[entity_key]

        # Check if incumbent column exists
        if incumbent_col_name not in table.column_names:
            warnings.append(
                f"Column '{incumbent_col_name}' not found. "
                f"All households will start at reference alternative "
                f"'{domain_config.reference_alternative_id}'."
            )
            continue

        # Validate all distinct values are known alternatives
        incumbent_col = table.column(incumbent_col_name)

        # Extract unique values from dictionary or plain string column
        if isinstance(incumbent_col.type, pa.DictionaryType):
            # ChunkedArray doesn't have .dictionary directly; use combine_chunks
            combined = incumbent_col.combine_chunks()
            unique_values = set(combined.dictionary.to_pylist())
        else:
            # Fallback for non-dictionary encoding (e.g., plain utf8)
            unique_values = set(incumbent_col.unique().to_pylist())

        # Get valid alternative IDs from technology set
        valid_ids = {alt.id for alt in domain_config.alternatives}

        # Check for unknown IDs
        unknown_ids = unique_values - valid_ids
        if unknown_ids:
            raise DiscreteChoiceError(
                f"Population contains unknown incumbent technology IDs "
                f"in column '{incumbent_col_name}': {sorted(unknown_ids)}. "
                f"Valid alternatives for domain '{domain_name}': {sorted(valid_ids)}."
            )

    return warnings


__all__ = [
    "validate_population_for_technology_set",
]
