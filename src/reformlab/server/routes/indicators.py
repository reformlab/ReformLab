# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Indicator computation routes.

They are plain functions, not ``async``: the server then runs them beside the other requests, and a
range that takes ten seconds blocks nobody.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
from fastapi import APIRouter, Depends

from reformlab.interfaces.errors import RUN_AGAIN
from reformlab.server.dependencies import (
    ResultCache,
    get_adapter,
    get_population_library,
    get_result_cache,
    get_result_store,
    metadata_of,
    result_of,
)
from reformlab.server.models import (
    ComparisonRequest,
    ComparisonResponse,
    EffectsRequest,
    IndicatorRequest,
    IndicatorResponse,
)
from reformlab.server.routes.decisions import parameters_of
from reformlab.templates.energy_voucher import POPULATION, TAKE_UP, TAKE_UP_SOURCE, scale
from reformlab.text import Refusal, Text, listed, said

if TYPE_CHECKING:
    import pyarrow as pa

    from reformlab.interfaces.result import SimulationResult
    from reformlab.investment import InvestmentRun
    from reformlab.population.library import PopulationLibrary
    from reformlab.server.result_store import ResultMetadata, ResultStore

logger = logging.getLogger(__name__)

router = APIRouter()


_NOTHING_DECIDED = Refusal(
    Text("No investment decisions in this run", "Pas de décision d'investissement dans cette simulation"),
    Text(
        "Households decided nothing: it was run without their investment decisions",
        "Les ménages n'ont rien décidé : elle a été lancée sans leurs décisions d'investissement",
    ),
    Text(
        "Turn on these decisions in the scenario, then run it again",
        "Activez ces décisions dans le scénario, puis relancez-la",
    ),
)


_NO_CHOICES = Text("No choices for this run", "Pas de choix pour cette simulation")

_NOT_THE_DATA = Text(
    "The range comes only from what is assumed about the policies and about what households decide: this "
    "population documents no other value of its own data.",
    "La fourchette vient seulement des hypothèses sur les politiques et sur ce que décident les ménages : "
    "cette population ne documente aucune autre valeur de ses propres données.",
)


@router.post("/effects", response_model=IndicatorResponse)
def compute_effects(
    body: EffectsRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
    library: PopulationLibrary = Depends(get_population_library),
) -> IndicatorResponse:
    """Mean change in household income, by year and tenth of households, or by year and other columns.

    Tenth 0 stands for all households.
    """
    from reformlab.indicators import effects, payments, state_budget
    from reformlab.investment import BUYERS, STATE, recorded_aid
    from reformlab.server.routes.views import about_run, not_by, recipe_of
    from reformlab.templates.household_policies import (
        as_columns,
        name_counts,
        name_laws,
        name_payments,
        state_columns,
        types_asked,
    )

    metadata = metadata_of(body.run_id, store)
    result = result_of(body.run_id, cache, store)
    try:
        groups = result.by_group(*body.group_by)
        rows = effects(groups, *body.group_by).to_pylist()
    except ValueError as exc:
        raise Refusal(
            Text("This run has no effect to show", "Cette simulation n'a pas d'effet à montrer"),
            said(exc),
            Text(
                "Choose another column, or a population that gives incomes",
                "Choisissez une autre colonne, ou une population qui donne les revenus",
            ),
        ) from exc
    aid: dict[str, list[float]] = {}
    for payer, of_year in recorded_aid(result.manifest.assumptions).items():
        columns = {name: f"aid_{name}" for name in ("cost", "windfall", "withdrawn")}
        if payer == BUYERS:
            columns = {"cost": "purchase_tax"}  # what the policies add to the tax that the State receives
        elif payer != STATE:
            columns = {name: f"{column}_{payer}" for name, column in columns.items()}
        for name, column in columns.items():
            for i, end in enumerate(("", "_lowest", "_highest")):
                aid[column + end] = [of_year[row["year"]][name][i] for row in rows]
    asked = types_asked(metadata.policies)
    state = {row["year"]: row for row in state_budget(groups, asked).to_pylist()}
    moved = [
        name
        for name in state[rows[0]["year"]]
        if name.startswith("moved_") and any(of_year[name] for of_year in state.values())
    ]
    paid = {row.pop("year"): row for row in payments(groups, asked).to_pylist()}
    payers = [*paid[rows[0]["year"]]]
    # Without a tax among the policies, there is no revenue: this is not a tax of 0
    taxed = bool(state_columns(groups.column_names)[0].keys() & asked)
    named = name_payments(groups.column_names, metadata.policies)
    return IndicatorResponse(
        indicator_type="effects",
        data={
            **{key: [row[key] for row in rows] for key in rows[0]},
            "revenue": [state[row["year"]]["received"] if taxed else None for row in rows],
            **_spending([paid[row["year"]] for row in rows], payers),
            "budget": [state[row["year"]]["change"] for row in rows],
            **{name: [state[row["year"]][name] for row in rows] for name in moved},
            **aid,
        },
        metadata={
            **about_run(result, metadata, library),
            "group_by": body.group_by,
            "payments": as_columns({key: named[key] for key in payers}, "paid_"),
            "counts": as_columns(name_counts(groups.column_names, metadata.policies)),
            "moved": name_laws({name: [of_year[name] for of_year in state.values()] for name in moved}),
            "official_cost": _official_cost(metadata, -state[rows[0]["year"]]["change"]),
            "energy_voucher": _about_vouchers(recipe_of(metadata, library), metadata)
            if "entitled" in rows[0]
            else None,
        },
        warnings=not_by(metadata, library, body.group_by),
    )


def _spending(paid: Sequence[Mapping[str, float]], payers: Sequence[str]) -> dict[str, list[float | None]]:
    """Return what households receive, one amount by line of ``paid``: in all, then from each type of policy.

    The total has no value when no policy of the run pays households: this is not a spending of 0.
    """
    return {
        "spending": [sum(one[type_] for type_ in payers) if payers else None for one in paid],
        **{f"paid_{type_}": [one[type_] for one in paid] for type_ in payers},
    }


def _official_cost(metadata: ResultMetadata, cost: float) -> dict[str, Any] | None:
    """Return the official cost of the reform simulated, and how far ours is from it.

    None when there is no such figure, or with the table of a user: it may not stand for the country.
    """
    from reformlab.templates.packs import official_cost

    if metadata.population_source != "bundled" or len(metadata.policies) != 1:
        return None
    policy = metadata.policies[0]
    official = official_cost(policy["policy_type"], policy["parameters"].get("changes", {}))
    if official is None:
        return None
    return {
        "amount": official.amount,
        "gap": cost / official.amount - 1,
        "source": official.source,
        "losers": official.losers or None,
    }


def _about_vouchers(recipe: dict[str, Any], run: ResultMetadata) -> dict[str, Any]:
    """Return what must be read next to the vouchers of a run: who gets one, and what is known to be wrong.

    And what a move of a ceiling is worth, when the run moves one.
    """
    law = scale({})
    moved = any(
        name.startswith("ceiling") and value != law.get(name)
        for policy in run.policies
        if policy["policy_type"] == "energy_voucher"
        for name, value in policy["parameters"].get("changes", {}).items()
    )
    checks = [check for check in recipe.get("checks", []) if check.get("policy") == "energy_voucher"]
    return {
        "take_up": {"text": TAKE_UP, "source": TAKE_UP_SOURCE},
        "precision": recipe.get("energy_voucher", {}).get("precision") if moved else None,
        "failed_checks": [check for check in checks if not check["passed"]],
    }


@router.post("/investment", response_model=IndicatorResponse)
def read_investment(
    body: IndicatorRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> IndicatorResponse:
    """Cars and heating systems of households each year, in %, with the policies and with today's law."""
    from reformlab.investment import assumptions_of, names_of_things, read_decision, recorded_investment

    metadata_of(body.run_id, store)
    result = result_of(body.run_id, cache, store)
    recorded = recorded_investment(result.manifest.assumptions)
    if recorded is None:
        raise _NOTHING_DECIDED
    rows: list[dict[str, Any]] = []
    for year, equipment in recorded["equipment"].items():
        for name, shares in equipment.items():
            percent = {key: np.multiply(share, 100).tolist() for key, share in shares.items()}
            for key in ("policies", "current_law"):
                by_tenth = percent.pop(f"{key}_by_tenth")
                percent |= {f"{key}_d{tenth}": share for tenth, share in enumerate(by_tenth, start=1)}
            rows.append({"equipment": name, "year": int(year), **percent})
    decisions = [read_decision(written) for written in recorded["decisions"]]
    return IndicatorResponse(
        indicator_type="investment",
        data={key: [row[key] for row in rows] for key in (rows[0] if rows else ())},
        metadata={
            "current_law_rate": recorded["current_law_rate"],
            "names": names_of_things(decisions),
            "barriers": parameters_of(decisions, "barrier"),
            "checks": [decision.check for decision in decisions if decision.check],
            "by_group": [decision.by_group for decision in decisions if decision.by_group],
            "assumptions": assumptions_of(decisions, recorded["changes"]),
            "reading": "lowest and highest: one documented value changed at a time",
        },
        warnings=[],
    )


def _population_of(
    metadata: ResultMetadata,
    result: SimulationResult,
    library: PopulationLibrary,
    unavailable: Callable[..., Refusal],
) -> Path:
    """Return the file of the population of a run, or refuse if it is not the same any more."""
    from reformlab.governance.hashing import hash_file
    from reformlab.population.table import PopulationError

    try:
        data_path = library.find(metadata.population_id or "").data_path
    except PopulationError as exc:
        fix = Text("Put the population back, then try again", "Remettez la population, puis réessayez")
        raise unavailable(exc.why, fix) from exc
    recorded = result.manifest.data_hashes.get("population")
    if recorded is None:
        raise unavailable(
            Text(
                "This run did not record which version of the population file it used",
                "Cette simulation n'a pas noté quelle version du fichier de la population elle a utilisée",
            )
        )
    if recorded != hash_file(data_path):
        raise unavailable(
            Text(
                "The population file is not the one this run used: the figures would not match it",
                "Le fichier de la population n'est plus celui de cette simulation : les chiffres n'y "
                "correspondraient pas",
            )
        )
    return data_path


@router.post("/choices", response_model=IndicatorResponse)
def read_choices(
    body: IndicatorRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> IndicatorResponse:
    """How likely each option of each decision is, by group: before the policies, and after.

    One entry for each year, decision, way, option and group, with ``weight``, the number of those who choose
    in the year, and ``more``, how many more take the option. The tenth 0 stands for all. ``aid`` in the
    metadata says what the policies add to the aid of each decision, and what each one more costs.
    """
    from reformlab.investment import WHO_PAYS, assumptions_of, read_decision, recorded_investment

    metadata_of(body.run_id, store)
    recorded = recorded_investment(result_of(body.run_id, cache, store).manifest.assumptions)
    if recorded is None:
        raise _NOTHING_DECIDED
    kept = store.load_choices(body.run_id)
    if body.group_by not in kept:
        why = Text(
            f"What households choose was not saved by '{body.group_by}'",
            f"Ce que choisissent les ménages n'a pas été enregistré par « {body.group_by} »",
        )
        names = listed([*kept])
        choose = Text(f"Choose among {names.en}", f"Choisissez parmi {names.fr}")
        raise Refusal(_NO_CHOICES, why, choose if kept else RUN_AGAIN)
    decisions = [read_decision(written) for written in recorded["decisions"]]
    return IndicatorResponse(
        indicator_type="choices",
        data=kept[body.group_by].to_pydict(),
        metadata={
            "group_by": body.group_by,
            "decisions": {
                decision.id: {
                    "name": decision.name,
                    "ways": {way.id: way.name for way in decision.ways},
                    "options": {option.id: option.name for option in decision.options},
                    "check": decision.check,
                    "by_group": decision.by_group,
                }
                for decision in decisions
            },
            "changes": recorded["changes"],
            "aid": [row for row in recorded["aid"] if row["decision"]],
            "payers": WHO_PAYS,
            "barriers": parameters_of(decisions, "barrier"),
            "assumptions": assumptions_of(decisions, recorded["changes"]),
        },
        warnings=[],
    )


@router.post("/sensitivity", response_model=IndicatorResponse)
def compute_sensitivity(
    body: IndicatorRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
    library: PopulationLibrary = Depends(get_population_library),
) -> IndicatorResponse:
    """Rerun the policies with each documented variant of the population's inputs.

    It is computed once: for a reform of the income tax, this takes longer than the run.
    """
    metadata = metadata_of(body.run_id, store)
    result = result_of(body.run_id, cache, store)
    if kept := store.load_range(body.run_id):
        return IndicatorResponse.model_validate_json(kept)
    return save_range(metadata, result, store, library)


def save_range(
    metadata: ResultMetadata,
    result: SimulationResult,
    store: ResultStore,
    library: PopulationLibrary,
    investment: InvestmentRun | None = None,
) -> IndicatorResponse:
    """Compute the range of a run, and save it with the run.

    ``investment``: what households decided, just after the run. It is otherwise computed again.
    """
    from reformlab.computation.tax_sensitivity import tax_reform_sensitivity
    from reformlab.indicators import payments
    from reformlab.indicators.groups import DECILE, put_together
    from reformlab.indicators.groups import years as years_of
    from reformlab.interfaces.api import load_population
    from reformlab.investment import recorded_investment, recorded_run
    from reformlab.population.library import BEST_DOCUMENTED
    from reformlab.population.table import PopulationError
    from reformlab.templates.current_law import comparison_point, recorded_law
    from reformlab.templates.household_policies import POLICIES, state_columns, types_asked
    from reformlab.templates.policy_format import policy_from_dict
    from reformlab.templates.schema import PolicyConfig, TaxBenefitParameters
    from reformlab.templates.sensitivity import (
        SENSITIVITY_FILE,
        concerning,
        household_sensitivity,
        load_variants,
        made_again,
    )

    def unavailable(why: Text, fix: Text = RUN_AGAIN) -> Refusal:
        return Refusal(Text("No range for this run", "Pas de fourchette pour cette simulation"), why, fix)

    recorded_policy = result.manifest.policy
    entries: list[dict[str, Any]] = [{"policy_type": metadata.policy_type, "policy": recorded_policy}]
    if metadata.run_kind == "portfolio":
        entries = recorded_policy.get("policies", [])
    if not entries:
        raise unavailable(
            Text("This run did not record its policies", "Cette simulation n'a pas conservé ses politiques")
        )
    given = [policy_from_dict(entry["policy"], entry["policy_type"]) for entry in entries]
    policies = [policy for policy in given if POLICIES[policy.policy_type].formula]
    reforms = [policy for policy in given if isinstance(policy, TaxBenefitParameters)]
    data_path = _population_of(metadata, result, library, unavailable)
    variants_path = data_path.parent / SENSITIVITY_FILE
    recorded_decisions = recorded_investment(result.manifest.assumptions)
    documented = variants_path.exists()
    decided = recorded_decisions["decisions"] if recorded_decisions else []
    their_own = any(decision.get("variants") for decision in decided) or any(
        policy.with_variants for policy in policies
    )
    if not documented and not their_own:
        incomes = any("incomes" in POLICIES[policy.policy_type].depends_on for policy in policies)
        advised = POPULATION if incomes else BEST_DOCUMENTED
        raise unavailable(
            Text(
                "This population documents no alternative inputs",
                "Cette population ne documente aucune autre valeur possible de ses données",
            ),
            Text(
                f"Simulate on a population that documents some, such as {advised.en}",
                f"Simulez sur une population qui en documente, comme {advised.fr}",
            ),
        )

    left_out: list[Text] = []
    years = range(metadata.start_year, metadata.end_year + 1)
    reference = recorded_law(result.manifest.assumptions)
    try:
        population = load_population(data_path).tables["default"]
        variants = load_variants(variants_path) if documented else ()
        if reforms:  # always alone
            reform = PolicyConfig(reforms[0], metadata.template_name or "")
            groups = put_together(result.by_group(), "year", DECILE)
            outcomes = {
                year: tax_reform_sensitivity(get_adapter(), data_path.parent, reform, year, variants, of_year)
                for year, of_year in years_of(groups)
            }
        else:
            variants = concerning(variants, policies)
            others = {
                name: made_again(population, data_path.parent / name)
                for name in {variant.data for variant in variants} - {""}
            }
            if recorded_decisions:
                investment = investment or recorded_run(
                    recorded_decisions, population, policies, years, reference
                )
                same = {name for name, one in others.items() if _same_households(one, population)} | {""}
                left_out = [variant.label for variant in variants if variant.data not in same]
                outcomes = investment.sensitivity([one for one in variants if one.data in same], others)
            else:
                outcomes = household_sensitivity(
                    population, policies, years, variants, reference=reference, made_again=others
                )
    except (ValueError, KeyError, PopulationError) as exc:
        fix = Text(
            f"Correct the population or its {SENSITIVITY_FILE}",
            f"Corrigez la population ou son fichier {SENSITIVITY_FILE}",
        )
        raise unavailable(said(exc), fix) from exc
    # A variant that changes no result says nothing of how far they could be wrong
    moved = {
        i
        for found in outcomes.values()
        for i, one in enumerate(found)
        if replace(one, variant=found[0].variant) != found[0]
    }
    if not moved:
        raise unavailable(
            Text(
                "This population gives no other value for what decides the amounts of these policies: how "
                "far they could be wrong is not known",
                "Cette population ne donne pas d'autre valeur pour ce qui décide des montants de ces "
                "politiques : on ne sait pas de combien ils peuvent être faux",
            ),
            Text(
                f"Choose the population {POPULATION.en}, or give other values of the assumptions of a "
                "targeted aid in its 'variants'",
                f"Choisissez la population {POPULATION.fr}, ou donnez d'autres valeurs des hypothèses d'une "
                "aide ciblée dans ses « variants »",
            ),
        )
    outcomes = {year: [found[i] for i in (0, *sorted(moved))] for year, found in outcomes.items()}
    rows: list[dict[str, Any]] = []
    asked, groups = types_asked(metadata.policies), result.by_group()
    taxed = bool(state_columns(groups.column_names)[0].keys() & asked)
    for year in years:
        for outcome in outcomes[year]:
            rows.append(
                {
                    "year": year,
                    "variant": outcome.variant.name,
                    "label": outcome.variant.label,
                    "source": outcome.variant.source,
                    # Not the tax in force, that the run also has when households decide
                    "revenue": sum(paid for type_, paid in outcome.collected.items() if type_ in asked)
                    if taxed
                    else None,
                    "budget": outcome.budget,
                    "entitled_households": outcome.entitled_households,
                    "mean_tax": outcome.mean_tax,
                    "mean_effect_d0": outcome.mean_effect,
                    **{f"mean_tax_d{i}": tax for i, tax in enumerate(outcome.mean_tax_by_decile, 1)},
                    **{f"mean_effect_d{i}": gain for i, gain in enumerate(outcome.mean_effect_by_decile, 1)},
                }
            )

    # The policies that pay are those of the run itself: a tax that gives nothing back is not one of them
    payers = payments(groups, asked).column_names[1:]
    paid = [outcome.paid for year in years for outcome in outcomes[year]]
    warnings = [] if documented else [_NOT_THE_DATA]
    if left_out:
        names = listed(left_out)
        warnings.append(
            Text(
                f"Not in the range, because it has other households than those who decide: {names.en}",
                f"Absent de la fourchette, car ce ne sont pas les ménages qui décident : {names.fr}",
            )
        )
    answer = IndicatorResponse(
        indicator_type="sensitivity",
        data={**{key: [row[key] for row in rows] for key in rows[0]}, **_spending(paid, payers)},
        metadata={
            "population_id": metadata.population_id,
            "compared_with": comparison_point(result.manifest.assumptions),
            "reading": "range of sensitivity to documented inputs, not a confidence interval",
        },
        warnings=warnings,
    )
    try:
        store.save_range(metadata.run_id, answer.model_dump_json())
    except OSError:  # a full disk does not lose the answer
        logger.exception("event=range_save_failed run_id=%s", metadata.run_id)
    return answer


def _same_households(one: pa.Table, other: pa.Table) -> bool:
    return bool(one["household_id"].equals(other["household_id"]))


@router.post("/{indicator_type}", response_model=IndicatorResponse)
def compute_indicator(
    indicator_type: str,
    body: IndicatorRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> IndicatorResponse:
    """Statistics by group of households (``distributional``), or budget of the State (``fiscal``)."""
    if indicator_type == "welfare":
        raise Refusal(
            Text.same("Winners and losers need two runs"),
            Text.same("They compare the income of each household in both"),
            Text.same("Use POST /api/comparison with the two runs"),
        )
    if indicator_type not in ("distributional", "fiscal"):
        raise Refusal(
            Text.same(f"No indicator is called '{indicator_type}'"),
            Text.same("There are distributional and fiscal"),
            Text.same("Choose one of them"),
        )
    metadata_of(body.run_id, store)
    result = result_of(body.run_id, cache, store)
    options: dict[str, Any] = {}
    if indicator_type == "distributional":
        options = {"group": body.group_by, "income_field": body.income_field, "by_year": body.by_year}
    try:
        indicators = result.indicators(indicator_type, **options)
    except ValueError as exc:
        raise Refusal(
            Text("These results have no such indicator", "Ces résultats n'ont pas cet indicateur"),
            said(exc),
            Text("Choose another column", "Choisissez une autre colonne"),
        ) from exc
    return IndicatorResponse(
        indicator_type=indicator_type,
        data=indicators.table.to_pydict(),
        metadata=options,
        warnings=indicators.warnings,
    )


comparison_router = APIRouter()


def _labels(runs: list[ResultMetadata]) -> list[str]:
    """Return the name shown for each run: its policy set or its template, numbered if repeated."""
    names = [str(run.portfolio_name or run.template_name or run.run_id[:8]) for run in runs]
    labels: list[str] = []
    for i, name in enumerate(names):
        label, count = name, 1
        while label in labels or (count > 1 and label in names[i + 1 :]):
            count += 1
            label = f"{name}_{count}"
        labels.append(label)
    return labels


@comparison_router.post("", response_model=ComparisonResponse)
def compare_runs(
    body: ComparisonRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> ComparisonResponse:
    """Put the indicators of two to five runs side by side, compared with the first or a chosen one."""
    from reformlab.data.weights import unit_of
    from reformlab.indicators import (
        side_by_side,
        statistics_by_group,
        statistics_of_groups,
        winners_and_losers,
    )

    run_ids = body.run_ids
    if not 2 <= len(run_ids) <= 5:
        raise Refusal(
            Text(f"{len(run_ids)} runs to compare", f"{len(run_ids)} simulation(s) à comparer"),
            Text("It takes 2 to 5", "Il en faut de 2 à 5"),
            Text("Select 2 to 5 runs", "Choisissez de 2 à 5 simulations"),
        )
    if repeated := sorted({run_id for run_id in run_ids if run_ids.count(run_id) > 1}):
        raise Refusal(
            Text(
                f"The same run is given twice: {repeated}",
                f"La même simulation est donnée deux fois : {repeated}",
            ),
            Text("A run is compared once", "Une simulation ne se compare qu'une fois"),
            Text("Remove it", "Retirez-la"),
        )
    baseline_id = body.baseline_run_id or run_ids[0]
    if baseline_id not in run_ids:
        raise Refusal(
            Text(
                f"baseline_run_id '{baseline_id}' is not one of the runs",
                f"baseline_run_id « {baseline_id} » n'est pas une des simulations",
            ),
            Text("The others are compared with one of them", "Les autres se comparent à l'une d'elles"),
            Text(
                "Set baseline_run_id to one of the run_ids, or leave it out to use the first one",
                "Donnez l'un des run_ids, ou rien pour prendre la première",
            ),
        )
    labels = _labels([metadata_of(run_id, store) for run_id in run_ids])
    baseline = labels[run_ids.index(baseline_id)]
    runs = {label: result_of(run_id, cache, store) for label, run_id in zip(labels, run_ids, strict=True)}
    tables = [run.panel_output.table if run.panel_output else run.groups for run in runs.values()]
    units = {unit_of(table.column_names) for table in tables if table is not None}
    if len(units) > 1:
        raise Refusal(
            Text("These runs do not count the same thing", "Ces simulations ne comptent pas la même chose"),
            Text(
                "One has results by household, and another by tax household: two partners who are not "
                "married are one household and two tax households",
                "L'une a des résultats par ménage, une autre par foyer fiscal : deux partenaires ni mariés "
                "ni pacsés sont un ménage et deux foyers fiscaux",
            ),
            Text(
                "Select runs made with populations of the same kind",
                "Choisissez des simulations faites avec des populations de même nature",
            ),
        )
    # Two runs can be compared household by household when both kept them.
    panels = {label: run.panel_output.table for label, run in runs.items() if run.panel_output}
    try:
        groups = {
            label: statistics_by_group(panels[label], body.group_by)
            if label in panels
            else statistics_of_groups(run.by_group(body.group_by), body.group_by)
            for label, run in runs.items()
        }
        budgets = {label: run.indicators("fiscal") for label, run in runs.items()}
        changes = {
            label: winners_and_losers(panels[baseline], panel, body.group_by)
            for label, panel in panels.items()
            if label != baseline and baseline in panels
        }
        comparisons = {
            "distributional": side_by_side({name: item.table for name, item in groups.items()}, baseline),
            "fiscal": side_by_side({name: item.table for name, item in budgets.items()}, baseline),
        }
        if changes:
            comparisons["welfare"] = side_by_side({name: item.table for name, item in changes.items()})
    except ValueError as exc:
        raise Refusal(
            Text("These runs cannot be compared", "Ces simulations ne peuvent pas être comparées"),
            said(exc),
            Text(
                "Choose other runs, or rename the policy set and run it again",
                "Choisissez d'autres simulations, ou renommez l'ensemble de politiques et relancez-le",
            ),
        ) from exc
    return ComparisonResponse(
        labels=labels,
        baseline=baseline,
        comparisons={name: table.to_pydict() for name, table in comparisons.items()},
        warnings=[
            *(
                f"{name}: {warning}"
                for results in (groups, changes)
                for name, item in results.items()
                for warning in item.warnings
            ),
            *(
                f"{name} only kept its results by group: no median, no winners and no losers"
                for name in runs
                if name not in panels
            ),
        ],
    )
