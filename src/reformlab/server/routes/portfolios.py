# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy sets saved by the user: list, read, save, rename by copy, delete."""

from __future__ import annotations

import logging
import re
from typing import Any

from fastapi import APIRouter, HTTPException

from reformlab.server.dependencies import get_policy_sets
from reformlab.server.models import (
    ClonePortfolioRequest,
    CreatePortfolioRequest,
    PolicyOverlap,
    PortfolioDetailResponse,
    PortfolioListItem,
    PortfolioPolicyItem,
    PortfolioPolicyRequest,
    UpdatePortfolioRequest,
    ValidatePortfolioRequest,
    ValidatePortfolioResponse,
)
from reformlab.templates.exceptions import PolicyError
from reformlab.templates.policy_format import policy_from_dict, policy_to_dict
from reformlab.templates.portfolios import PolicyPortfolio, find_overlaps
from reformlab.templates.schema import PolicyConfig

logger = logging.getLogger(__name__)

router = APIRouter()

_NAME = re.compile(r"[a-z0-9]([a-z0-9-]{0,62}[a-z0-9])?")
_RESERVED_NAMES = ("validate", "clone")  # words of the addresses below
_SCREEN_FIELDS = ("category_id", "parameter_groups", "editable_parameter_groups")


def _check_new_name(name: str) -> None:
    """Refuse a name that is not a short slug, or that another policy set has."""
    if name in _RESERVED_NAMES or not _NAME.fullmatch(name):
        raise HTTPException(
            status_code=422,
            detail={
                "what": f"'{name}' cannot be the name of a policy set",
                "why": "This word is reserved, or the name is not short and in lowercase",
                "fix": "Use lowercase letters, digits and hyphens, 64 characters at most",
            },
        )
    if not get_policy_sets().is_free(name):
        raise HTTPException(
            status_code=409,
            detail={
                "what": f"The name '{name}' is taken",
                "why": "Another policy set is saved under this name",
                "fix": f"Choose a different name, e.g. '{name}-2'",
            },
        )


def build_policy_set(name: str, description: str, policies: list[PortfolioPolicyRequest]) -> PolicyPortfolio:
    """Build the policy set described by the browser."""
    configs = []
    for index, request in enumerate(policies):
        policy = policy_from_dict(
            {
                **request.extra_params,
                "rate_schedule": request.rate_schedule,
                "exemptions": request.exemptions,
                "thresholds": request.thresholds,
                "covered_categories": request.covered_categories,
            },
            request.policy_type,
            f"policies[{index}].policy",
        )
        configs.append(PolicyConfig(policy=policy, name=request.name))
    return PolicyPortfolio(name=name, description=description, policies=tuple(configs))


def _screen_details(policies: list[PortfolioPolicyRequest]) -> dict[str, Any]:
    """Return what only the screen uses for each policy, such as its groups of parameters."""
    entries = []
    for policy in policies:
        details = {field: value for field in _SCREEN_FIELDS if (value := getattr(policy, field))}
        if details:
            entries.append({"name": policy.name, **details})
    return {"policies": entries} if entries else {}


def _detail(name: str) -> PortfolioDetailResponse:
    """Describe a saved policy set, for the browser."""
    store = get_policy_sets()
    policy_set = store.get(name)
    screen = {entry.get("name"): entry for entry in store.screen(name).get("policies", [])}
    items = []
    for config in policy_set.policies:
        parameters = policy_to_dict(config.policy)
        rate_schedule = parameters.pop("rate_schedule")
        details = screen.get(config.name, {})
        items.append(
            PortfolioPolicyItem(
                name=config.name,
                policy_type=config.policy.policy_type,
                rate_schedule=rate_schedule,
                parameters={key: value for key, value in parameters.items() if value not in ([], {})},
                **{field: details[field] for field in _SCREEN_FIELDS if field in details},
            )
        )
    return PortfolioDetailResponse(
        name=name,
        description=policy_set.description,
        version_id=store.latest_version(name),
        policies=items,
        policy_count=policy_set.policy_count,
    )


@router.post("/validate", response_model=ValidatePortfolioResponse)
async def validate_portfolio(body: ValidatePortfolioRequest) -> ValidatePortfolioResponse:
    """Check a set of policies without saving it, and list those that add up."""
    policy_set = build_policy_set("unsaved", "", body.policies)
    return ValidatePortfolioResponse(
        overlaps=[PolicyOverlap.model_validate(overlap) for overlap in find_overlaps(policy_set)]
    )


@router.get("", response_model=list[PortfolioListItem])
async def list_portfolios() -> list[PortfolioListItem]:
    """List the saved policy sets. One whose file cannot be read is left out, with a line in the log."""
    store = get_policy_sets()
    items = []
    for name in store.names():
        try:
            policy_set = store.get(name)
        except PolicyError as exc:
            logger.warning("event=policy_set_unreadable name=%s error=%s", name, exc)
            continue
        items.append(
            PortfolioListItem(
                name=name,
                description=policy_set.description,
                version_id=store.latest_version(name),
                policy_count=policy_set.policy_count,
            )
        )
    return items


@router.get("/{name}", response_model=PortfolioDetailResponse)
async def get_portfolio(name: str) -> PortfolioDetailResponse:
    """Return a policy set with all its policies."""
    return _detail(name)


@router.post("", response_model=dict[str, str], status_code=201)
async def create_portfolio(body: CreatePortfolioRequest) -> dict[str, str]:
    """Save a new policy set."""
    _check_new_name(body.name)
    policy_set = build_policy_set(body.name, body.description, body.policies)
    version_id = get_policy_sets().save(policy_set, body.name, _screen_details(body.policies))
    logger.info("event=policy_set_created name=%s version_id=%s", body.name, version_id)
    return {"version_id": version_id}


@router.put("/{name}", response_model=PortfolioDetailResponse)
async def update_portfolio(name: str, body: UpdatePortfolioRequest) -> PortfolioDetailResponse:
    """Replace the policies of a saved set."""
    store = get_policy_sets()
    description = store.get(name).description if body.description is None else body.description
    policy_set = build_policy_set(name, description, body.policies)
    version_id = store.save(policy_set, name, _screen_details(body.policies))
    logger.info("event=policy_set_updated name=%s version_id=%s", name, version_id)
    return _detail(name)


@router.delete("/{name}", status_code=204)
async def delete_portfolio(name: str) -> None:
    """Delete a policy set."""
    get_policy_sets().delete(name)
    logger.info("event=policy_set_deleted name=%s", name)


@router.post("/{name}/clone", response_model=PortfolioDetailResponse, status_code=201)
async def clone_portfolio(name: str, body: ClonePortfolioRequest) -> PortfolioDetailResponse:
    """Save a copy of a policy set under another name."""
    store = get_policy_sets()
    source = store.get(name)
    _check_new_name(body.new_name)
    copy = PolicyPortfolio(name=body.new_name, description=source.description, policies=source.policies)
    version_id = store.save(copy, body.new_name, store.screen(name))
    logger.info("event=policy_set_copied source=%s target=%s version_id=%s", name, body.new_name, version_id)
    return _detail(body.new_name)
