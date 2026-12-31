# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Simulation execution routes."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends

from reformlab.indicators.groups import check_group_by
from reformlab.server.dependencies import (
    ResultCache,
    get_adapter,
    get_policy_sets,
    get_population_library,
    get_result_cache,
    get_result_store,
)
from reformlab.server.models import (
    GroupColumn,
    GroupColumnsResponse,
    MemoryCheckResponse,
    NumberColumn,
    OptionCost,
    OptionItem,
    RunRequest,
    RunResponse,
)
from reformlab.server.routes.decisions import investment_run
from reformlab.server.routes.portfolios import build_policy_set, policy_items
from reformlab.text import Refusal, Text, Written

if TYPE_CHECKING:
    import pyarrow as pa

    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.interfaces.api import ScenarioConfig
    from reformlab.interfaces.result import SimulationResult
    from reformlab.investment import InvestmentRun
    from reformlab.population.library import Origin, Population
    from reformlab.server.result_store import ResultStore
    from reformlab.templates.portfolios.portfolio import PolicyPortfolio
    from reformlab.templates.schema import PolicyConfig

logger = logging.getLogger(__name__)

_TAX_IN_FORCE = Text("Carbon tax in force", "Taxe carbone en vigueur")

router = APIRouter()


@router.post("", response_model=RunResponse)
async def run_simulation(
    body: RunRequest,
    cache: ResultCache = Depends(get_result_cache),
    store: ResultStore = Depends(get_result_store),
) -> RunResponse:
    """Execute a simulation synchronously and return the result."""
    return simulate_and_save(body, cache, store)


def simulate_and_save(body: RunRequest, cache: ResultCache, store: ResultStore) -> RunResponse:
    """Run a simulation, and save it with its record. The MCP server calls it too.

    A run that is refused leaves nothing: the user reads why at once. One that fails is saved as such.

    Dispatch logic:
    - ``policies`` provided → simulate this set, saved or not; ``portfolio_name``
      is then only its name
    - ``portfolio_name`` alone → load this saved set and simulate all its policies
    - ``template_name`` provided → existing single-policy path
    - A set and a template provided → 422 error
    - Nothing but decisions → what households decide under the law in force
    """
    from reformlab.interfaces.api import run_policy_set, run_scenario, run_with_decisions

    population = get_population_library().find(body.population_id) if body.population_id else None
    population_path = population.data_path if population else None
    population_source = population.origin if population else None
    if body.group_by:
        check_group_by(_households(population_path), body.group_by)
    if population:
        _check_first_year(body.start_year, population)
    adapter = get_adapter()
    template_name = body.template_name or ""
    prepared = _prepare(body, population_path)
    policy_set, investment = prepared.policy_set, prepared.investment

    run_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc).isoformat()
    result: SimulationResult | None = None
    status, refused = "failed", False
    row_count = 0

    def simulate(adapter: ComputationAdapter) -> SimulationResult:
        if policy_set is None:
            return run_scenario(_scenario_config(body, population_path, population_source), adapter)
        return run_policy_set(
            policy_set,
            adapter,
            start_year=body.start_year,
            end_year=body.end_year,
            seed=body.seed,
            population_path=population_path,
            population_id=body.population_id,
            population_source=population_source,
        )

    try:
        if investment:
            result = run_with_decisions(
                simulate,
                investment,
                adapter,
                population_path=population_path,
                seed=body.seed,
            )
        else:
            result = _with_comparison(simulate(adapter), body, adapter, population_path)
        result = _with_groups(result, body)
        status = "completed" if result.success else "failed"
        row_count = result.kept.shape[0] if result.kept is not None else 0
    except Refusal as exc:
        refused = exc.status_code < 500
        raise
    finally:
        if not refused:
            _persist_run_outputs(
                store=store,
                body=body,
                run_id=run_id,
                started_at=started_at,
                finished_at=datetime.now(timezone.utc).isoformat(),
                template_name=template_name,
                result=result,
                status=status,
                row_count=row_count,
                prepared=prepared,
                population=population,
            )

    if investment and result:
        _save_what_households_decide(run_id, result, investment, store)

    if result is None:
        # Re-raise will have already propagated; this branch is unreachable
        # but satisfies type checker
        raise RuntimeError("Simulation failed with no result")  # pragma: no cover

    # The saved run leaves its households on disk. What could not be saved stays in memory.
    saved = store.load_from_disk(run_id)
    whole = saved is not None and (saved.panel_output is None) == (result.panel_output is None)
    cache.store(run_id, saved if saved is not None and whole else result)
    return _build_run_response(run_id, result, row_count, population_source)


def _validate_run_dispatch(body: RunRequest) -> None:
    """Validate request fields that depend on route-level dispatch semantics."""
    has_set = bool(body.portfolio_name) or body.policies is not None
    if has_set and body.template_name:
        raise Refusal(
            Text("Two things to simulate", "Deux choses à simuler"),
            Text(
                "The request gives a policy set (portfolio_name or policies) and a template (template_name)",
                "La demande donne un ensemble de politiques (portfolio_name ou policies) et un modèle "
                "(template_name)",
            ),
            Text("Give only one of them", "N'en donnez qu'un"),
        )
    if has_set or (body.decisions and not body.template_name):
        return
    if not body.policy and _policy_type(body.template_name or "") is None:
        name = body.template_name or ""
        raise Refusal(
            Text("No policy to simulate", "Aucune politique à simuler"),
            Text(
                f"No template is called '{name}', and no policy was given",
                f"Aucun modèle ne s'appelle « {name} », et aucune politique n'a été donnée",
            ),
            Text(
                "Pick a template from the catalogue, or give a policy",
                "Prenez un modèle du catalogue, ou donnez une politique",
            ),
            status_code=404,
        )


def _check_first_year(year: int, population: Population) -> None:
    """Refuse a year before the data: the figures would be those of the data, under another date."""
    if (first := min(population.recipe.get("years") or [year])) > year:
        raise Refusal(
            Text(f"The year {year} cannot be simulated", f"L'année {year} ne peut pas être simulée"),
            Text(
                f"The population '{population.id}' describes {first}, and nothing here says what came before",
                f"La population « {population.id} » décrit {first}, et rien ici ne dit ce qui précède",
            ),
            Text(f"Start in {first} or later", f"Commencez en {first} ou plus tard"),
        )


def _households(population_path: Path | None) -> pa.Table | None:
    """Return the table of households of a population."""
    from reformlab.interfaces.api import load_population

    return load_population(population_path).tables["default"] if population_path else None


def _single_policy(body: RunRequest) -> PolicyConfig:
    """Return the policy of a run that has no set: a template, or the parameters given."""
    from reformlab.interfaces.api import resolve_policy
    from reformlab.templates.packs import find_template
    from reformlab.templates.schema import PolicyConfig

    template = find_template(body.template_name or "")
    return PolicyConfig(resolve_policy(_scenario_config(body, None)), template.name if template else "")


def _scenario_config(
    body: RunRequest, population_path: Path | None, population_source: Origin | None = None
) -> ScenarioConfig:
    """Describe a run of one policy: the template, and the parameters that replace its own."""
    from reformlab.interfaces.api import ScenarioConfig

    return ScenarioConfig(
        template_name=body.template_name or "",
        policy=body.policy,
        start_year=body.start_year,
        end_year=body.end_year,
        population_path=population_path,
        seed=body.seed,
        population_id=body.population_id,
        population_source=population_source,
        policy_type=body.policy_type,
    )


def _with_comparison(
    result: SimulationResult,
    body: RunRequest,
    adapter: ComputationAdapter,
    population_path: Path | None,
) -> SimulationResult:
    """Say what the effects are compared with, and compute it when it is current law."""
    from reformlab.interfaces.api import compare_with_current_law
    from reformlab.templates.current_law import comparison_entry, comparison_point

    # A reform of the income tax comes with its comparison: the law of the year, whatever the choice
    if body.compare_with == "current_law" or comparison_point(result.manifest.assumptions) == "tax_law":
        return compare_with_current_law(result, adapter, population_path=population_path, seed=body.seed)
    assumptions = [*result.manifest.assumptions, comparison_entry()]
    return replace(result, manifest=replace(result.manifest, assumptions=assumptions))


def _with_groups(result: SimulationResult, body: RunRequest) -> SimulationResult:
    """Add the results by group, and leave out the households if the request says so."""
    from reformlab.interfaces.api import keep_groups
    from reformlab.interfaces.errors import SimulationError

    try:
        return keep_groups(result, body.keep, body.group_by)
    except SimulationError:
        if body.keep == "groups" or body.group_by:
            raise
        # A household without income, for example: the run is still there to read and to export.
        logger.info("event=no_groups", exc_info=True)
        return result


def _policy_type(template_name: str) -> str | None:
    """Return the policy type of a shipped template, None for any other name."""
    from reformlab.templates.packs import find_template

    template = find_template(template_name)
    if template is None:
        return None
    return template.policy.policy_type


def _persist_run_outputs(
    *,
    store: ResultStore,
    body: RunRequest,
    run_id: str,
    started_at: str,
    finished_at: str,
    template_name: str,
    result: SimulationResult | None,
    status: str,
    row_count: int,
    prepared: _Prepared,
    population: Population | None,
) -> None:
    """Persist run metadata and available artifacts without masking execution errors."""
    from reformlab.server.result_store import ResultMetadata

    try:
        store.save_metadata(
            run_id,
            ResultMetadata(
                run_id=run_id,
                timestamp=started_at,
                run_kind="portfolio" if prepared.policy_set else "scenario",
                template_name=template_name or None,
                policy_type=_policy_type(template_name) or body.policy_type,
                portfolio_name=body.portfolio_name,
                start_year=body.start_year,
                end_year=body.end_year,
                population_id=body.population_id,
                seed=body.seed,
                row_count=row_count,
                manifest_id=result.manifest.manifest_id if result else "",
                scenario_id=result.scenario_id if result else "",
                adapter_version=result.manifest.adapter_version if result else "unknown",
                started_at=started_at,
                finished_at=finished_at,
                status=status,
                policies=[item.model_dump() for item in policy_items(prepared.policies)],
                population_name=population.recipe["title"] if population else None,
                population_source=population.origin if population else None,
                keep=body.keep,
                investment_decisions=prepared.investment is not None,
                compare_with=body.compare_with,
            ),
        )
    except Exception:
        logger.exception("event=metadata_save_failed run_id=%s", run_id)

    if result is not None and result.panel_output is not None and body.keep == "households":
        try:
            store.save_panel(run_id, result.panel_output)
        except Exception:
            logger.exception("event=panel_save_failed run_id=%s", run_id)
    if result is not None and result.groups is not None:
        try:
            store.save_groups(run_id, result.groups)
        except Exception:
            logger.exception("event=groups_save_failed run_id=%s", run_id)
    if result is not None:
        try:
            store.save_manifest(run_id, result.manifest.with_integrity_hash().to_json())
        except Exception:
            logger.exception("event=manifest_save_failed run_id=%s", run_id)


def _save_what_households_decide(
    run_id: str, result: SimulationResult, investment: InvestmentRun, store: ResultStore
) -> None:
    """Save the choices and the range with the run: later, each of them would follow every household again."""
    from reformlab.server.routes.indicators import save_range

    try:
        store.save_choices(run_id, investment.choices_by_group())
        save_range(store.get_metadata(run_id), result, store, get_population_library(), investment)
    except Refusal as exc:  # nothing gives a range: the screen says why when somebody asks for it
        logger.info("event=no_range run_id=%s why=%s", run_id, exc)
    except Exception:
        logger.exception("event=choices_save_failed run_id=%s", run_id)


def _build_run_response(
    run_id: str,
    result: SimulationResult,
    row_count: int,
    population_source: Origin | None,
) -> RunResponse:
    """Build the stable API response for a completed run."""
    return RunResponse(
        run_id=run_id,
        success=result.success,
        scenario_id=result.scenario_id,
        years=sorted(result.yearly_states.keys()),
        row_count=row_count,
        manifest_id=result.manifest.manifest_id,
        population_source=population_source,
    )


def _requested_policy_set(body: RunRequest) -> PolicyPortfolio | None:
    """Return the policies composed on screen, or else the saved set the request names. None: a template."""
    if body.policies or (body.policies is not None and not body.decisions):  # an empty set is refused
        unnamed = Text("Unsaved policies", "Politiques non enregistrées")
        return build_policy_set(body.portfolio_name or unnamed, "", body.policies)
    if body.policies is None and body.portfolio_name:
        return get_policy_sets().get(str(body.portfolio_name))
    return None


def _requested_policies(body: RunRequest, policy_set: PolicyPortfolio | None) -> tuple[PolicyConfig, ...]:
    """Return the policies of a run. None at all: the law stays, and only what households decide goes on."""
    if policy_set:
        return policy_set.policies
    if body.decisions and not (body.template_name or body.policy):
        return ()
    return (_single_policy(body),)


@dataclass(frozen=True)
class _Prepared:
    """What a run has to compute.

    Attributes:
        policies: Those that the user asked for.
        policy_set: Those computed on the table of households. None: a single one, from a template.
        investment: What households decide. None: nothing.
    """

    policies: tuple[PolicyConfig, ...]
    policy_set: PolicyPortfolio | None
    investment: InvestmentRun | None = None


def _prepare(body: RunRequest, population_path: Path | None, with_range: bool = True) -> _Prepared:
    """Read the policies of a request, and leave to ``investment/`` those that change what households choose.

    When households decide, their energy changes what the carbon tax takes: without one among the policies,
    the tax in force stays, with and without the policies.
    """
    from reformlab.templates.current_law import current_law, law_replaced
    from reformlab.templates.policy_format import policy_to_dict
    from reformlab.templates.portfolios.portfolio import PolicyPortfolio
    from reformlab.templates.purchase_aid import changes_by_decision
    from reformlab.templates.schema import CarbonTaxParameters, PolicyConfig, PurchaseAidParameters

    _validate_run_dispatch(body)
    policy_set = _requested_policy_set(body)
    policies = _requested_policies(body, policy_set)
    changes = changes_by_decision(config.policy for config in policies)
    if not body.decisions and not changes:
        return _Prepared(policies, policy_set)

    computed = [config for config in policies if not isinstance(config.policy, PurchaseAidParameters)]
    years = range(body.start_year, body.end_year + 1)
    if not any(isinstance(config.policy, CarbonTaxParameters) for config in computed):
        if body.compare_with == "none":
            raise Refusal(
                Text("There is nothing to compare with", "Il n'y a rien à quoi comparer"),
                Text(
                    "Without a carbon tax among the policies, households decide with the one in force, and "
                    "its own effect would be counted",
                    "Sans taxe carbone parmi les politiques, les ménages décident avec celle en vigueur, et "
                    "son propre effet serait compté",
                ),
                Text("Compare with the law in force", "Comparez avec la loi actuelle"),
            )
        computed.append(PolicyConfig(current_law(years), _TAX_IN_FORCE))
    if policy_set is None and tuple(computed) != policies:
        policy_set = PolicyPortfolio(_name_of(policies), tuple(computed))
    elif policy_set:
        policy_set = replace(policy_set, policies=tuple(computed))
    simulated = [config.policy for config in computed]
    recorded = [{"policy_type": one.policy_type, "policy": policy_to_dict(one)} for one in simulated]
    reference = law_replaced(recorded, years) if body.compare_with == "current_law" else None
    investment = investment_run(
        body.decisions, changes, simulated, population_path, years, reference, with_range
    )
    return _Prepared(policies, policy_set, investment)


def _name_of(policies: Sequence[PolicyConfig]) -> Written:
    return policies[0].name if policies else _TAX_IN_FORCE


@router.post("/options", response_model=list[OptionItem])
def compare_options(body: RunRequest) -> list[OptionItem]:
    """Say what each option of each decision of a run costs those who choose in the first year.

    Today, and with the policies: a price, an aid, a bill that a carbon tax raises. Nothing is simulated.
    """
    path = get_population_library().find(body.population_id).data_path if body.population_id else None
    first_year = body.model_copy(update={"end_year": body.start_year})
    investment = _prepare(first_year, path, with_range=False).investment
    return [
        OptionItem(
            decision=offer.decision.id,
            way=offer.way.id,
            option=offer.option.id,
            deciders=offer.deciders,
            share=offer.share,
            today=OptionCost.model_validate(offer.today) if offer.today else None,
            with_policies=OptionCost.model_validate(offer.with_policies) if offer.with_policies else None,
        )
        for offer in (investment.offers() if investment else ())
    ]


@router.post("/concerned", response_model=list[int | None])
def count_concerned(body: RunRequest) -> list[int | None]:
    """Say how many households meet the conditions of each policy of a run in the first year.

    None for a type of policy without conditions. What a run would refuse is refused here.
    """
    from reformlab.data.weights import household_weights, numbers
    from reformlab.interfaces.api import load_population
    from reformlab.templates.household_policies import POLICIES

    population = get_population_library().find(body.population_id or "")
    _check_first_year(body.start_year, population)
    households = load_population(population.data_path)
    weights = household_weights(households.tables["default"])
    found: list[int | None] = []
    for config in build_policy_set("", "", body.policies or []).policies:
        counts = POLICIES[config.policy.policy_type].counts
        if counts:
            output = get_adapter().compute(households, config, body.start_year).output_fields
            found.append(round(float(weights @ numbers(output, counts[0].column))))
        else:
            found.append(None)
    return found


@router.get("/group-columns", response_model=GroupColumnsResponse)
async def group_columns(population_id: str) -> GroupColumnsResponse:
    """List the columns of a population that can group the results of a run, and those that hold numbers."""
    from reformlab.orchestrator.panel import kinds_of_household, meaning, numbers_of, values_of

    found = get_population_library().find(population_id)
    population, words = _households(found.data_path), found.recipe.get("values", {})
    assert population is not None
    columns = [
        GroupColumn(
            name=shown, meaning=meaning(name), values=values_of(population[name]), labels=words.get(name, {})
        )
        for shown, name in kinds_of_household(population).items()
    ]
    numbers = [
        NumberColumn(name=name, meaning=about, unit=unit)
        for name, (about, unit) in numbers_of(population).items()
    ]
    return GroupColumnsResponse(rows=population.num_rows, columns=columns, numbers=numbers)


@router.post("/memory-check", response_model=MemoryCheckResponse)
async def memory_check(body: RunRequest) -> MemoryCheckResponse:
    """Say whether a run would need more memory than the server has. Nothing is simulated."""
    from reformlab.interfaces.api import ScenarioConfig, check_memory_requirements
    from reformlab.population.table import PopulationError
    from reformlab.templates.purchase_aid import changes_by_decision

    # Resolve population path from population_id so memory estimate uses
    # the actual row count instead of the 100k default.
    population_path = None
    if body.population_id:
        try:
            population = get_population_library().find(body.population_id)
        except PopulationError:
            pass  # The run itself will say why; the estimate then takes the default size
        else:
            # Before the size: fewer years would not make this one possible
            _check_first_year(body.start_year, population)
            population_path = population.data_path

    scenario_config = ScenarioConfig(
        template_name="",  # The policy does not change the size of a run
        policy={},
        start_year=body.start_year,
        end_year=body.end_year,
        population_path=population_path,
    )

    policy_set = _requested_policy_set(body)
    aid = changes_by_decision(config.policy for config in policy_set.policies) if policy_set else {}
    result = check_memory_requirements(scenario_config, households_choose=bool(body.decisions or aid))

    return MemoryCheckResponse(
        should_warn=result.should_warn,
        estimated_gb=result.estimate.estimated_gb,
        available_gb=result.estimate.available_gb,
        message=result.message,
    )
