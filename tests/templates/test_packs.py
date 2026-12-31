# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The templates shipped with ReformLab. test_store.py checks that each one is saved and read back."""

from __future__ import annotations

from typing import Any

import pytest

from reformlab.templates.packs import find_template, list_templates, load_template
from reformlab.templates.schema import (
    CarbonTaxParameters,
    EnergyVoucherParameters,
    PolicyParameters,
    PurchaseAidParameters,
    TaxBenefitParameters,
    TransferParameters,
)

_SHIPPED: dict[str, tuple[str, type[PolicyParameters], dict[str, Any]]] = {
    "carbon-tax-flat-no-redistribution": ("carbon_tax", CarbonTaxParameters, {"redistribution_type": ""}),
    "carbon-tax-flat-lump-sum-dividend": (
        "carbon_tax",
        CarbonTaxParameters,
        {"redistribution_type": "lump_sum"},
    ),
    "carbon-tax-flat-progressive-dividend": (
        "carbon_tax",
        CarbonTaxParameters,
        {"redistribution_type": "progressive_dividend"},
    ),
    "carbon-tax-progressive-no-redistribution": (
        "carbon_tax",
        CarbonTaxParameters,
        {"redistribution_type": ""},
    ),
    "carbon-tax-progressive-progressive-dividend": (
        "carbon_tax",
        CarbonTaxParameters,
        {"redistribution_type": "progressive_dividend"},
    ),
    "aid-solar-panels": (
        "purchase_aid",
        PurchaseAidParameters,
        {"decision": "solar_panels", "changes": {"small_aid": 1000, "large_aid": 1000}},
    ),
    "bonus-malus-next-car": (
        "purchase_aid",
        PurchaseAidParameters,
        {"decision": "next_car"},
    ),
    "energy-voucher-france": (
        "energy_voucher",
        EnergyVoucherParameters,
        {"rate_schedule": dict.fromkeys(range(2026, 2037), 1.0), "changes": {}},
    ),
    "aid-gas-homes": (
        "transfer",
        TransferParameters,
        {"who": {"income_decile": {"at_most": 3}, "heating": ["gas"]}, "amount": 200},
    ),
    "rebate-by-tenth": ("transfer", TransferParameters, {"amount": [*range(200, 0, -20)]}),
    "aid-falling-with-income": (
        "transfer",
        TransferParameters,
        {"who": {"income_by_unit": {"below": 13000}}},
    ),
    "aid-high-energy-bills": ("transfer", TransferParameters, {"take_up": "claims"}),
    "levy-second-car": ("transfer", TransferParameters, {"paid_by": "households"}),
    "income-tax-cut-2020": (
        "tax_benefit",
        TaxBenefitParameters,
        {
            "changes": {
                "first_rate": 0.11,
                "second_threshold": 25659.0,
                "third_threshold": 73369.0,
                "discount_single": 777.0,
                "discount_couple": 1286.0,
                "discount_slope": 0.4525,
                "modest_income_reduction": 0.0,
            }
        },
    ),
}


def test_the_list_of_shipped_templates() -> None:
    assert set(list_templates()) == set(_SHIPPED)


@pytest.mark.parametrize("name", _SHIPPED)
def test_a_shipped_template(name: str) -> None:
    policy_type, parameters, values = _SHIPPED[name]
    template = load_template(name)

    assert name in list_templates(policy_type)
    assert type(template.policy) is parameters
    assert template.policy.policy_type == policy_type
    years = template.year_schedule.end_year - template.year_schedule.start_year
    assert years == 0 if policy_type == "tax_benefit" else years >= 9  # incomes are those of one year
    assert {field: getattr(template.policy, field) for field in values} == values


@pytest.mark.parametrize(
    "name",
    [name for name in _SHIPPED if name.startswith("carbon-tax") and "progressive" in name],
)
def test_a_rate_or_a_dividend_by_income_gives_a_value_to_each_tenth(name: str) -> None:
    policy = load_template(name).policy
    scales = [scale for scale in (*policy.thresholds, policy.income_weights) if scale]
    assert scales
    assert all(scale.keys() >= {f"decile_{tenth}" for tenth in range(1, 11)} for scale in scales)


def test_an_unknown_name() -> None:
    assert find_template("nothing") is None
    with pytest.raises(FileNotFoundError, match="'nothing' not found. Available: .*carbon-tax-flat"):
        load_template("nothing")
