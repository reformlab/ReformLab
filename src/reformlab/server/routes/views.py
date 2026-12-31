# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The table behind each chart of a run. See ``indicators/views.py`` for what each view holds."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pyarrow.compute as pc
from fastapi import APIRouter, Depends

from reformlab.server.dependencies import (
    ResultCache,
    get_population_library,
    get_result_cache,
    get_result_store,
    metadata_of,
    result_of,
)
from reformlab.server.models import IndicatorResponse, ViewRequest
from reformlab.text import Refusal, Text, Written, said

if TYPE_CHECKING:
    from reformlab.interfaces.result import SimulationResult
    from reformlab.population.library import PopulationLibrary
    from reformlab.server.result_store import ResultMetadata, ResultStore

router = APIRouter()


@router.post("", response_model=IndicatorResponse)
def show_view(
    body: ViewRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
    library: PopulationLibrary = Depends(get_population_library),
) -> IndicatorResponse:
    """Give one flat table: a line per bar, box or point, with the groups and the figures to draw."""
    metadata = metadata_of(body.run_id, store)
    result = result_of(body.run_id, cache, store)
    try:
        view = result.view(body.view, body.by, body.year, body.bands, metadata.policies)
    except ValueError as exc:
        raise Refusal(
            Text("This view cannot be drawn", "Cette vue ne peut pas être tracée"),
            said(exc),
            Text(
                "Choose another view or another year, or a run with one row per household",
                "Choisissez une autre vue ou une autre année, ou une simulation avec une ligne par ménage",
            ),
        ) from exc
    return IndicatorResponse(
        indicator_type=body.view,
        data=view.table.to_pydict(),
        metadata={
            **about_run(result, metadata, library),
            **view.about,
            **({"things": _things(result)} if body.view == "owned" else {}),
            "by": body.by,
        },
        warnings=not_by(metadata, library, body.by),
    )


def _things(result: SimulationResult) -> dict[str, Written]:
    """Return the name of each thing that the decisions of a run follow, such as electric cars."""
    from reformlab.investment import names_of_things, read_decision, recorded_investment

    recorded = recorded_investment(result.manifest.assumptions) or {"decisions": []}
    return names_of_things([read_decision(written) for written in recorded["decisions"]])


def recipe_of(metadata: ResultMetadata, library: PopulationLibrary) -> dict[str, Any]:
    """Return the recipe of the population of a run. Deleted since, it is empty: the figures still hold."""
    from reformlab.population.table import PopulationError

    try:
        return library.find(metadata.population_id or "").recipe
    except PopulationError:
        return {}


def not_by(metadata: ResultMetadata, library: PopulationLibrary, columns: list[str]) -> list[Text]:
    """Warn when tax incomes decide who has an aid, and these columns say nothing about them."""
    if "energy_voucher" not in checked_types(metadata):
        return []
    if not {*columns} & {*recipe_of(metadata, library).get("energy_voucher", {}).get("not_by", [])}:
        return []
    return [
        Text(
            "Aid that depends on tax incomes, such as the energy voucher: do not conclude on who is entitled "
            "to it in these groups. No table that made this population gives their tax incomes.",
            "Aide qui dépend des revenus fiscaux, comme le chèque énergie : ne concluez pas sur ceux qui y "
            "ont droit dans ces groupes. Aucun des tableaux qui ont fait cette population ne donne leurs "
            "revenus fiscaux.",
        )
    ]


def checked_types(metadata: ResultMetadata) -> set[str]:
    """Return the types of policy whose checks concern a run.

    Those of the energy voucher also concern a targeted aid that depends on tax incomes.
    """
    from reformlab.templates.policy_format import policy_from_dict

    types = {policy["policy_type"] for policy in metadata.policies}
    policies = [policy_from_dict(one["parameters"], one["policy_type"]) for one in metadata.policies]
    return types | ({"energy_voucher"} if any(policy.reads("tax_incomes") for policy in policies) else set())


def about_run(
    result: SimulationResult, metadata: ResultMetadata, library: PopulationLibrary
) -> dict[str, Any]:
    """Say what the figures of a run count, what they are compared with, and how they can be grouped."""
    from reformlab.data.weights import tenths_by, unit_of
    from reformlab.indicators import group_columns
    from reformlab.investment import recorded_investment
    from reformlab.orchestrator.panel import PanelOutput, meaning
    from reformlab.templates.current_law import comparison_point, current_law_rate
    from reformlab.templates.household_policies import POLICIES, types_asked
    from reformlab.templates.purchase_aid import AID_RECEIVED, WHO_PAYS

    assert result.kept is not None
    recipe = recipe_of(metadata, library)
    table = result.kept.table if isinstance(result.kept, PanelOutput) else result.kept
    columns = table.column_names
    if "households" in columns:
        weighted = not table["households"].equals(table["rows"].cast("double"))
    else:
        weighted = (
            "household_weight" in columns and pc.any(pc.not_equal(table["household_weight"], 1)).as_py()
        )
    assumptions = result.manifest.assumptions
    types = sorted({policy["policy_type"] for policy in metadata.policies})
    asked = types_asked(metadata.policies)
    kinds = [POLICIES[type_] for type_ in types]
    return {
        "population_name": metadata.population_name or metadata.population_id,
        "population_years": recipe.get("years") or [],
        # Few rows are then enough to stand for a group
        "averages": bool(recipe.get("averages")),
        # Without weights, revenue covers the rows of the file, not a country
        "weighted": bool(weighted),
        "unit": unit_of(columns),
        "tenths_by": tenths_by(columns),
        "group_columns": [
            {"name": name, "meaning": meaning(name), "labels": recipe.get("values", {}).get(name, {})}
            for name in group_columns(table.schema)
        ],
        "keep": "groups" if result.panel_output is None else "households",
        "policy_types": types,
        "policy_names": [kind.name for kind in kinds],
        "law_names": [law.name for type_ in sorted(asked) if (law := POLICIES[type_].law)],
        "compared_with": comparison_point(assumptions),
        "current_law_rate": current_law_rate(assumptions),
        "investment_decisions": recorded_investment(assumptions) is not None,
        # Those whose aid households receive, and the tax on what they buy: the view "aid" says who
        "aid_paid_by": {
            payer: WHO_PAYS[payer] for payer, names in AID_RECEIVED.items() if names[0] in columns
        },
    }
