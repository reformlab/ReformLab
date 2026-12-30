# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Types of policies, those shipped and those a user adds, and the years of a scenario."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import FrozenInstanceError, dataclass

import pytest

from reformlab.templates import schema
from reformlab.templates.exceptions import TemplateError
from reformlab.templates.schema import CarbonTaxParameters, PolicyParameters, YearSchedule, parameters_class


@pytest.fixture(autouse=True)
def _forget_the_types_of_the_test() -> Iterator[None]:
    before = dict(schema._CLASSES)
    yield
    schema._CLASSES.clear()
    schema._CLASSES.update(before)


def test_a_scenario_has_a_first_and_a_last_year() -> None:
    assert YearSchedule(2026, 2026).end_year == 2026
    with pytest.raises(ValueError, match="start_year.*end_year"):
        YearSchedule(2036, 2026)


def test_a_policy_cannot_be_modified() -> None:
    policy = CarbonTaxParameters(rate_schedule={2026: 50.0})
    with pytest.raises(FrozenInstanceError):
        policy.redistribution_type = "lump_sum"  # type: ignore[misc]


def test_a_user_can_add_a_type() -> None:
    @dataclass(frozen=True)
    class ParkingLevy(PolicyParameters, policy_type="parking_levy"):
        levy: float = 50.0

    @dataclass(frozen=True)
    class NightLevy(ParkingLevy):
        pass

    assert ParkingLevy(rate_schedule={}).policy_type == "parking_levy"
    assert NightLevy(rate_schedule={}).policy_type == "parking_levy"
    assert parameters_class("parking_levy") is ParkingLevy


def test_a_type_has_one_class_of_parameters() -> None:
    with pytest.raises(TemplateError, match="'carbon_tax' is already the one of CarbonTaxParameters"):

        class OtherTax(PolicyParameters, policy_type="carbon_tax"):
            pass

    assert parameters_class("carbon_tax") is CarbonTaxParameters
    with pytest.raises(TemplateError, match="'parking_levy'"):
        parameters_class("parking_levy")
