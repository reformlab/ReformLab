# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policies: their parameters, the ones shipped with ReformLab, the sets of a user, and their files."""

from reformlab.templates.exceptions import PolicyError, PolicySetNotFoundError, TemplateError
from reformlab.templates.loader import dump_scenario_template, load_scenario_template
from reformlab.templates.packs import find_template, list_templates, load_template
from reformlab.templates.policy_format import policy_from_dict, policy_to_dict
from reformlab.templates.portfolios import PolicyPortfolio, PolicySetStore, find_overlaps
from reformlab.templates.schema import (
    CarbonTaxParameters,
    EnergyPovertyAidParameters,
    FeebateParameters,
    PolicyConfig,
    PolicyParameters,
    RebateParameters,
    Scenario,
    SubsidyParameters,
    VehicleMalusParameters,
    YearSchedule,
)

__all__ = [
    "CarbonTaxParameters",
    "EnergyPovertyAidParameters",
    "FeebateParameters",
    "PolicyConfig",
    "PolicyError",
    "PolicyParameters",
    "PolicyPortfolio",
    "PolicySetNotFoundError",
    "PolicySetStore",
    "RebateParameters",
    "Scenario",
    "SubsidyParameters",
    "TemplateError",
    "VehicleMalusParameters",
    "YearSchedule",
    "dump_scenario_template",
    "find_overlaps",
    "find_template",
    "list_templates",
    "load_scenario_template",
    "load_template",
    "policy_from_dict",
    "policy_to_dict",
]
