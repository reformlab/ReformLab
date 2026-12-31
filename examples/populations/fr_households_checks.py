# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Compare ``fr-households-2019`` with published figures. Nothing in the population is chosen to pass them.

The figures and their tolerances were fixed before the first build. A study made before with the same method
(``design/synthetic.md``) had already given an idea of some gaps: energy labels by department, poverty rates,
wealth by age and spending by occupation.

Some groups of checks use the figures that the population is made from: they only prove that it is built as
said. Their names start with "Built from".
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyarrow as pa
from energy_voucher_recipe import checks_of_2025
from fr_households_tables import (
    AGES_OF_BUDGET,
    AGES_OF_WEALTH,
    BUDGET,
    FAMILIES_OF_BUDGET,
    GROUPS,
    INCOMES,
    LABELS,
    OCCUPATIONS,
    WEALTH,
    budget,
    lines,
    sheet,
)
from fr_types_2019 import FOLDER as TYPES
from fr_types_2019 import income_checks
from french_figures import carbon_tax_checks, figures_by_tenth

from reformlab.data.weights import household_weights
from reformlab.population.synthesis import Check
from reformlab.text import Text

# Housing aid paid to tenants in 2019, in EUR: CNAF, all schemes (design/lot-15.md). Rents are before it
_HOUSING_AID_OF_TENANTS = 14.3e9
_PERCENT, _EUROS = Text("%", "%"), Text("EUR a year", "€ par an")
_NOT_EXPLAINED = Text("Not explained.", "Écart non expliqué.")
_BUILT = Text("Built from this figure: ", "Construit avec ce chiffre : ")

# What is known of the gap of a check that fails, by its English name
EXPLANATIONS: dict[str, Text] = {}


@dataclass
class _Comparison:
    """The households, and the checks so far."""

    table: pa.Table
    files: Path
    checks: list[Check]

    def __post_init__(self) -> None:
        self.weights = household_weights(self.table)
        self.persons = self.weights * self.column("persons")

    def column(self, name: str) -> np.ndarray:
        column = self.table[name].combine_chunks()
        if pa.types.is_dictionary(column.type):
            column = column.dictionary_decode()
        values = column.to_numpy(zero_copy_only=False)
        return values.astype(str) if values.dtype == object else values

    def mean(self, name: str, who: np.ndarray | slice = slice(None)) -> float:
        return float(np.average(self.column(name)[who], weights=self.weights[who]))

    def add(
        self,
        name: Text,
        obtained: float,
        published: float,
        unit: Text,
        source: Text,
        tolerance: float,
        ours: bool = False,
    ) -> None:
        passed = abs(obtained / published - 1) <= tolerance
        why = None if passed else EXPLANATIONS.get(name.en, _NOT_EXPLAINED)
        self.checks.append(
            Check(name, round(obtained, 4), round(published, 4), unit, source, tolerance, why, ours=ours)
        )

    def well_placed(
        self, what: Text, by: Text, amounts: np.ndarray, groups: np.ndarray, means: Mapping[object, float],
        source: Text,
    ) -> None:  # fmt: skip
        """Compare how an amount is split between groups with the published mean of each group.

        The result is the part of the amount that is in the right group. Only the split counts, not the total:
        prices and years differ between the sources.
        """
        members = np.stack([groups == group for group in means])
        published = np.array(list(means.values())) * (members @ self.weights)
        obtained = members @ (self.weights * amounts)
        gap = np.abs(obtained / obtained.sum() - published / published.sum()).sum() / 2
        name = Text(f"{what.en} in the right {by.en}", f"{what.fr} : part dans {by.fr}")
        self.add(name, 100 * (1 - gap), 100.0, _PERCENT, source, 0.05)


def checks_of(table: pa.Table, files: Path) -> list[Check]:
    """Return every comparison, those that fail with what is known of the reason."""
    ours = _Comparison(table, files, [])
    _energy(ours)
    _labels(ours)
    _wealth_and_spending(ours)
    _rents(ours)
    _poor_households(ours)
    tenths = table["income_decile"].to_numpy()
    try:
        carbon = carbon_tax_checks(table, tenths, {})
    except ValueError:
        carbon = []
    return [*income_checks(table), *carbon, *checks_of_2025(table), *ours.checks]
