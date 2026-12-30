# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""OpenFisca variables get the names used in ReformLab."""

from __future__ import annotations

import pyarrow as pa
import pytest

from reformlab.computation.result_normalizer import (
    LIVE_OUTPUT_VARIABLES,
    NormalizationError,
    normalize_computation_result,
)
from reformlab.computation.types import ComputationResult


def _result(*columns: str) -> ComputationResult:
    return ComputationResult(
        output_fields=pa.table({name: [float(i)] for i, name in enumerate(columns)}),
        adapter_version="test",
        period=2026,
    )


def test_each_variable_asked_from_openfisca_gets_its_name() -> None:
    table = normalize_computation_result(_result(*LIVE_OUTPUT_VARIABLES))

    assert table.column_names == [
        "disposable_income",
        "income_tax",
        "direct_taxes",
        "income",
        "social_benefits",
        "energy_poverty_aid",
    ]
    assert table.column("income").to_pylist() == [3.0]


def test_other_columns_are_kept() -> None:
    columns = ["household_id", "carbon_tax", "carbon_tax_0_carbon_tax"]

    assert normalize_computation_result(_result(*columns)).column_names == columns


def test_two_columns_cannot_have_the_same_name() -> None:
    with pytest.raises(NormalizationError, match="several output columns would be named income"):
        normalize_computation_result(_result("income", "salaire_net"))


def test_a_result_that_no_indicator_can_read_is_refused() -> None:
    with pytest.raises(NormalizationError) as error:
        normalize_computation_result(_result("household_id", "agec"))

    assert error.value.why == (
        "the result has none of the columns carbon_tax, disposable_income, income, only household_id, agec"
    )
    assert error.value.fix
