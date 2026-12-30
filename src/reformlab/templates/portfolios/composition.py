# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Portfolio YAML serialization and deserialization, and detection of overlapping policies.

Story 12.1: Define PolicyPortfolio dataclass and composition logic
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Any

import yaml

from reformlab.templates.portfolios.exceptions import (
    PortfolioSerializationError,
    PortfolioValidationError,
)
from reformlab.templates.portfolios.portfolio import PolicyConfig, PolicyPortfolio
from reformlab.templates.schema import CustomPolicyType, PolicyParameters, PolicyType


@dataclass(frozen=True)
class Overlap:
    """Two policies of a set that apply to the same thing in the same years: their amounts add up.

    Attributes:
        policy_indices: Positions of the two policies in the set.
        years: Years when both apply.
        categories: What both cover, empty when the policies do not say what they cover.
        description: The same, in words for the screen.
    """

    policy_indices: tuple[int, int]
    years: tuple[int, ...]
    categories: tuple[str, ...]
    description: str


def portfolio_to_dict(portfolio: PolicyPortfolio) -> dict[str, Any]:
    """Convert PolicyPortfolio to dictionary for YAML serialization.

    Args:
        portfolio: The portfolio to convert

    Returns:
        Dictionary with canonical structure for YAML serialization
    """
    policies_data = []
    for config in portfolio.policies:
        assert config.policy_type is not None  # guaranteed by __post_init__
        policy_dict: dict[str, Any] = {
            "name": config.name,
            "policy_type": config.policy_type.value,
            "policy": _policy_parameters_to_dict(config.policy),
        }
        policies_data.append(policy_dict)

    return {
        "$schema": "portfolio.schema.json",  # Its $id: no path of the machine that wrote it
        "name": portfolio.name,
        "version": portfolio.version,
        "description": portfolio.description,
        "policies": policies_data,
    }


def _policy_parameters_to_dict(policy: Any) -> dict[str, Any]:
    """Convert PolicyParameters to dictionary.

    Args:
        policy: PolicyParameters instance

    Returns:
        Dictionary representation
    """
    result: dict[str, Any] = {}

    # Common fields
    if hasattr(policy, "rate_schedule") and policy.rate_schedule:
        result["rate_schedule"] = dict(policy.rate_schedule)

    if hasattr(policy, "exemptions") and policy.exemptions:
        result["exemptions"] = list(policy.exemptions)

    if hasattr(policy, "thresholds") and policy.thresholds:
        result["thresholds"] = list(policy.thresholds)

    if hasattr(policy, "covered_categories") and policy.covered_categories:
        result["covered_categories"] = list(policy.covered_categories)

    # Carbon tax specific
    # Without a redistribution type, the weights are progressive tax rates: keep them too.
    if hasattr(policy, "redistribution_type"):
        redistribution: dict[str, Any] = {}
        if policy.redistribution_type:
            redistribution["type"] = policy.redistribution_type
        if policy.income_weights:
            redistribution["income_weights"] = dict(policy.income_weights)
        if redistribution:
            result["redistribution"] = redistribution

    # Subsidy specific
    if hasattr(policy, "eligible_categories") and policy.eligible_categories:
        result["eligible_categories"] = list(policy.eligible_categories)

    if hasattr(policy, "income_caps") and policy.income_caps:
        result["income_caps"] = dict(policy.income_caps)

    # Rebate specific
    if hasattr(policy, "rebate_type") and policy.rebate_type:
        result["rebate_type"] = policy.rebate_type

    # Rebate income_weights (top-level field, not inside redistribution)
    if (
        hasattr(policy, "income_weights")
        and policy.income_weights
        and not hasattr(policy, "redistribution_type")
    ):
        result["income_weights"] = dict(policy.income_weights)

    # Feebate specific
    if hasattr(policy, "pivot_point") and policy.pivot_point is not None:
        result["pivot_point"] = policy.pivot_point

    if hasattr(policy, "fee_rate") and policy.fee_rate is not None:
        result["fee_rate"] = policy.fee_rate

    if hasattr(policy, "rebate_rate") and policy.rebate_rate is not None:
        result["rebate_rate"] = policy.rebate_rate

    # Custom PolicyParameters subclass — serialize extra fields via introspection
    import dataclasses

    from reformlab.templates.schema import (
        CarbonTaxParameters,
        FeebateParameters,
        PolicyParameters,
        RebateParameters,
        SubsidyParameters,
    )

    _BUILTIN_TYPES = (CarbonTaxParameters, SubsidyParameters, RebateParameters, FeebateParameters)
    policy_type = type(policy)
    if dataclasses.is_dataclass(policy) and policy_type not in (*_BUILTIN_TYPES, PolicyParameters):
        base_field_names = {"rate_schedule", "exemptions", "thresholds", "covered_categories"}
        for f in dataclasses.fields(policy):
            if f.name in base_field_names or f.name in result:
                continue
            value = getattr(policy, f.name)
            if value != f.default:
                result[f.name] = value

    return result


def dict_to_portfolio(data: dict[str, Any]) -> PolicyPortfolio:
    """Convert dictionary to PolicyPortfolio.

    Args:
        data: Dictionary with portfolio data

    Returns:
        PolicyPortfolio instance

    Raises:
        PortfolioValidationError: If data is invalid
    """
    # Validate required fields
    if "name" not in data:
        raise PortfolioValidationError(
            summary="Portfolio validation failed",
            reason="missing required field: name",
            fix="Add 'name' field to portfolio YAML",
            invalid_fields=("name",),
        )

    if "policies" not in data:
        raise PortfolioValidationError(
            summary="Portfolio validation failed",
            reason="missing required field: policies",
            fix="Add 'policies' field to portfolio YAML",
            invalid_fields=("policies",),
        )

    policies_data = data.get("policies", [])
    if not isinstance(policies_data, list):
        raise PortfolioValidationError(
            summary="Portfolio validation failed",
            reason="'policies' must be a list",
            fix="Ensure 'policies' is a YAML list",
            invalid_fields=("policies",),
        )

    policies = []
    for idx, policy_data in enumerate(policies_data):
        if not isinstance(policy_data, dict):
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"policies[{idx}] must be a mapping",
                fix=f"Ensure policies[{idx}] is a YAML mapping",
                invalid_fields=(f"policies[{idx}]",),
            )

        if "policy_type" not in policy_data:
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"policies[{idx}] missing required field: policy_type",
                fix=f"Add 'policy_type' to policies[{idx}]",
                invalid_fields=(f"policies[{idx}].policy_type",),
            )

        if "policy" not in policy_data:
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"policies[{idx}] missing required field: policy",
                fix=f"Add 'policy' to policies[{idx}]",
                invalid_fields=(f"policies[{idx}].policy",),
            )
        if not isinstance(policy_data["policy"], dict):
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"policies[{idx}].policy must be a mapping",
                fix=f"Ensure policies[{idx}].policy is a YAML mapping",
                invalid_fields=(f"policies[{idx}].policy",),
            )

        policy_data_dict = policy_data["policy"]

        # Validate and convert policy_type
        policy_type_str = policy_data["policy_type"]
        if not isinstance(policy_type_str, str):
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"policies[{idx}].policy_type must be a string, got {type(policy_type_str).__name__}",
                fix=f"Ensure policies[{idx}].policy_type is a string",
                invalid_fields=(f"policies[{idx}].policy_type",),
            )
        try:
            from reformlab.templates.schema import get_policy_type

            policy_type = get_policy_type(policy_type_str)
        except Exception:
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"policies[{idx}] has invalid policy_type: {policy_type_str}",
                fix="Use one of: carbon_tax, subsidy, rebate, feebate (or register a custom type)",
                invalid_fields=(f"policies[{idx}].policy_type",),
            ) from None

        policy_params = _dict_to_policy_parameters(policy_data_dict, policy_type, f"policies[{idx}].policy")
        config = PolicyConfig(
            policy_type=policy_type,
            policy=policy_params,
            name=policy_data.get("name", ""),
        )
        policies.append(config)

    return PolicyPortfolio(
        name=data["name"],
        policies=tuple(policies),
        version=data.get("version", "1.0"),
        description=data.get("description", ""),
    )


def _dict_to_policy_parameters(
    data: dict[str, Any],
    policy_type: PolicyType | CustomPolicyType,
    field_path: str,
) -> Any:
    """Convert dictionary to appropriate PolicyParameters subclass.

    Args:
        data: Policy parameters dictionary
        policy_type: Type of policy
        field_path: Field path for error messages

    Returns:
        PolicyParameters instance

    Raises:
        PortfolioValidationError: If data is invalid
    """
    from reformlab.templates.schema import (
        CarbonTaxParameters,
        FeebateParameters,
        RebateParameters,
        SubsidyParameters,
    )

    # Extract rate_schedule
    rate_schedule_data = data.get("rate_schedule", {})
    if not isinstance(rate_schedule_data, dict):
        raise PortfolioValidationError(
            summary="Portfolio validation failed",
            reason=f"{field_path}.rate_schedule must be a mapping",
            fix=f"Ensure {field_path}.rate_schedule is a YAML mapping",
            invalid_fields=(f"{field_path}.rate_schedule",),
        )

    try:
        rate_schedule = {int(k): float(v) for k, v in rate_schedule_data.items()}
    except (ValueError, TypeError) as exc:
        raise PortfolioValidationError(
            summary="Portfolio validation failed",
            reason=f"{field_path}.rate_schedule has invalid year/rate values: {exc}",
            fix=f"Ensure {field_path}.rate_schedule has integer years and numeric rates",
            invalid_fields=(f"{field_path}.rate_schedule",),
        ) from None

    # Build parameters based on policy type
    if policy_type == PolicyType.CARBON_TAX:
        redistribution_data = data.get("redistribution", {})
        if not isinstance(redistribution_data, dict):
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"{field_path}.redistribution must be a mapping",
                fix=f"Ensure {field_path}.redistribution is a YAML mapping",
                invalid_fields=(f"{field_path}.redistribution",),
            )

        redistribution_type = redistribution_data.get("type", "")
        income_weights_data = redistribution_data.get("income_weights", {})
        if not isinstance(income_weights_data, dict):
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"{field_path}.redistribution.income_weights must be a mapping",
                fix=f"Ensure {field_path}.redistribution.income_weights is a YAML mapping",
                invalid_fields=(f"{field_path}.redistribution.income_weights",),
            )

        try:
            income_weights = {k: float(v) for k, v in income_weights_data.items()}
        except (ValueError, TypeError) as exc:
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"{field_path}.redistribution.income_weights has invalid values: {exc}",
                fix=f"Ensure {field_path}.redistribution.income_weights has numeric values",
                invalid_fields=(f"{field_path}.redistribution.income_weights",),
            ) from None

        return CarbonTaxParameters(
            rate_schedule=rate_schedule,
            exemptions=tuple(data.get("exemptions", [])),
            thresholds=tuple(data.get("thresholds", [])),
            covered_categories=tuple(data.get("covered_categories", [])),
            redistribution_type=redistribution_type,
            income_weights=income_weights,
        )

    elif policy_type == PolicyType.SUBSIDY:
        eligible_categories_data = data.get("eligible_categories", [])
        if not isinstance(eligible_categories_data, list):
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"{field_path}.eligible_categories must be a list",
                fix=f"Ensure {field_path}.eligible_categories is a YAML list",
                invalid_fields=(f"{field_path}.eligible_categories",),
            )

        income_caps_data = data.get("income_caps", {})
        if not isinstance(income_caps_data, dict):
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"{field_path}.income_caps must be a mapping",
                fix=f"Ensure {field_path}.income_caps is a YAML mapping",
                invalid_fields=(f"{field_path}.income_caps",),
            )

        try:
            income_caps = {k: float(v) for k, v in income_caps_data.items()}
        except (ValueError, TypeError) as exc:
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"{field_path}.income_caps has invalid values: {exc}",
                fix=f"Ensure {field_path}.income_caps has numeric values",
                invalid_fields=(f"{field_path}.income_caps",),
            ) from None

        return SubsidyParameters(
            rate_schedule=rate_schedule,
            exemptions=tuple(data.get("exemptions", [])),
            thresholds=tuple(data.get("thresholds", [])),
            covered_categories=tuple(data.get("covered_categories", [])),
            eligible_categories=tuple(eligible_categories_data),
            income_caps=income_caps,
        )

    elif policy_type == PolicyType.REBATE:
        rebate_type = data.get("rebate_type", "")
        income_weights_data = data.get("income_weights", {})
        if not isinstance(income_weights_data, dict):
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"{field_path}.income_weights must be a mapping",
                fix=f"Ensure {field_path}.income_weights is a YAML mapping",
                invalid_fields=(f"{field_path}.income_weights",),
            )

        try:
            income_weights = {k: float(v) for k, v in income_weights_data.items()}
        except (ValueError, TypeError) as exc:
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"{field_path}.income_weights has invalid values: {exc}",
                fix=f"Ensure {field_path}.income_weights has numeric values",
                invalid_fields=(f"{field_path}.income_weights",),
            ) from None

        return RebateParameters(
            rate_schedule=rate_schedule,
            exemptions=tuple(data.get("exemptions", [])),
            thresholds=tuple(data.get("thresholds", [])),
            covered_categories=tuple(data.get("covered_categories", [])),
            rebate_type=rebate_type,
            income_weights=income_weights,
        )

    elif policy_type == PolicyType.FEEBATE:
        try:
            pivot_point = float(data["pivot_point"]) if "pivot_point" in data else 0.0
            fee_rate = float(data["fee_rate"]) if "fee_rate" in data else 0.0
            rebate_rate = float(data["rebate_rate"]) if "rebate_rate" in data else 0.0
        except (ValueError, TypeError) as exc:
            raise PortfolioValidationError(
                summary="Portfolio validation failed",
                reason=f"{field_path} has invalid feebate numeric values: {exc}",
                fix=f"Ensure {field_path} pivot_point, fee_rate, and rebate_rate are numeric",
                invalid_fields=(
                    f"{field_path}.pivot_point",
                    f"{field_path}.fee_rate",
                    f"{field_path}.rebate_rate",
                ),
            ) from None

        return FeebateParameters(
            rate_schedule=rate_schedule,
            exemptions=tuple(data.get("exemptions", [])),
            thresholds=tuple(data.get("thresholds", [])),
            covered_categories=tuple(data.get("covered_categories", [])),
            pivot_point=pivot_point,
            fee_rate=fee_rate,
            rebate_rate=rebate_rate,
        )

    else:
        # Custom type — use generic parser via dataclass introspection
        from reformlab.templates.schema import CustomPolicyType

        if isinstance(policy_type, CustomPolicyType):
            return _dict_to_custom_policy_parameters(data, policy_type, rate_schedule, field_path)

        raise PortfolioValidationError(
            summary="Portfolio validation failed",
            reason=f"Unsupported policy_type: {policy_type.value}",
            fix="Use one of: carbon_tax, subsidy, rebate, feebate (or register a custom type)",
            invalid_fields=(f"{field_path}.policy_type",),
        )


def _dict_to_custom_policy_parameters(
    data: dict[str, Any],
    policy_type: CustomPolicyType,
    rate_schedule: dict[int, float],
    field_path: str,
) -> PolicyParameters:
    """Parse a custom PolicyParameters subclass from a dict.

    Uses dataclass field introspection to construct the registered class.
    """
    import dataclasses

    from reformlab.templates.schema import (
        _CUSTOM_PARAMETERS_TO_POLICY_TYPE,
        CustomPolicyType,
    )

    target_class: type[PolicyParameters] | None = None
    for cls, pt in _CUSTOM_PARAMETERS_TO_POLICY_TYPE.items():
        if isinstance(pt, CustomPolicyType) and pt.value == policy_type.value:
            target_class = cls
            break

    if target_class is None:
        raise PortfolioValidationError(
            summary="Portfolio validation failed",
            reason=f"No registered class for custom policy_type: {policy_type.value}",
            fix=(
                f"Register a PolicyParameters subclass for "
                f"'{policy_type.value}' with register_custom_template()"
            ),
            invalid_fields=(f"{field_path}.policy_type",),
        )

    kwargs: dict[str, Any] = {
        "rate_schedule": rate_schedule,
        "exemptions": tuple(data.get("exemptions", [])),
        "thresholds": tuple(data.get("thresholds", [])),
        "covered_categories": tuple(data.get("covered_categories", [])),
    }

    base_field_names = {"rate_schedule", "exemptions", "thresholds", "covered_categories"}
    for f in dataclasses.fields(target_class):
        if f.name in base_field_names:
            continue
        if f.name in data:
            kwargs[f.name] = data[f.name]

    try:
        return target_class(**kwargs)
    except (TypeError, ValueError) as exc:
        raise PortfolioValidationError(
            summary="Portfolio validation failed",
            reason=f"Failed to construct {target_class.__name__}: {exc}",
            fix=f"Check that all fields for '{policy_type.value}' are valid",
            invalid_fields=(field_path,),
        ) from None


def find_overlaps(portfolio: PolicyPortfolio) -> tuple[Overlap, ...]:
    """Return the pairs of policies that apply to the same thing in the same years.

    It is not an error: the simulation adds up what each policy costs or gives. The user
    has to know it, since the same tax entered twice counts twice.
    """
    overlaps: list[Overlap] = []
    for (i, first), (j, second) in combinations(enumerate(portfolio.policies), 2):
        years = tuple(sorted(set(first.policy.rate_schedule) & set(second.policy.rate_schedule)))
        covered = [_categories(first.policy), _categories(second.policy)]
        categories = tuple(sorted(covered[0] & covered[1]))
        same_type = first.policy_type == second.policy_type and not all(covered)
        if not years or not (categories or same_type):
            continue
        names = " and ".join(f"{index + 1} ({config.name})" for index, config in ((i, first), (j, second)))
        subject = ", ".join(category.replace("_", " ") for category in categories)
        in_a_row = len(years) > 1 and years[-1] - years[0] == len(years) - 1
        period = f"{years[0]} to {years[-1]}" if in_a_row else ", ".join(map(str, years))
        what = f"both apply to {subject}" if subject else "are of the same type"
        overlaps.append(
            Overlap(
                policy_indices=(i, j),
                years=years,
                categories=categories,
                description=f"Policies {names} {what} in {period}: their amounts add up.",
            )
        )
    return tuple(overlaps)


def _categories(policy: PolicyParameters) -> set[str]:
    """Return what a policy covers, such as motor fuel."""
    return {*getattr(policy, "covered_categories", ()), *getattr(policy, "eligible_categories", ())}


def dump_portfolio(portfolio: PolicyPortfolio, path: Path | str) -> None:
    """Serialize portfolio to YAML file with canonical formatting.

    Args:
        portfolio: The portfolio to serialize
        path: Output file path
    """
    file_path = Path(path)
    data = portfolio_to_dict(portfolio)

    with open(file_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, default_flow_style=False, sort_keys=True)


def load_portfolio(path: Path | str) -> PolicyPortfolio:
    """Load portfolio from YAML file.

    Args:
        path: Path to YAML file

    Returns:
        PolicyPortfolio instance

    Raises:
        PortfolioSerializationError: If file not found or invalid YAML
        PortfolioValidationError: If data is invalid
    """
    file_path = Path(path)

    if not file_path.exists():
        raise PortfolioSerializationError(
            summary="Portfolio load failed",
            reason=f"file was not found: {file_path}",
            fix="Provide an existing .yaml or .yml portfolio file path",
            file_path=file_path,
        )

    try:
        with open(file_path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except yaml.YAMLError as exc:
        raise PortfolioSerializationError(
            summary="Portfolio load failed",
            reason=f"invalid YAML syntax: {exc}",
            fix="Fix the YAML syntax errors in the portfolio file",
            file_path=file_path,
        ) from None

    if not isinstance(data, dict):
        raise PortfolioValidationError(
            summary="Portfolio load failed",
            reason="portfolio file must contain a YAML mapping (dict)",
            fix="Ensure the file has top-level keys: name, version, policies",
            file_path=file_path,
        )

    return dict_to_portfolio(data)
