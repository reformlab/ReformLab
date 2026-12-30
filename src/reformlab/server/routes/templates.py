# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy templates shipped with ReformLab, and policies started from an empty form."""

from __future__ import annotations

import logging
from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, HTTPException

from reformlab.server.models import (
    BlankPolicyResponse,
    CreateBlankPolicyRequest,
    TemplateDetailResponse,
    TemplateListItem,
)
from reformlab.server.routes.categories import CATEGORIES
from reformlab.templates import packs
from reformlab.templates.exceptions import PolicyError, TemplateError

logger = logging.getLogger(__name__)

router = APIRouter()

# A subsidy, a rebate or a feebate can apply to several categories: the screen groups them apart.
TYPE_TO_CATEGORY = {
    "carbon_tax": "carbon_emissions",
    "vehicle_malus": "vehicle_emissions",
    "energy_poverty_aid": "income",
}

# Types that a run really simulates. The others can be described and saved, but no
# computation applies them to households yet.
LIVE_READY_TYPES = {"carbon_tax"}
NOT_SIMULATED = "Not simulated yet: only the carbon tax is computed on households"

# Groups of parameters that an empty form starts with.
_PARAMETER_GROUPS = {
    "tax": ["Mechanism", "Eligibility", "Schedule", "Redistribution"],
    "subsidy": ["Mechanism", "Eligibility", "Schedule"],
    "transfer": ["Mechanism", "Eligibility", "Schedule"],
}


def _describe(name: str) -> TemplateDetailResponse | None:
    """Describe a shipped template, or return None if it does not exist or cannot be read."""
    try:
        template = packs.find_template(name)
    except (TemplateError, PolicyError):
        logger.warning("Failed to load shipped template '%s', skipping", name)
        return None
    if template is None:
        return None
    policy = asdict(template.policy)
    type_ = template.policy_type.value if template.policy_type else ""
    simulated = type_ in LIVE_READY_TYPES
    return TemplateDetailResponse(
        id=name,
        name=template.name,
        type=type_,
        parameter_count=len(policy),
        description=template.description,
        parameter_groups=list(policy),
        runtime_availability="live_ready" if simulated else "live_unavailable",
        availability_reason=None if simulated else NOT_SIMULATED,
        category_id=TYPE_TO_CATEGORY.get(type_),
        default_policy=policy,
    )


@router.get("", response_model=dict[str, list[TemplateListItem]])
async def list_templates() -> dict[str, list[TemplateDetailResponse]]:
    """List the templates, by type then by name."""
    described = (_describe(name) for name in packs.list_templates())
    return {"templates": sorted(filter(None, described), key=lambda item: (item.type, item.id))}


@router.get("/{name}", response_model=TemplateDetailResponse)
async def get_template(name: str) -> TemplateDetailResponse:
    """Return a template with its parameters."""
    template = _describe(name)
    if template is None:
        raise HTTPException(
            status_code=404,
            detail={
                "what": f"Template '{name}' not found",
                "why": f"No template named '{name}' is shipped with ReformLab",
                "fix": "Check the template name",
            },
        )
    return template


@router.post("/from-scratch", response_model=BlankPolicyResponse, status_code=201)
async def create_blank_policy(body: CreateBlankPolicyRequest) -> BlankPolicyResponse:
    """Return an empty policy of a type, on a category."""

    def refused(what: str, why: str, fix: str) -> HTTPException:
        return HTTPException(status_code=400, detail={"what": what, "why": why, "fix": fix})

    if body.policy_type not in _PARAMETER_GROUPS:
        raise refused(
            f"Invalid policy type '{body.policy_type}'",
            f"Policy type must be one of: {', '.join(sorted(_PARAMETER_GROUPS))}",
            "Select a valid policy type",
        )
    category = next((item for item in CATEGORIES if item.id == body.category_id), None)
    if category is None:
        raise refused(
            f"Category '{body.category_id}' not found",
            f"Category must be one of: {', '.join(sorted(item.id for item in CATEGORIES))}",
            "Select a valid category",
        )
    if body.policy_type not in category.compatible_types:
        raise refused(
            f"Category '{category.id}' is not compatible with '{body.policy_type}'",
            f"Category only supports: {', '.join(category.compatible_types)}",
            "Select a compatible category or change policy type",
        )

    parameters: dict[str, Any] = {"rate": 0, "unit": "EUR", "threshold": 0, "ceiling": None}
    if body.policy_type == "tax":
        parameters |= {"divisible": True, "recipients": "all"}
    return BlankPolicyResponse(
        name=f"{body.policy_type.capitalize()} — {category.label}",
        policy_type=body.policy_type,
        category_id=category.id,
        parameters=parameters,
        parameter_groups=_PARAMETER_GROUPS[body.policy_type],
        rate_schedule={},
    )
