# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The templates shipped with ReformLab. test_registry.py checks that each one is saved and read back."""

from __future__ import annotations

from typing import Any

import pytest

from reformlab.templates.energy_poverty_aid import EnergyPovertyAidParameters
from reformlab.templates.exceptions import TemplateError
from reformlab.templates.packs import PACKS_DIR, find_template, list_templates, load_template
from reformlab.templates.schema import (
    CarbonTaxParameters,
    FeebateParameters,
    PolicyParameters,
    RebateParameters,
    SubsidyParameters,
    infer_policy_type,
)
from reformlab.templates.vehicle_malus import VehicleMalusParameters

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
    "subsidy-energy-retrofit": ("subsidy", SubsidyParameters, {}),
    "rebate-progressive-income": ("rebate", RebateParameters, {"rebate_type": "progressive_dividend"}),
    "feebate-vehicle-emissions": ("feebate", FeebateParameters, {}),
    "vehicle-malus-french-2026": ("vehicle_malus", VehicleMalusParameters, {"emission_threshold": 108.0}),
    "vehicle-malus-flat-rate": (
        "vehicle_malus",
        VehicleMalusParameters,
        {"emission_threshold": 120.0, "malus_rate_per_gkm": 50.0},
    ),
    "energy-poverty-cheque-energie": (
        "energy_poverty_aid",
        EnergyPovertyAidParameters,
        {"income_ceiling": 11000.0, "energy_share_threshold": 0.08, "base_aid_amount": 150.0},
    ),
    "energy-poverty-generous": (
        "energy_poverty_aid",
        EnergyPovertyAidParameters,
        {"income_ceiling": 15000.0, "energy_share_threshold": 0.10, "base_aid_amount": 300.0},
    ),
}


def test_the_list_of_shipped_templates() -> None:
    assert set(list_templates()) == set(_SHIPPED)


@pytest.mark.parametrize("name", _SHIPPED)
def test_a_shipped_template(name: str) -> None:
    policy_type, parameters, values = _SHIPPED[name]
    template = load_template(name)

    assert name in list_templates(policy_type)
    assert template.policy_type is not None and template.policy_type.value == policy_type
    assert type(template.policy) is parameters
    assert infer_policy_type(template.policy).value == policy_type
    assert template.year_schedule.duration >= 10
    assert {field: getattr(template.policy, field) for field in values} == values
    assert (PACKS_DIR / policy_type / "README.md").exists()


@pytest.mark.parametrize(
    "name",
    [name for name in _SHIPPED if name.startswith("carbon-tax") and "progressive" in name],
)
def test_a_rate_or_a_dividend_by_income_gives_a_weight_to_each_tenth(name: str) -> None:
    assert len(load_template(name).policy.income_weights) == 10


def test_an_unknown_name() -> None:
    assert find_template("nothing") is None
    with pytest.raises(FileNotFoundError, match="'nothing' not found. Available: .*carbon-tax-flat"):
        load_template("nothing")


@pytest.mark.parametrize("field", ["income_ceiling", "energy_share_threshold", "max_energy_factor"])
@pytest.mark.parametrize("value", [0.0, -1.0])
def test_an_energy_aid_refuses_a_ceiling_or_threshold_that_is_not_positive(field: str, value: float) -> None:
    with pytest.raises(TemplateError, match=field):
        EnergyPovertyAidParameters(rate_schedule={}, **{field: value})
