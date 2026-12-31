# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy sets: what they hold, and their form as plain data."""

from __future__ import annotations

from typing import Any

import pytest

from reformlab.templates import (
    CarbonTaxParameters,
    EnergyVoucherParameters,
    PolicyConfig,
    PolicyError,
    PolicyPortfolio,
)
from reformlab.templates.portfolios import portfolio_from_dict, portfolio_to_dict
from reformlab.templates.schema import PolicyParameters, TaxBenefitParameters
from reformlab.text import Refusal

_TAX = CarbonTaxParameters(rate_schedule={2026: 50.0})
_VOUCHER = EnergyVoucherParameters(rate_schedule={2026: 1.0})


def test_a_set_has_at_least_one_policy() -> None:
    assert PolicyPortfolio(name="one", policies=(PolicyConfig(policy=_TAX),)).policy_count == 1
    with pytest.raises(PolicyError, match="'none' is empty"):
        PolicyPortfolio(name="none", policies=())


def test_a_set_written_then_read_is_the_same_in_the_same_order() -> None:
    voucher = PolicyConfig(policy=_VOUCHER, name="voucher")
    tax = PolicyConfig(policy=_TAX, name="tax")
    policy_set = PolicyPortfolio(name="set", policies=(voucher, tax), description="Two policies")

    assert portfolio_from_dict(portfolio_to_dict(policy_set)) == policy_set


@pytest.mark.parametrize(
    ("policies", "what", "why"),
    [
        ((_VOUCHER, _TAX, _VOUCHER), "one energy voucher", "pay it twice"),
        ((TaxBenefitParameters(), _VOUCHER), "income tax is simulated alone", "different populations"),
        ((_TAX, TaxBenefitParameters()), "income tax is simulated alone", "different populations"),
    ],
)
def test_policies_whose_amounts_do_not_add_up_are_not_put_together(
    policies: tuple[PolicyParameters, ...], what: str, why: str
) -> None:
    with pytest.raises(Refusal) as refusal:
        PolicyPortfolio(name="set", policies=tuple(PolicyConfig(policy) for policy in policies))

    assert what in refusal.value.what.en and why in refusal.value.why.en
    assert "ensemble" in refusal.value.what.fr or "seule" in refusal.value.what.fr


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
