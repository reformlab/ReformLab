# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The one reader and the one writer of policy parameters."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import pyarrow as pa
import pytest
import yaml

from reformlab.templates import (
    CarbonTaxParameters,
    FeebateParameters,
    PolicyError,
    PolicyParameters,
    RebateParameters,
    SubsidyParameters,
    policy_from_dict,
    policy_to_dict,
)
from reformlab.templates.carbon_tax.compute import simulate_household_carbon_tax
from reformlab.templates.packs import list_templates, load_template
from reformlab.templates.policy_format import EXAMPLES
from reformlab.templates.schema import EnergyPovertyAidParameters, VehicleMalusParameters

_POLICIES: dict[str, PolicyParameters] = {
    "carbon_tax": CarbonTaxParameters(
        rate_schedule={2026: 44.6, 2027: 0.0},
        exemptions=({"category": "heating_oil", "rate_reduction": 0.5},),
        covered_categories=("transport_fuel",),
        redistribution_type="progressive_dividend",
        income_weights={"decile_1": 1.5},
    ),
    "subsidy": SubsidyParameters(
        rate_schedule={2026: 1000.0}, eligible_categories=("electric_vehicle",), income_caps={2026: 50000.0}
    ),
    "rebate": RebateParameters(
        rate_schedule={2026: 1.0}, rebate_type="lump_sum", income_weights={"decile_1": 2.0}
    ),
    "feebate": FeebateParameters(
        rate_schedule={2026: 1.0}, pivot_point=120.0, fee_rate=50.0, rebate_rate=0.0
    ),
    "vehicle_malus": VehicleMalusParameters(rate_schedule={2026: 50.0}, threshold_schedule={2026: 100.0}),
    "energy_poverty_aid": EnergyPovertyAidParameters(rate_schedule={2026: 0.0}, aid_schedule={2027: 200.0}),
}


@pytest.mark.parametrize("policy_type", _POLICIES)
@pytest.mark.parametrize("text", [json, yaml], ids=["json", "yaml"])
def test_a_policy_written_then_read_is_the_same(policy_type: str, text: Any) -> None:
    write, read = (json.dumps, json.loads) if text is json else (yaml.safe_dump, yaml.safe_load)
    policy = _POLICIES[policy_type]

    assert policy_from_dict(read(write(policy_to_dict(policy))), policy_type) == policy


@pytest.mark.parametrize("name", list_templates())
def test_a_shipped_policy_written_then_read_is_the_same(name: str) -> None:
    policy = load_template(name).policy
    assert policy_from_dict(policy_to_dict(policy), policy.policy_type) == policy


def test_every_parameter_is_written_even_when_it_has_its_default() -> None:
    assert policy_to_dict(CarbonTaxParameters(rate_schedule={2026: 50.0})) == {
        "rate_schedule": {"2026": 50.0},
        "exemptions": [],
        "thresholds": [],
        "covered_categories": [],
        "redistribution_type": "",
        "income_weights": {},
    }


def test_numbers_and_years_can_be_text_or_whole() -> None:
    assert policy_from_dict({"rate_schedule": {"2026": 50, 2027: "60.5"}}, "carbon_tax").rate_schedule == {
        2026: 50.0,
        2027: 60.5,
    }


@pytest.mark.parametrize(
    ("policy_type", "expected"),
    [
        (
            "carbon_tax",
            CarbonTaxParameters({}, redistribution_type="lump_sum", income_weights={"decile_1": 1.0}),
        ),
        ("rebate", RebateParameters({}, rebate_type="lump_sum", income_weights={"decile_1": 1.0})),
    ],
)
def test_the_redistribution_can_be_a_block(policy_type: str, expected: PolicyParameters) -> None:
    block = {"redistribution": {"type": "lump_sum", "income_weights": {"decile_1": 1}}}

    assert policy_from_dict(block, policy_type) == expected


def test_without_a_type_only_what_all_policies_have_is_read() -> None:
    policy = policy_from_dict({"rate_schedule": {2026: 1}, "redistribution_type": "lump_sum"})

    assert policy == PolicyParameters(rate_schedule={2026: 1.0})


@pytest.mark.parametrize(
    ("policy_type", "data", "field"),
    [
        ("carbon_tax", {"rate_schedule": [50]}, "policy.rate_schedule"),
        ("carbon_tax", {"rate_schedule": {"next year": 50}}, "policy.rate_schedule"),
        ("carbon_tax", {"rate_schedule": {2026: "high"}}, "policy.rate_schedule"),
        ("carbon_tax", {"covered_categories": "transport_fuel"}, "policy.covered_categories"),
        ("carbon_tax", {"redistribution": "lump_sum"}, "policy.redistribution"),
        ("carbon_tax", {"redistribution": {"income_weights": {"decile_1": None}}}, "policy.income_weights"),
        ("subsidy", {"income_caps": {2026: "none"}}, "policy.income_caps"),
        ("feebate", {"pivot_point": "average"}, "policy.pivot_point"),
        ("energy_poverty_aid", {"income_ceiling": -1}, "policy"),
        ("window_tax", {}, "policy_type"),
        ("carbon_tax", {"rates": {2026: 50}}, "policy.rates"),
        ("carbon_tax", {"redistribution": {"kind": "lump_sum"}}, "policy.redistribution.kind"),
        ("subsidy", {"income_cap": {2026: 1}}, "policy.income_cap"),
        ("tax_benefit", {"changees": {"first_rate": 0.11}}, "policy.changees"),
        ("tax_benefit", {}, "policy.changes"),
        ("tax_benefit", {"changes": {}}, "policy.changes"),
        ("tax_benefit", {"changes": {"first_rate": True}}, "policy.changes"),
        ("carbon_tax", {"rate_schedule": {2026: True}}, "policy.rate_schedule"),
    ],
)
def test_a_wrong_value_names_its_field(policy_type: str, data: dict[str, Any], field: str) -> None:
    with pytest.raises(PolicyError) as error:
        policy_from_dict(data, policy_type)

    assert error.value.invalid_fields == (field,)
    assert error.value.what.en and error.value.why.en and error.value.fix.en


@pytest.mark.parametrize("name", EXAMPLES)
def test_a_wrong_form_is_refused_with_an_example_of_the_same_field(name: str) -> None:
    policy_type = "tax_benefit" if name == "changes" else "carbon_tax"
    with pytest.raises(PolicyError) as error:
        policy_from_dict({name: 0.1}, policy_type)
    assert EXAMPLES[name] in error.value.fix.en

    policy = policy_from_dict({name: json.loads(EXAMPLES[name])}, policy_type)
    if isinstance(policy, CarbonTaxParameters):
        others: dict[str, Any] = {"rate_schedule": {2026: 44.6}, "covered_categories": ("transport_fuel",)}
        others["redistribution_type"] = "progressive_dividend" if name == "income_weights" else ""
        others.pop(name, None)
        home = {"household_id": [0], "income": [3e4], "energy_transport_fuel": [1e3]}
        simulate_household_carbon_tax(pa.table(home), replace(policy, **others), 2026)
