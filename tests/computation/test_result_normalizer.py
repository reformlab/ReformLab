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


def _result(*columns: str, in_a_set: bool = False) -> ComputationResult:
    return ComputationResult(
        output_fields=pa.table({name: [float(i)] for i, name in enumerate(columns)}),
        adapter_version="test",
        period=2026,
        metadata={"source": "portfolio"} if in_a_set else {},
    )


def test_each_variable_asked_from_openfisca_gets_its_name() -> None:
    table = normalize_computation_result(_result(*LIVE_OUTPUT_VARIABLES))

    assert table.column_names == [
        "disposable_income",
        "income_tax",
        "direct_taxes",
        "income",
        "social_benefits",
        "subsidy_amount",
        "subsidy_eligible",
        "vehicle_malus",
        "energy_poverty_aid",
    ]
    assert table.column("income").to_pylist() == [3.0]


def test_other_columns_are_kept() -> None:
    columns = ["household_id", "carbon_tax", "rebate_salaire_net"]

    assert normalize_computation_result(_result(*columns)).column_names == columns


def test_in_a_set_the_prefix_of_each_policy_is_kept() -> None:
    result = _result(
        "household_id",
        "income",
        "energy_poverty_aid_1_aide_energie",
        "parking_levy_montant_subvention",
        in_a_set=True,
    )

    assert normalize_computation_result(result).column_names == [
        "household_id",
        "income",
        "energy_poverty_aid_1_energy_poverty_aid",
        "parking_levy_subsidy_amount",
    ]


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
