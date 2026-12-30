# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy templates shipped with ReformLab."""

from __future__ import annotations

import logging
from dataclasses import asdict

from fastapi import APIRouter, HTTPException

from reformlab.server.models import TemplateItem
from reformlab.templates import packs
from reformlab.templates.exceptions import PolicyError, TemplateError

logger = logging.getLogger(__name__)

router = APIRouter()

# Types that a run really simulates. The others can be described and saved, but no
# computation applies them to households yet.
LIVE_READY_TYPES = {"carbon_tax", "tax_benefit"}
NOT_SIMULATED = "Not simulated yet: only carbon taxes and reforms of the income tax are computed"


def _describe(name: str) -> TemplateItem | None:
    """Describe a shipped template, or return None if it does not exist or cannot be read."""
    try:
        template = packs.find_template(name)
    except (TemplateError, PolicyError):
        logger.warning("Failed to load shipped template '%s', skipping", name)
        return None
    if template is None:
        return None
    type_ = template.policy.policy_type
    simulated = type_ in LIVE_READY_TYPES
    return TemplateItem(
        id=name,
        name=template.name,
        type=type_,
        description=template.description,
        runtime_availability="live_ready" if simulated else "live_unavailable",
        availability_reason=None if simulated else NOT_SIMULATED,
        default_policy=asdict(template.policy),
    )


@router.get("", response_model=dict[str, list[TemplateItem]])
async def list_templates() -> dict[str, list[TemplateItem]]:
    """List the templates with their parameters, by type then by name."""
    described = (_describe(name) for name in packs.list_templates())
    return {"templates": sorted(filter(None, described), key=lambda item: (item.type, item.id))}


@router.get("/{name}", response_model=TemplateItem)
async def get_template(name: str) -> TemplateItem:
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
