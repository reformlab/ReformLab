# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policies: their parameters, the ones shipped with ReformLab, the sets of a user, and their files."""

import reformlab.templates.energy_poverty_aid  # registers its policy type
import reformlab.templates.vehicle_malus  # noqa: F401  # registers its policy type
from reformlab.templates.exceptions import PolicyError, PolicySetNotFoundError, TemplateError
from reformlab.templates.loader import dump_scenario_template, load_scenario_template
from reformlab.templates.packs import find_template, list_templates, load_template
from reformlab.templates.policy_format import policy_from_dict, policy_to_dict
from reformlab.templates.portfolios import PolicyConfig, PolicyPortfolio, PolicySetStore, find_overlaps
from reformlab.templates.schema import (
    BaselineScenario,
    CarbonTaxParameters,
    FeebateParameters,
    PolicyParameters,
    PolicyType,
    RebateParameters,
    SubsidyParameters,
    YearSchedule,
    infer_policy_type,
    register_custom_template,
    register_policy_type,
)

__all__ = [
    "BaselineScenario",
    "CarbonTaxParameters",
    "FeebateParameters",
    "PolicyConfig",
    "PolicyError",
    "PolicyParameters",
    "PolicyPortfolio",
    "PolicySetNotFoundError",
    "PolicySetStore",
    "PolicyType",
    "RebateParameters",
    "SubsidyParameters",
    "TemplateError",
    "YearSchedule",
    "dump_scenario_template",
    "find_overlaps",
    "find_template",
    "infer_policy_type",
    "list_templates",
    "load_scenario_template",
    "load_template",
    "policy_from_dict",
    "policy_to_dict",
    "register_custom_template",
    "register_policy_type",
]
