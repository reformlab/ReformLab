# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Names of the results: OpenFisca uses French variables, the rest of ReformLab English columns."""

from __future__ import annotations

import pyarrow as pa

from reformlab.computation.types import ComputationResult

# OpenFisca variable: column in ReformLab. The last four are variables that ReformLab adds to OpenFisca.
OUTPUT_NAMES: dict[str, str] = {
    "revenu_disponible": "disposable_income",
    "irpp_economique": "income_tax",
    "impots_directs": "direct_taxes",
    "salaire_net": "income",
    "prestations_sociales": "social_benefits",
    "montant_subvention": "subsidy_amount",
    "eligible_subvention": "subsidy_eligible",
    "malus_ecologique": "vehicle_malus",
    "aide_energie": "energy_poverty_aid",
}

# The variables asked from OpenFisca.
LIVE_OUTPUT_VARIABLES: tuple[str, ...] = tuple(OUTPUT_NAMES)

# A result without any of them cannot be read by the indicators.
_REQUIRED_COLUMNS = ("carbon_tax", "disposable_income", "income")


class NormalizationError(Exception):
    """A result whose columns cannot be read."""

    def __init__(self, *, what: str, why: str, fix: str) -> None:
        self.what = what
        self.why = why
        self.fix = fix
        super().__init__(f"{what} — {why} — {fix}")


def normalize_computation_result(result: ComputationResult) -> pa.Table:
    """Return the outputs with their names in ReformLab. Unknown columns are kept as they are.

    In a policy set, the columns of each policy start with its type and rank, such as
    ``subsidy_1_montant_subvention``: this prefix is kept.
    """
    table = result.output_fields
    in_a_set = result.metadata.get("source") == "portfolio"
    names = [_name(column, in_a_set) for column in table.column_names]

    if twice := sorted({name for name in names if names.count(name) > 1}):
        raise NormalizationError(
            what="Output normalization failed",
            why=f"several output columns would be named {', '.join(twice)}",
            fix="Remove one of them from the outputs of the adapter",
        )
    if not set(names) & set(_REQUIRED_COLUMNS):
        raise NormalizationError(
            what="Output normalization failed",
            why=(
                f"the result has none of the columns {', '.join(_REQUIRED_COLUMNS)}, "
                f"only {', '.join(names)}"
            ),
            fix="Add one of them to the output variables of the adapter",
        )
    return table.rename_columns(names)


def _name(column: str, in_a_set: bool) -> str:
    if column in OUTPUT_NAMES:
        return OUTPUT_NAMES[column]
    if in_a_set:
        for variable, name in OUTPUT_NAMES.items():
            if column.endswith(f"_{variable}"):
                return column.removesuffix(variable) + name
    return column
