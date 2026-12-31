# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Indicator computation routes.

They are plain functions, not ``async``: the server then runs them beside the other requests, and a
range that takes ten seconds blocks nobody.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Mapping, Sequence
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
from reformlab.templates.energy_voucher import POPULATION, TAKE_UP, TAKE_UP_SOURCE, scale
from reformlab.text import Refusal, Text, said

if TYPE_CHECKING:
    from reformlab.population.library import PopulationLibrary
    from reformlab.server.result_store import ResultMetadata, ResultStore

logger = logging.getLogger(__name__)

router = APIRouter()


_NO_EQUIPMENT = Text(
    "No cars and heating systems for this run", "Pas de voitures ni de chauffages dans cette simulation"
)
_OLDER_VERSION = Text(
    "An older version saved this run, and described the decisions of households in another way",
    "Une version précédente a enregistré cette simulation, et décrivait autrement les décisions des ménages",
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
    from reformlab.data.weights import tenths_by, unit_of
    from reformlab.indicators import budget, effects, group_columns, payments
    from reformlab.investment import recorded_investment
    from reformlab.orchestrator.panel import meaning
    from reformlab.population.table import PopulationError
    from reformlab.templates.current_law import comparison_point, current_law_rate
    from reformlab.templates.household_policies import POLICIES

    metadata = metadata_of(body.run_id, store)
    result = result_of(body.run_id, cache, store)
    assert result.kept is not None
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
    try:
        about = library.find(metadata.population_id or "").recipe
    except PopulationError:  # deleted since the run: the figures still hold
        about = {}
    fiscal = budget(groups).table.to_pylist()
    revenue = {row["year"]: row["value"] for row in fiscal if row["metric"] == "revenue"}
    paid = {row.pop("year"): row for row in payments(groups).to_pylist()}
    payers = [*paid[rows[0]["year"]]]
    types = sorted({policy["policy_type"] for policy in metadata.policies})
    kinds = [POLICIES[type_] for type_ in types]
    if not any(kind.collects for kind in kinds):
        revenue = {}  # no policy of the run is a tax: this is not a tax of 0
    # What households gain is what the State loses, and the other way round.
    balance: dict[int, float] = defaultdict(float)
    for row in rows:
        effect = row.pop("total_effect")
        if row.get("decile") != 0:  # it stands for the others together
            balance[row["year"]] -= effect
    law_rate = current_law_rate(result.manifest.assumptions)
    return IndicatorResponse(
        indicator_type="effects",
        data={
            **{key: [row[key] for row in rows] for key in rows[0]},
            "revenue": [revenue.get(row["year"]) for row in rows],
            **_spending([paid[row["year"]] for row in rows], payers),
            "budget": [balance[row["year"]] for row in rows],
        },
        metadata={
            "population_name": metadata.population_name or metadata.population_id,
            "population_years": about.get("years") or [],
            # Without weights, revenue covers the rows of the file, not a country.
            "weighted": not groups["households"].equals(groups["rows"].cast("double")),
            "unit": unit_of(groups.column_names),
            "tenths_by": tenths_by(groups.column_names),
            "group_by": body.group_by,
            "group_columns": [
                {"name": name, "meaning": meaning(name), "labels": about.get("values", {}).get(name, {})}
                for name in group_columns(result.kept.schema)
            ],
            "keep": "groups" if result.panel_output is None else "households",
            "policy_types": types,
            "policy_names": [kind.name for kind in kinds],
            "payments": [
                {"column": f"paid_{type_}", "name": gives.name}
                for type_ in payers
                if (gives := POLICIES[type_].gives)
            ],
            "law_names": [kind.law.name for kind in kinds if kind.law],
            "compared_with": comparison_point(result.manifest.assumptions),
            "current_law_rate": law_rate,
            "investment_decisions": recorded_investment(result.manifest.assumptions) is not None,
            "official_cost": _official_cost(metadata, -balance[rows[0]["year"]]),
            "energy_voucher": _about_vouchers(about, metadata) if "entitled" in rows[0] else None,
        },
        warnings=_not_by(about, body.group_by) if "entitled" in rows[0] else [],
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
    return {"amount": official.amount, "gap": cost / official.amount - 1, "source": official.source}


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


def _not_by(recipe: dict[str, Any], columns: list[str]) -> list[Text]:
    """Warn when the groups of these columns say nothing about who is entitled to a voucher."""
    if not {*columns} & {*recipe.get("energy_voucher", {}).get("not_by", [])}:
        return []
    return [
        Text(
            "Energy voucher: do not conclude on who is entitled to it in these groups. In a tenth, this "
            "population gives them all the same tax incomes.",
            "Chèque énergie : ne concluez pas sur ceux qui y ont droit dans ces groupes. Dans un dixième, "
            "cette population leur donne à tous les mêmes revenus fiscaux.",
        )
    ]


@router.post("/investment", response_model=IndicatorResponse)
def read_investment(
    body: IndicatorRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> IndicatorResponse:
    """Cars and heating systems of households each year, in %, with the policies and with today's law."""
    from reformlab.investment import assumptions_of, read_decision, recorded_investment

    metadata_of(body.run_id, store)
    result = result_of(body.run_id, cache, store)
    recorded = recorded_investment(result.manifest.assumptions)
    if recorded is None:
        raise Refusal(
            _NO_EQUIPMENT,
            Text(
                "Households bought nothing: it was run without these purchases",
                "Les ménages n'ont rien acheté : elle a été lancée sans ces achats",
            ),
            Text(
                "Turn on the purchases in the scenario, then run it again",
                "Activez les achats dans le scénario, puis relancez-la",
            ),
        )
    if "decisions" not in recorded:
        raise Refusal(_NO_EQUIPMENT, _OLDER_VERSION, RUN_AGAIN)
    rows: list[dict[str, Any]] = []
    for year, equipment in recorded["equipment"].items():
        for name, shares in equipment.items():
            percent = {key: np.multiply(share, 100).tolist() for key, share in shares.items()}
            for key in ("policies", "current_law"):
                by_tenth = percent.pop(f"{key}_by_tenth")
                percent |= {f"{key}_d{tenth}": share for tenth, share in enumerate(by_tenth, start=1)}
            rows.append({"equipment": name, "year": int(year), **percent})
    return IndicatorResponse(
        indicator_type="investment",
        data={key: [row[key] for row in rows] for key in rows[0]},
        metadata={
            "current_law_rate": recorded["current_law_rate"],
            "assumptions": assumptions_of([read_decision(written) for written in recorded["decisions"]]),
            "reading": "lowest and highest: one documented value changed at a time",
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
    from reformlab.computation.tax_sensitivity import tax_reform_sensitivity
    from reformlab.governance.hashing import hash_file
    from reformlab.indicators import payments
    from reformlab.indicators.groups import DECILE, put_together
    from reformlab.indicators.groups import years as years_of
    from reformlab.interfaces.api import load_population
    from reformlab.investment import recorded_investment, recorded_run
    from reformlab.population.library import BEST_DOCUMENTED
    from reformlab.population.table import PopulationError
    from reformlab.templates.current_law import comparison_point, recorded_law
    from reformlab.templates.household_policies import POLICIES
    from reformlab.templates.policy_format import policy_from_dict
    from reformlab.templates.schema import CarbonTaxParameters, PolicyConfig, TaxBenefitParameters
    from reformlab.templates.sensitivity import (
        SENSITIVITY_FILE,
        concerning,
        household_sensitivity,
        load_variants,
    )

    metadata = metadata_of(body.run_id, store)
    result = result_of(body.run_id, cache, store)
    if kept := store.load_range(body.run_id):
        return IndicatorResponse.model_validate_json(kept)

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
    try:
        data_path = library.find(metadata.population_id or "").data_path
    except PopulationError as exc:
        raise unavailable(
            exc.why, Text("Put the population back, then try again", "Remettez la population, puis réessayez")
        ) from exc
    variants_path = data_path.parent / SENSITIVITY_FILE
    if not variants_path.exists():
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
                "The population file is not the one this run used, so the range would not match it",
                "Le fichier de la population n'est plus celui de cette simulation : la fourchette n'y "
                "correspondrait pas",
            )
        )

    years = range(metadata.start_year, metadata.end_year + 1)
    reference = recorded_law(result.manifest.assumptions)
    recorded_decisions = recorded_investment(result.manifest.assumptions)
    if recorded_decisions and "decisions" not in recorded_decisions:
        raise unavailable(_OLDER_VERSION)
    try:
        population = load_population(data_path).tables["default"]
        variants = load_variants(variants_path)
        if reforms:  # always alone
            reform = PolicyConfig(reforms[0], metadata.template_name or "")
            groups = put_together(result.by_group(), "year", DECILE)
            outcomes = {
                year: tax_reform_sensitivity(get_adapter(), data_path.parent, reform, year, variants, of_year)
                for year, of_year in years_of(groups)
            }
        elif recorded_decisions:
            taxes = [policy for policy in policies if isinstance(policy, CarbonTaxParameters)]
            run = recorded_run(recorded_decisions, population, taxes, years)
            outcomes = run.sensitivity(concerning(variants, taxes), reference)
        else:
            variants = concerning(variants, policies)
            if not variants:
                raise unavailable(
                    Text(
                        "This population gives no other value for what decides the amounts of these policies",
                        "Cette population ne donne pas d'autre valeur pour ce qui décide des montants de ces "
                        "politiques",
                    ),
                    Text(
                        f"Choose the population {POPULATION.en}",
                        f"Choisissez la population {POPULATION.fr}",
                    ),
                )
            made_again = {
                name: load_population(data_path.parent / name).tables["default"]
                for name in {variant.data for variant in variants} - {""}
            }
            outcomes = household_sensitivity(
                population, policies, years, variants, reference=reference, made_again=made_again
            )
    except (ValueError, KeyError, PopulationError) as exc:
        fix = Text(
            f"Correct the population or its {SENSITIVITY_FILE}",
            f"Corrigez la population ou son fichier {SENSITIVITY_FILE}",
        )
        raise unavailable(said(exc), fix) from exc
    rows: list[dict[str, Any]] = []
    for year in years:
        for outcome in outcomes[year]:
            rows.append(
                {
                    "year": year,
                    "variant": outcome.variant.name,
                    "label": outcome.variant.label,
                    "source": outcome.variant.source,
                    "revenue": outcome.revenue,
                    "budget": outcome.budget,
                    "entitled_households": outcome.entitled_households,
                    "mean_tax": outcome.mean_tax,
                    "mean_effect_d0": outcome.mean_effect,
                    **{f"mean_tax_d{i}": tax for i, tax in enumerate(outcome.mean_tax_by_decile, 1)},
                    **{f"mean_effect_d{i}": gain for i, gain in enumerate(outcome.mean_effect_by_decile, 1)},
                }
            )

    # The policies that pay are those of the run itself: a tax that gives nothing back is not one of them
    payers = payments(result.by_group()).column_names[1:]
    paid = [outcome.paid for year in years for outcome in outcomes[year]]
    answer = IndicatorResponse(
        indicator_type="sensitivity",
        data={**{key: [row[key] for row in rows] for key in rows[0]}, **_spending(paid, payers)},
        metadata={
            "population_id": metadata.population_id,
            "compared_with": comparison_point(result.manifest.assumptions),
            "reading": "range of sensitivity to documented inputs, not a confidence interval",
        },
        warnings=[],
    )
    try:
        store.save_range(body.run_id, answer.model_dump_json())
    except OSError:  # a full disk does not lose the answer
        logger.exception("event=range_save_failed run_id=%s", body.run_id)
    return answer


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
