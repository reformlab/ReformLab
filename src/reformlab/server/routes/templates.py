# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy templates shipped with ReformLab."""

from __future__ import annotations

import logging
from dataclasses import asdict

from fastapi import APIRouter

from reformlab.server.models import ParameterItem, TemplateItem
from reformlab.templates import packs
from reformlab.templates.exceptions import PolicyError, TemplateError
from reformlab.templates.household_policies import POLICIES
from reformlab.text import Refusal, Text

logger = logging.getLogger(__name__)

router = APIRouter()


def _describe(name: str) -> TemplateItem | None:
    """Describe a shipped template, or return None if it does not exist or cannot be read."""
    try:
        template = packs.find_template(name)
    except (TemplateError, PolicyError):
        logger.warning("Failed to load shipped template '%s', skipping", name)
        return None
    if template is None:
        return None
    kind = POLICIES[template.policy.policy_type]
    return TemplateItem(
        id=name,
        name=template.name,
        type=template.policy.policy_type,
        type_name=kind.name,
        law_name=kind.law.name if kind.law else None,
        description=template.description,
        default_policy=asdict(template.policy),
        parameters=[ParameterItem.model_validate(one) for one in template.policy.can_change],
        start_year=template.year_schedule.start_year,
        end_year=template.year_schedule.end_year,
    )


@router.get("", response_model=dict[str, list[TemplateItem]])
async def list_templates() -> dict[str, list[TemplateItem]]:
    """List the templates by type then by name, with their values and what a user can change in them."""
    described = (_describe(name) for name in packs.list_templates())
    return {"templates": sorted(filter(None, described), key=lambda item: (item.type, item.id))}


@router.get("/{name}", response_model=TemplateItem)
async def get_template(name: str) -> TemplateItem:
    """Return a template with its values and what a user can change in it."""
    template = _describe(name)
    if template is None:
        raise Refusal(
            Text(f"There is no template '{name}'", f"Il n'y a pas de modèle « {name} »"),
            Text("ReformLab does not have this one", "ReformLab n'a pas celui-ci"),
            Text("Take one from the catalogue", "Prenez-en un dans le catalogue"),
            status_code=404,
        )
    return template
