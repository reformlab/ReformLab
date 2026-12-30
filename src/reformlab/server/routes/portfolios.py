# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy sets saved by the user: list, read, save, delete."""

from __future__ import annotations

import logging
from collections.abc import Iterable

from fastapi import APIRouter

from reformlab.server.dependencies import get_policy_sets
from reformlab.server.models import (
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
from reformlab.text import Refusal, Text, Written

logger = logging.getLogger(__name__)

router = APIRouter()  # {name:path}: a name can have a slash, as in "100 EUR/t"


def build_policy_set(
    name: Written, description: Written, policies: list[PortfolioPolicyRequest]
) -> PolicyPortfolio:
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


def policy_items(policies: Iterable[PolicyConfig]) -> list[PortfolioPolicyItem]:
    """Describe policies for the browser."""
    items = []
    for config in policies:
        parameters = policy_to_dict(config.policy)
        rate_schedule = parameters.pop("rate_schedule")
        items.append(
            PortfolioPolicyItem(
                name=config.name,
                policy_type=config.policy.policy_type,
                rate_schedule=rate_schedule,
                parameters={key: value for key, value in parameters.items() if value not in ([], {})},
            )
        )
    return items


def _detail(name: str) -> PortfolioDetailResponse:
    """Describe a saved policy set, for the browser."""
    store = get_policy_sets()
    policy_set = store.get(name)
    return PortfolioDetailResponse(
        name=name,
        description=policy_set.description,
        version_id=store.latest_version(name),
        policies=policy_items(policy_set.policies),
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


@router.get("/{name:path}", response_model=PortfolioDetailResponse)
async def get_portfolio(name: str) -> PortfolioDetailResponse:
    """Return a policy set with all its policies."""
    return _detail(name)


@router.post("", response_model=dict[str, str], status_code=201)
async def create_portfolio(body: CreatePortfolioRequest) -> dict[str, str]:
    """Save a new policy set."""
    store = get_policy_sets()
    if not store.is_free(body.name):
        raise Refusal(
            Text(f"The name '{body.name}' is taken", f"Le nom « {body.name} » est déjà pris"),
            Text(
                "Other policies are saved under this name",
                "D'autres politiques sont enregistrées sous ce nom",
            ),
            Text(
                f"Choose another name, for example '{body.name} 2'",
                f"Choisissez un autre nom, par exemple « {body.name} 2 »",
            ),
            status_code=409,
        )
    version_id = store.save(build_policy_set(body.name, body.description, body.policies), body.name)
    logger.info("event=policy_set_created name=%s version_id=%s", body.name, version_id)
    return {"version_id": version_id}


@router.put("/{name:path}", response_model=PortfolioDetailResponse)
async def update_portfolio(name: str, body: UpdatePortfolioRequest) -> PortfolioDetailResponse:
    """Replace the policies of a saved set."""
    store = get_policy_sets()
    description = store.get(name).description if body.description is None else body.description
    policy_set = build_policy_set(name, description, body.policies)
    version_id = store.save(policy_set, name)
    logger.info("event=policy_set_updated name=%s version_id=%s", name, version_id)
    return _detail(name)


@router.delete("/{name:path}", status_code=204)
async def delete_portfolio(name: str) -> None:
    """Delete a policy set."""
    get_policy_sets().delete(name)
    logger.info("event=policy_set_deleted name=%s", name)
