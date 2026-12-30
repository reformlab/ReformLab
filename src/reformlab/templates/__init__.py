# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Scenario template schema and loader for ReformLab.

This module provides:
- Schema dataclasses for defining scenario templates
- YAML loader/serializer for scenario template files
- Reform-as-delta resolution for reform scenarios
- JSON Schema for IDE validation support
- Template pack discovery and loading utilities
- Scenario registry with immutable versioning
- Schema migration utilities for version compatibility
"""

import reformlab.templates.energy_poverty_aid as _epa_reg  # noqa: F401  # register custom type
import reformlab.templates.vehicle_malus as _vm_reg  # noqa: F401  # register custom type
from reformlab.templates.exceptions import ScenarioError, TemplateError
from reformlab.templates.loader import (
    SCHEMA_VERSION,
    dump_scenario_template,
    get_schema_path,
    load_scenario_template,
    validate_schema_version,
)
from reformlab.templates.migration import (
    CompatibilityStatus,
    MigrationChange,
    MigrationReport,
    SchemaVersion,
    check_compatibility,
    migrate_scenario_dict,
)
from reformlab.templates.packs import PACKS_DIR, find_template, list_templates, load_template
from reformlab.templates.portfolios import (
    Overlap,
    PolicyConfig,
    PolicyPortfolio,
    PortfolioError,
    PortfolioSerializationError,
    PortfolioValidationError,
    dump_portfolio,
    find_overlaps,
    load_portfolio,
)
from reformlab.templates.reform import resolve_reform_definition
from reformlab.templates.registry import (
    RegistryEntry,
    RegistryError,
    ScenarioNotFoundError,
    ScenarioRegistry,
    ScenarioVersion,
    VersionNotFoundError,
)
from reformlab.templates.schema import (
    BaselineScenario,
    CarbonTaxParameters,
    CustomPolicyType,
    FeebateParameters,
    PolicyParameters,
    PolicyType,
    RebateParameters,
    ReformScenario,
    ScenarioTemplate,
    SubsidyParameters,
    YearSchedule,
    get_policy_type,
    infer_policy_type,
    register_custom_template,
    register_policy_type,
)

__all__ = [
    # Portfolio types
    "PolicyConfig",
    "PolicyPortfolio",
    "PortfolioError",
    "PortfolioSerializationError",
    "PortfolioValidationError",
    "Overlap",
    "find_overlaps",
    "dump_portfolio",
    "load_portfolio",
    # Migration types and functions
    "CompatibilityStatus",
    "MigrationChange",
    "MigrationReport",
    "SchemaVersion",
    "check_compatibility",
    "migrate_scenario_dict",
    # Registry types
    "RegistryEntry",
    "RegistryError",
    "ScenarioNotFoundError",
    "ScenarioRegistry",
    "ScenarioVersion",
    "VersionNotFoundError",
    # Schema types
    "BaselineScenario",
    "CarbonTaxParameters",
    "FeebateParameters",
    "PolicyParameters",
    "PolicyType",
    "RebateParameters",
    "ReformScenario",
    "ScenarioTemplate",
    "SubsidyParameters",
    "YearSchedule",
    # Loader functions
    "dump_scenario_template",
    "get_schema_path",
    "load_scenario_template",
    "resolve_reform_definition",
    "validate_schema_version",
    # Shipped templates
    "PACKS_DIR",
    "find_template",
    "list_templates",
    "load_template",
    # Inference and registration
    "infer_policy_type",
    "register_policy_type",
    "register_custom_template",
    "get_policy_type",
    "CustomPolicyType",
    # Exceptions
    "ScenarioError",
    "TemplateError",
    # Constants
    "SCHEMA_VERSION",
]
