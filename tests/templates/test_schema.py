# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Types of policies, those shipped and those a user adds, and the years of a scenario."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import FrozenInstanceError, dataclass

import pytest

from reformlab.templates import schema
from reformlab.templates.exceptions import TemplateError
from reformlab.templates.schema import (
    BaselineScenario,
    CarbonTaxParameters,
    FeebateParameters,
    PolicyParameters,
    PolicyType,
    RebateParameters,
    SubsidyParameters,
    YearSchedule,
    get_policy_type,
    infer_policy_type,
    parameters_class,
    register_custom_template,
    register_policy_type,
    unregister_policy_type,
)

_SHIPPED = {
    PolicyType.CARBON_TAX: CarbonTaxParameters,
    PolicyType.SUBSIDY: SubsidyParameters,
    PolicyType.REBATE: RebateParameters,
    PolicyType.FEEBATE: FeebateParameters,
}


@dataclass(frozen=True)
class ParkingLevy(PolicyParameters):
    levy: float = 50.0


@dataclass(frozen=True)
class NotAPolicy:
    levy: float = 50.0


@dataclass
class CanBeModified:
    levy: float = 50.0


@pytest.fixture(autouse=True)
def _forget_the_types_of_the_test() -> Iterator[None]:
    before = set(schema._CUSTOM_POLICY_TYPES)
    yield
    for name in set(schema._CUSTOM_POLICY_TYPES) - before:
        unregister_policy_type(name)


def test_the_years_of_a_scenario() -> None:
    years = YearSchedule(2026, 2028)

    assert (years.years, years.duration) == ((2026, 2027, 2028), 3)
    assert 2028 in years and 2029 not in years
    with pytest.raises(ValueError, match="start_year.*end_year"):
        YearSchedule(2036, 2026)


@pytest.mark.parametrize("policy_type", _SHIPPED)
def test_a_shipped_type_and_its_parameters(policy_type: PolicyType) -> None:
    parameters = _SHIPPED[policy_type]

    assert get_policy_type(policy_type.value) is policy_type
    assert parameters_class(policy_type.value) is parameters
    assert infer_policy_type(parameters(rate_schedule={})) is policy_type


def test_a_policy_cannot_be_modified() -> None:
    policy = CarbonTaxParameters(rate_schedule={2026: 50.0})
    with pytest.raises(FrozenInstanceError):
        policy.redistribution_type = "lump_sum"  # type: ignore[misc]


def test_a_scenario_takes_the_type_of_its_policy(caplog: pytest.LogCaptureFixture) -> None:
    policy = CarbonTaxParameters(rate_schedule={2026: 50.0})
    assert BaselineScenario("tax", YearSchedule(2026, 2026), policy).policy_type is PolicyType.CARBON_TAX

    other = BaselineScenario("tax", YearSchedule(2026, 2026), policy, policy_type=PolicyType.SUBSIDY)
    assert other.policy_type is PolicyType.SUBSIDY
    assert "does not match inferred type" in caplog.text


def test_parameters_without_a_type() -> None:
    with pytest.raises(TemplateError, match="register_custom_template"):
        infer_policy_type(PolicyParameters(rate_schedule={}))
    with pytest.raises(TemplateError, match="Unknown policy type: 'parking_levy'"):
        get_policy_type("parking_levy")
    with pytest.raises(TemplateError, match="'parking_levy'"):
        parameters_class("parking_levy")


def test_a_type_added_by_a_user() -> None:
    parking = register_policy_type("parking_levy")
    register_custom_template("parking_levy", ParkingLevy)

    policy = ParkingLevy(rate_schedule={2026: 1.0})
    assert infer_policy_type(policy) == get_policy_type("parking_levy") == parking
    assert parameters_class("parking_levy") is ParkingLevy
    assert BaselineScenario("levy", YearSchedule(2026, 2026), policy).policy_type == parking


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("", "non-empty"),
        ("Parking", "lowercase"),
        ("parking-levy", "snake_case"),
        ("carbon_tax", "already registered"),
        ("vehicle_malus", "already registered"),
    ],
)
def test_a_name_that_a_new_type_cannot_have(name: str, reason: str) -> None:
    with pytest.raises(TemplateError, match=reason):
        register_policy_type(name)


@pytest.mark.parametrize(
    ("parameters", "reason"),
    [
        (str, "frozen dataclass"),
        (CanBeModified, "frozen dataclass"),
        (NotAPolicy, "subclass of PolicyParameters"),
    ],
)
def test_parameters_that_a_new_type_cannot_have(parameters: type, reason: str) -> None:
    register_policy_type("parking_levy")
    with pytest.raises(TemplateError, match=reason):
        register_custom_template("parking_levy", parameters)


def test_a_type_has_one_class_of_parameters() -> None:
    register_policy_type("parking_levy")
    register_custom_template("parking_levy", ParkingLevy)
    register_policy_type("other_levy")

    @dataclass(frozen=True)
    class OtherLevy(PolicyParameters):
        pass

    with pytest.raises(TemplateError, match="already registered"):
        register_custom_template("parking_levy", OtherLevy)
    with pytest.raises(TemplateError, match="already registered"):
        register_custom_template("other_levy", ParkingLevy)
    with pytest.raises(TemplateError, match="Unknown custom policy type 'third_levy'"):
        register_custom_template("third_levy", OtherLevy)
