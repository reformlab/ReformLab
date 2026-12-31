# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Families that a user describes: what they receive and pay, before and after a change of the law."""

from __future__ import annotations

import pyarrow as pa
import pyarrow.compute as pc
from fastapi import APIRouter, Depends

from reformlab.computation.example_family_notes import (
    LIMITS,
    not_compared,
    ranges_of_disability_aid,
    remarks,
)
from reformlab.computation.openfisca_api_adapter import OpenFiscaApiAdapter
from reformlab.server.dependencies import get_openfisca
from reformlab.server.models import (
    FamiliesForm,
    FamiliesRequest,
    FamiliesResponse,
    FamilyLine,
    ParameterItem,
)
from reformlab.templates.benefits import LINES, MONTH, benefit_parameters, monthly_minimum_wage

router = APIRouter()


@router.get("", response_model=FamiliesForm)
def families_form() -> FamiliesForm:
    """Say what is computed for a family, what can be changed in the law, and what the figures are worth."""
    return FamiliesForm(
        month=MONTH,
        minimum_wage=monthly_minimum_wage(),
        lines={name: FamilyLine.model_validate(line) for name, line in LINES.items()},
        parameters=[ParameterItem.model_validate(one) for one in benefit_parameters().values()],
        limits=[*LIMITS],
    )


@router.post("", response_model=FamiliesResponse)
def compute_families(
    body: FamiliesRequest, adapter: OpenFiscaApiAdapter = Depends(get_openfisca)
) -> FamiliesResponse:
    """Compute one to four families, and a curve if something varies. Nothing is saved."""
    described, curve = adapter.example_families(body.families, body.changes, body.vary)
    return FamiliesResponse(
        month=MONTH,
        described=_to_the_cent(described),
        curve=None if curve is None else _to_the_cent(curve),
        not_compared=[not_compared(family) for family in body.families],
        remarks=[*remarks(body.families, body.changes), *ranges_of_disability_aid(described, curve)],
        computed_by=adapter.version(),
    )


def _to_the_cent(table: pa.Table) -> dict[str, list[float | None]]:
    """Leave out the AAH with the other reading of the law: a remark says it in words."""
    names = [name for name in table.column_names if not name.startswith("disability_aid_lowest")]
    return {name: pc.round(table[name], 2).to_pylist() for name in names}
