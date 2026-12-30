# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy sets: what they hold, and their form as plain data."""

from __future__ import annotations

from typing import Any

import pytest

from reformlab.templates import (
    CarbonTaxParameters,
    PolicyConfig,
    PolicyError,
    PolicyPortfolio,
    PolicyType,
    RebateParameters,
)
from reformlab.templates.portfolios import portfolio_from_dict, portfolio_to_dict

_TAX = CarbonTaxParameters(rate_schedule={2026: 50.0})


def test_the_type_of_a_policy_comes_from_its_parameters() -> None:
    assert PolicyConfig(policy=_TAX).policy_type is PolicyType.CARBON_TAX
    with pytest.raises(PolicyError, match="given as subsidy, with the parameters of a carbon_tax"):
        PolicyConfig(policy=_TAX, policy_type=PolicyType.SUBSIDY)


def test_a_set_has_at_least_one_policy() -> None:
    assert PolicyPortfolio(name="one", policies=(PolicyConfig(policy=_TAX),)).policy_count == 1
    with pytest.raises(PolicyError, match="'none' is empty"):
        PolicyPortfolio(name="none", policies=())


def test_a_set_written_then_read_is_the_same_in_the_same_order() -> None:
    rebate = PolicyConfig(policy=RebateParameters(rate_schedule={2026: 1.0}), name="dividend")
    tax = PolicyConfig(policy=_TAX, name="tax")
    policy_set = PolicyPortfolio(name="set", policies=(rebate, tax), description="Two policies")

    assert portfolio_from_dict(portfolio_to_dict(policy_set)) == policy_set


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        ({"policies": []}, "'name'"),
        ({"name": "set"}, "'policies'"),
        ({"name": "set", "policies": ["tax"]}, "not a policy set"),
        ({"name": "set", "policies": [{"policy_type": "carbon_tax"}]}, "'policy'"),
        ({"name": "set", "policies": [{"policy": {}}]}, "'policy_type'"),
        (
            {"name": "set", "policies": [{"policy_type": "carbon_tax", "policy": {"rate_schedule": 1}}]},
            r"policies\[0\].policy.rate_schedule",
        ),
    ],
)
def test_what_is_missing_or_wrong_is_named(data: dict[str, Any], reason: str) -> None:
    with pytest.raises(PolicyError, match=reason):
        portfolio_from_dict(data)
