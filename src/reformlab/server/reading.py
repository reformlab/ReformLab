# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a run says, in few words and figures: its effects, their range and their limits, for the MCP server.

The figures come from the functions behind the routes, those of the screen. Here they are only put together
and rounded to whole numbers, in million EUR for the country and in EUR for a household. Below 1, one digit
is kept.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from reformlab.governance.manifest import RunManifest
from reformlab.investment import recorded_investment
from reformlab.population.table import PopulationError
from reformlab.server.dependencies import (
    get_population_library,
    get_result_cache,
    get_result_store,
    metadata_of,
    result_of,
)
from reformlab.server.models import IndicatorRequest, IndicatorResponse
from reformlab.server.routes.indicators import compute_effects, compute_sensitivity, read_investment
from reformlab.templates.carbon_tax.current_law import COMPARISON_POINT
from reformlab.text import Refusal, Text

Answer = dict[str, Any]
DECILE = "decile"
EVERYONE = "all"
# Assumptions of a run that say how it is computed. The other ones say what it leaves out
_HOW_IT_IS_COMPUTED = {
    "emission_factors",
    "emission_factors_source",
    "household_weights",
    "income_concept",
    "tenths",
}


@dataclass(frozen=True)
class Reading:
    """What the server says of a run. ``rows`` has one row for each year and group of households."""

    id: str
    about: Answer
    rows: list[Answer]
    variants: list[Answer]  # one row for each year and value of the inputs, none without a range
    limits: list[str]


def read(run_id: str, group_by: str) -> Reading:
    """Ask for the effects of a run and their range, as the screen does."""
    cache, store, library = get_result_cache(), get_result_store(), get_population_library()
    metadata = metadata_of(run_id, store)
    effects = compute_effects(IndicatorRequest(run_id=run_id), cache, store, library)
    rows = [{"group": str(row.pop(DECILE) or EVERYONE)} | row for row in _rows(effects)]
    if group_by != DECILE:
        asked = compute_effects(IndicatorRequest(run_id=run_id, group_by=group_by), cache, store, library)
        rows = [row for row in rows if row["group"] == EVERYONE]
        rows += [{"group": str(row.pop(group_by))} | row for row in _rows(asked)]
    variants: list[Answer] = []
    try:
        variants = _rows(compute_sensitivity(IndicatorRequest(run_id=run_id), cache, store, library))
        limits = [
            "The range is the lowest and the highest result when one documented input changes at a time. "
            "It is not a confidence interval."
        ]
        limits += [] if group_by == DECILE else ["Groups other than tenths have no range."]
    except Refusal as exc:
        limits = [f"The figures have no range. {exc.why}."]
    for row in rows if variants else ():
        columns = {"revenue": "revenue", "budget": "budget"}
        if row["group"] == EVERYONE or group_by == DECILE:
            columns["mean_effect"] = f"mean_effect_d{row['group'].replace(EVERYONE, '0')}"
        for name, column in columns.items():
            ends = [variant[column] for variant in variants if variant["year"] == row["year"]]
            row |= {f"{name}_lowest": min(ends), f"{name}_highest": max(ends)}
    told = effects.metadata
    about = {
        "run_id": run_id,
        "title": metadata.portfolio_name or metadata.template_name,
        "population": metadata.population_id,
        "years": [metadata.start_year, metadata.end_year],
        "policies": metadata.policies,
        **{key: told[key] for key in ("compared_with", "current_law_rate", "investment_decisions")},
    }
    limits += _limits(result_of(run_id, cache, store).manifest, recipe_of(metadata.population_id))
    return Reading(run_id, about, rows, variants, limits)


def _limits(manifest: RunManifest, recipe: Answer) -> list[str]:
    """Say what the figures leave out, from the record of the run and the checks of its population."""
    limits = [
        entry["value"]
        for entry in manifest.assumptions
        if entry["source"] == "computation" and entry["key"] not in _HOW_IT_IS_COMPUTED
    ]
    compared = next(entry["value"] for entry in manifest.assumptions if entry["key"] == COMPARISON_POINT)
    parts = [compared, *compared.values()]
    limits += [part["assumption"] for part in parts if isinstance(part, Mapping) and "assumption" in part]
    if bought := recorded_investment(manifest.assumptions):
        limits.append(
            "The range of the shares of cars and homes is not that of the effect of the policies: the same "
            "inputs also change these shares with the law in force."
        )
        limits += bought["assumptions"]
    limits += manifest.warnings
    for check in recipe.get("checks", []):
        if not check["passed"]:
            gap = f"{check['obtained'] / check['published'] - 1:+.0%}"
            limits.append(f"{english(check['name'])}: {gap} from the published figure.")
    return [english(limit) for limit in limits]


def recipe_of(population_id: str | None) -> Answer:
    try:
        return get_population_library().find(population_id or "").recipe
    except PopulationError:  # deleted since the run
        return {}


def _rows(response: IndicatorResponse) -> list[Answer]:
    return [dict(zip(response.data, row, strict=True)) for row in zip(*response.data.values(), strict=True)]


def shown(row: Answer) -> Answer:
    """Return the figures of a row, rounded."""
    income = row["mean_income"]
    return {
        "households": row["households"],
        "mean_income": _rounded(income),
        "revenue": _figure(row, "revenue", 1e6),
        "budget": _figure(row, "budget", 1e6),
        "mean_effect": _figure(row, "mean_effect"),
        "effect_pct_of_income": round(100 * row["mean_effect"] / row["mean_income"], 2)
        if row["mean_income"]
        else None,
        "winners_pct": round(100 * row["winners"] / row["households"]),
        "losers_pct": round(100 * row["losers"] / row["households"]),
    }


def _figure(row: Answer, name: str, unit: float = 1) -> Any:
    """Return [result, lowest, highest], or the result alone when it has no range."""
    keys = (name, f"{name}_lowest", f"{name}_highest")
    values = [_rounded(row[key] / unit) for key in keys if row.get(key) is not None]
    return values if len(values) == len(keys) else values[0] if values else None


def _rounded(value: float) -> float:
    return round(value) if abs(value) >= 1 else float(f"{value:.1g}") or 0


def causes_of_range(run: Reading) -> Answer:
    """Name the inputs that changed, and those behind each end of the range in the last year."""
    rows = [row for row in run.variants if row["year"] == run.about["years"][1]]
    if not rows:
        return {}
    causes: Answer = {"inputs_changed": [[row["label"], row["source"]] for row in rows]}
    for name, column in {"budget": "budget", "mean_effect": "mean_effect_d0"}.items():
        ordered = sorted(rows, key=lambda row: row[column])
        causes[name] = {"lowest_with": ordered[0]["label"], "highest_with": ordered[-1]["label"]}
    return causes


def equipment(run_id: str, year: int) -> Answer:
    """Return the cars and heating systems of households on 1 January, in %."""
    response = read_investment(IndicatorRequest(run_id=run_id), get_result_cache(), get_result_store())
    return {
        row["equipment"]: {
            "with_policies": [round(row[key], 1) for key in ("policies", "lowest", "highest")],
            "with_current_law": round(row["current_law"], 1),
        }
        for row in _rows(response)
        if row["year"] == year
    }


def english(value: Any) -> Any:
    """Keep the English of what is written in both languages: the assistant answers in the user's own."""
    if isinstance(value, Text):
        return value.en
    if isinstance(value, BaseModel):
        return english(value.model_dump(exclude_none=True))
    if isinstance(value, Mapping):
        both = value.keys() == {"en", "fr"}
        return value["en"] if both else {str(key): english(one) for key, one in value.items()}
    return [english(one) for one in value] if isinstance(value, list | tuple) else value
