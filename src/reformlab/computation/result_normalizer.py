# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Names of the results: OpenFisca uses French variables, the rest of ReformLab English columns."""

from __future__ import annotations

import pyarrow as pa

from reformlab.computation.types import ComputationResult
from reformlab.text import Refusal, Text

# OpenFisca variable: column in ReformLab
OUTPUT_NAMES: dict[str, str] = {
    "revenu_disponible": "disposable_income",
    "irpp_economique": "income_tax",
    "impots_directs": "direct_taxes",
    "salaire_net": "income",
    "prestations_sociales": "social_benefits",
    "cheque_energie": "energy_poverty_aid",
}

# The variables asked from OpenFisca.
LIVE_OUTPUT_VARIABLES: tuple[str, ...] = tuple(OUTPUT_NAMES)

# A result without any of them cannot be read by the indicators.
_REQUIRED_COLUMNS = ("carbon_tax", "disposable_income", "income")
_UNREADABLE = Text("The result of the engine cannot be read", "Le résultat du moteur de calcul est illisible")


class NormalizationError(Refusal):
    """A result whose columns cannot be read."""


def normalize_computation_result(result: ComputationResult) -> pa.Table:
    """Return the outputs with their names in ReformLab. Other columns are kept as they are."""
    table = result.output_fields
    names = [OUTPUT_NAMES.get(column, column) for column in table.column_names]

    if twice := sorted({name for name in names if names.count(name) > 1}):
        raise NormalizationError(
            _UNREADABLE,
            Text(
                f"Several of its columns would be named {', '.join(twice)}",
                f"Plusieurs de ses colonnes s'appelleraient {', '.join(twice)}",
            ),
            Text(
                "Remove one of them from the outputs of the engine",
                "Retirez l'une d'elles des sorties du moteur de calcul",
            ),
        )
    if not set(names) & set(_REQUIRED_COLUMNS):
        required = ", ".join(_REQUIRED_COLUMNS)
        raise NormalizationError(
            _UNREADABLE,
            Text(
                f"It has none of the columns {required}, only {', '.join(names)}",
                f"Il n'a aucune des colonnes {required}, seulement {', '.join(names)}",
            ),
            Text(
                "Add one of them to the outputs of the engine",
                "Ajoutez l'une d'elles aux sorties du moteur de calcul",
            ),
        )
    return table.rename_columns(names)
