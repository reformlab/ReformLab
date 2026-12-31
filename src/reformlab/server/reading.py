# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a run says, in few words and figures: its effects, their range and their limits, for the MCP server.

The figures come from the functions behind the routes, those of the screen. Here they are only put together
and rounded, in million EUR for the country and in EUR for a household: to whole numbers, and below 100 to
three digits.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import floor, log10
from typing import Any

from pydantic import BaseModel

from reformlab.governance.manifest import RunManifest
from reformlab.investment import assumptions_of, read_decision, recorded_investment
from reformlab.population.table import PopulationError
from reformlab.server.dependencies import (
    get_population_library,
    get_result_cache,
    get_result_store,
    metadata_of,
    result_of,
)
from reformlab.server.models import EffectsRequest, IndicatorRequest, IndicatorResponse, ViewRequest
from reformlab.server.routes.indicators import (
    compute_effects,
    compute_sensitivity,
    read_choices,
    read_investment,
)
from reformlab.server.routes.views import checked_types, show_view
from reformlab.templates.current_law import COMPARISON_POINT
from reformlab.templates.sensitivity import CENTRAL
from reformlab.text import Refusal, Text

Answer = dict[str, Any]
DECILE = "decile"
EVERYONE = "all"
# The columns of ``Reading.rows`` that are amounts, with the ends of their ranges
AID = ("aid_cost", "aid_windfall", "aid_withdrawn", "purchase_tax")
_COUNTRY = ("revenue", "spending", "budget", *AID)  # not for one household
_AMOUNTS = ("mean_income", "mean_effect", "mean_gain", "mean_loss", *_COUNTRY)
# Sentences of a run that say how it is computed. The other ones say what it leaves out
_HOW_IT_IS_COMPUTED = {"emission_factors_source", "household_weights", "income_concept", "tenths"}


def in_eur(column: str) -> bool:
    """Say whether a column of ``Reading.rows`` is an amount: the others count households, or name the row."""
    name = column.removesuffix("_lowest").removesuffix("_highest")
    return name in _AMOUNTS or name.startswith(("paid_", "moved_"))


@dataclass(frozen=True)
class Reading:
    """What the server says of a run. ``rows`` has one row for each year and group.

    ``about["unit"]`` is what the population counts, "households" or "tax_households".
    """

    id: str
    about: Answer
    rows: list[Answer]
    variants: list[Answer]  # one row for each year and value of the inputs, none without a range
    limits: list[str]
    payments: Mapping[str, str]  # what each policy pays to households: its column, and its name
    counts: Mapping[str, str]  # who a targeted aid concerns, in the same way
    moved: Mapping[str, str]  # what new choices change in the law that no policy replaces, in the same way

    def shown(self, year: int) -> tuple[Answer, dict[str, Answer]]:
        """Return the rounded figures of a year: those of the whole country, then those of each group."""
        rows = {row["group"]: row for row in self.rows if row["year"] == year}
        figures = {group: self._figures(row) for group, row in rows.items()}
        whole = rows[EVERYONE]
        money: Answer = {name: _figure(whole, name, 1e6) for name in _COUNTRY if name in whole}
        if self.payments:
            each = {name: _figure(whole, column, 1e6) for column, name in self.payments.items()}
            money["spending_by_policy"] = each
        if self.moved:
            money["budget_by_new_choices"] = {
                name: _figure(whole, column, 1e6) for column, name in self.moved.items()
            }
        return figures.pop(EVERYONE) | money, figures

    def _figures(self, row: Answer) -> Answer:
        unit = self.about["unit"]
        income, count = row["mean_income"], row[unit]
        concerned = {name: _rounded(row[column]) for column, name in self.counts.items()}
        return {
            unit: count,
            "mean_income": _rounded(income),
            "mean_effect": _figure(row, "mean_effect"),
            "effect_pct_of_income": (round(100 * row["mean_effect"] / income, 2) or 0) if income else None,
            "winners_pct": _rounded(100 * row["winners"] / count),
            "losers_pct": _rounded(100 * row["losers"] / count),
            "mean_gain": _figure(row, "mean_gain"),
            "mean_loss": _figure(row, "mean_loss"),
            **({"entitled": _figure(row, "entitled")} if "entitled" in row else {}),
            **({"concerned": concerned} if concerned else {}),
        }


def read(run_id: str, group_by: Sequence[str]) -> Reading:
    """Ask for the effects of a run and their range, as the screen does.

    Several columns are crossed: "1, gas" is then the group of the first tenth that heats with gas.
    """
    cache, store, library = get_result_cache(), get_result_store(), get_population_library()
    metadata = metadata_of(run_id, store)
    effects = compute_effects(EffectsRequest(run_id=run_id), cache, store, library)
    rows = [{"group": str(row.pop(DECILE) or EVERYONE)} | row for row in _rows(effects)]
    by_tenth = [*group_by] == [DECILE]
    if not by_tenth:
        asked = compute_effects(EffectsRequest(run_id=run_id, group_by=[*group_by]), cache, store, library)
        rows = [row for row in rows if row["group"] == EVERYONE]
        rows += [{"group": ", ".join(str(row.pop(name)) for name in group_by)} | row for row in _rows(asked)]
    variants: list[Answer] = []
    try:
        ranges = compute_sensitivity(IndicatorRequest(run_id=run_id), cache, store, library)
        variants = _rows(ranges)
        limits = [
            "The range is the lowest and the highest result when one documented input changes at a time. "
            "It is not a confidence interval.",
            *english(ranges.warnings),
        ]
        limits += [] if by_tenth else ["Groups other than tenths have no range."]
    except Refusal as exc:
        limits = [f"The figures have no range. {exc.why}."]
    limits += [] if by_tenth else english(asked.warnings)
    unit = f"{effects.metadata['unit']}s"
    rows = [{"group": row["group"], "year": row["year"], unit: row.pop("households")} | row for row in rows]
    payments, moved, counts = (
        {column["column"]: english(column["name"]) for column in effects.metadata[key]}
        for key in ("payments", "moved", "counts")
    )
    for row in rows if variants else ():
        columns = {name: name for name in ("revenue", "spending", "budget", *payments)}
        if row["group"] == EVERYONE or by_tenth:
            columns["mean_effect"] = f"mean_effect_d{row['group'].replace(EVERYONE, '0')}"
        if row["group"] == EVERYONE:
            columns["entitled"] = "entitled_households"
        for name, column in columns.items():
            if row.get(name) is None:  # no policy of the run is a tax, or a voucher
                continue
            ends = [variant[column] for variant in variants if variant["year"] == row["year"]]
            row |= {f"{name}_lowest": min(ends), f"{name}_highest": max(ends)}
    told = effects.metadata
    about = {
        "run_id": run_id,
        "title": metadata.portfolio_name or metadata.template_name,
        "population": metadata.population_id,
        "years": [metadata.start_year, metadata.end_year],
        "policies": metadata.policies,
        "unit": unit,
        "tenths_by": told["tenths_by"],
        "compared_with": told["compared_with"],
        "investment_decisions": told["investment_decisions"],
        "aid_paid_by": [*told["aid_paid_by"]],
    }
    if official := told["official_cost"]:
        about["official_cost"] = {
            "million_eur": round(official["amount"] / 1e6),
            "gap_of_our_result": f"{official['gap']:+.0%}",
            "source": official["source"],
        }
    else:
        limits.append(
            "Without `official_cost`, a result is not verified: no source says what the State expected these "
            "very policies to cost."
        )
    manifest = result_of(run_id, cache, store).manifest
    limits += _limits(manifest, recipe_of(metadata.population_id), checked_types(metadata))
    return Reading(run_id, about, rows, variants, limits, payments, counts, moved)


def _limits(manifest: RunManifest, recipe: Answer, types: set[str]) -> list[str]:
    """Say what the figures leave out, from the record of the run and the checks of its population."""
    limits = [
        entry["value"]
        for entry in manifest.assumptions
        if entry["source"] == "computation"
        and entry["key"] not in _HOW_IT_IS_COMPUTED
        and isinstance(english(entry["value"]), str)  # a table of values is for ``explain_run`` alone
    ]
    compared = next(entry["value"] for entry in manifest.assumptions if entry["key"] == COMPARISON_POINT)
    limits += [law["assumption"] for law in compared.get("laws", {}).values()]
    if bought := recorded_investment(manifest.assumptions):
        decisions = [read_decision(written) for written in bought["decisions"]]
        limits += [text for one in decisions for text in (one.check, one.by_group) if text]
        limits += assumptions_of(decisions, bought["changes"])
    limits += manifest.warnings
    for check in recipe.get("checks", []):
        if not check["passed"] and check.get("policy") in (None, *types):
            whose = "in another calculation of ours" if check.get("ours") else "published"
            figures = f"{check['obtained']:.3g} here, {check['published']:.3g} {whose}"
            limits.append(f"{english(check['name'])}: {figures}, in {english(check['unit'])}.")
    return [*dict.fromkeys(english(limit) for limit in limits)]  # the population can say one of them too


def recipe_of(population_id: str | None) -> Answer:
    try:
        return get_population_library().find(population_id or "").recipe
    except PopulationError:  # deleted since the run
        return {}


def _rows(response: IndicatorResponse) -> list[Answer]:
    return [dict(zip(response.data, row, strict=True)) for row in zip(*response.data.values(), strict=True)]


def _figure(row: Answer, name: str, unit: float = 1) -> Any:
    """Return [result, lowest, highest], or the result alone when it has no range."""
    keys = (name, f"{name}_lowest", f"{name}_highest")
    values = [_rounded(row[key] / unit) for key in keys if row.get(key) is not None]
    return values if len(values) == len(keys) else values[0] if values else None


def _rounded(value: float) -> float:
    """Keep three digits or all those before the decimal point, but not the rounding of the computer."""
    if round(value, 4) == 0:
        return 0
    decimals = min(2 - floor(log10(abs(value))), 4)
    return round(value, decimals) if decimals > 0 else round(value)


def causes_of_range(run: Reading) -> Answer:
    """Name the inputs that changed, and those behind each end of the range in the last year."""
    rows = [row for row in run.variants if row["year"] == run.about["years"][1]]
    if not rows:
        return {}
    changed = [[row["label"], row["source"]] for row in rows if row["variant"] != CENTRAL.name]
    causes: Answer = {"inputs_changed": changed}
    for name, column in {"budget": "budget", "mean_effect": "mean_effect_d0"}.items():
        ordered = sorted(rows, key=lambda row: row[column])
        causes[name] = {"lowest_with": ordered[0]["label"], "highest_with": ordered[-1]["label"]}
    labels = {row["variant"]: row["label"] for row in rows}
    for row in _choices(run.id) if run.about["investment_decisions"] else ():
        if row["year"] == rows[0]["year"] and row["group"] == 0 and row["more_lowest"] < row["more_highest"]:
            ends = {f"{end}_with": labels[row[f"more_{end}_with"]] for end in ("lowest", "highest")}
            causes.setdefault("more", {}).setdefault(_market(row), {})[row["option"]] = ends
    return causes


def equipment(run_id: str, year: int) -> Answer:
    """Return what households own on 1 January, in %, and the effect of the policies on it, in points."""
    response = read_investment(IndicatorRequest(run_id=run_id), get_result_cache(), get_result_store())
    return {
        row["equipment"]: {
            "with_policies": [_rounded(row[key]) for key in ("policies", "lowest", "highest")],
            "with_current_law": _rounded(row["current_law"]),
            "effect": _figure(row, "effect"),
        }
        for row in _rows(response)
        if row["year"] == year
    }


def equipment_by_group(run_id: str, year: int, group_by: str = DECILE) -> Answer:
    """Return what the households of each group own on 1 January, in %, and the change in points."""
    asked = ViewRequest(run_id=run_id, view="owned", by=[group_by], year=year)
    groups: Answer = {}
    for row in _rows(show_view(asked, get_result_cache(), get_result_store(), get_population_library())):
        if row["out_of"]:
            groups.setdefault(row["thing"], {})[str(row[group_by])] = {
                "with_policies": _rounded(row["share"]),
                "with_current_law": _rounded(row["share_by_law"]),
                "effect": _rounded(row["share_change"]),
            }
    return groups


def choices(run_id: str, year: int, group_by: str = DECILE) -> Answer:
    """Return, for each group, how many choose in the year, and the chances of each option, in %.

    They are ``before`` the policies and ``after``, among those who choose under the law. ``more`` is how many
    more take the option in the year, with its range.
    """
    groups: Answer = {}
    for row in _choices(run_id, group_by):
        if row["year"] == year:
            everyone = group_by == DECILE and row["group"] == 0
            group = groups.setdefault(EVERYONE if everyone else str(row["group"]), {})
            chosen = group.setdefault(_market(row), {"choosing": round(row["weight"]), "options": {}})
            chosen["options"][row["option"]] = {
                **{name: _rounded(100 * row[name]) for name in ("before", "after")},
                "more": _figure(row, "more"),
            }
    return groups


def _choices(run_id: str, group_by: str = DECILE) -> list[Answer]:
    asked = IndicatorRequest(run_id=run_id, group_by=group_by)
    return _rows(read_choices(asked, get_result_cache(), get_result_store()))


def _market(row: Answer) -> str:
    alone = row["way"] == row["decision"]
    return row["decision"] if alone else f"{row['decision']}, {row['way']}"


def aid(run_id: str, year: int) -> Answer:
    """Return what the policies change in the aid of each decision: what it costs, and what it brings.

    For the State and for each other payer, in million EUR in the year: ``cost``, ``windfall`` and
    ``withdrawn``. In EUR, ``cost_per_more`` is the cost since the first year for each one ``more_so_far``.
    """
    asked = IndicatorRequest(run_id=run_id)
    response = read_choices(asked, get_result_cache(), get_result_store())
    found: Answer = {}
    for row in response.metadata["aid"]:
        if row["year"] == year:
            of_decision = found.setdefault(row["decision"], {})
            of_decision |= {key: _range(row[key]) for key in ("more", "more_so_far") if key in row}
            paid = {key: _range(row[key], 1e6) for key in ("cost", "windfall", "withdrawn")}
            if "cost_per_more" in row:
                paid["cost_per_more"] = _range(row["cost_per_more"])
            of_decision[row["paid_by"]] = paid
    return found


def received(run_id: str, year: int, group_by: str = DECILE) -> Answer:
    """Return who receives the aid for what households choose: for each payer, each group.

    In million EUR and in number of households, with the policies and the change from today's law, and the
    part of the aid of the year that goes to the group. It is no gain of income: the choice costs much more.
    """
    asked = ViewRequest(run_id=run_id, view="aid", by=[group_by], year=year)
    groups: Answer = {}
    for row in _rows(show_view(asked, get_result_cache(), get_result_store(), get_population_library())):
        groups.setdefault(row["paid_by"], {})[str(row[group_by])] = {
            "million_eur": _rounded(row["aid"] / 1e6),
            "change_million_eur": _rounded(row["aid_change"] / 1e6),
            "share_pct": None if row["share"] is None else _rounded(row["share"]),
            "households": round(row["aided"]),
            "change_households": round(row["aided_change"]),
        }
    return groups


def _range(figure: Sequence[float | None] | None, unit: float = 1) -> list[float | None] | None:
    return [None if end is None else _rounded(end / unit) for end in figure] if figure else None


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
