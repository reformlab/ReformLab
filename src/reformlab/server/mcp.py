# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""MCP server: an assistant such as Claude tries combinations of policies, and explains the results.

It computes nothing itself. Its tools call the functions behind the routes of the HTTP server, so the
figures are those of the screen, and both share one folder of runs. Whoever starts it is the user: there is
no password, and nothing listens on the network. It deletes nothing.

Start it with ``reformlab-mcp``. ``docs/src/content/docs/mcp.mdx`` says how to connect an assistant.
"""

from __future__ import annotations

import csv
import functools
import inspect
import itertools
import json
import math
import re
import sys
from collections.abc import Awaitable, Callable, Iterable
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

import anyio.to_thread
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from reformlab import __version__
from reformlab.interfaces.api import ScenarioConfig, resolve_policy
from reformlab.investment import (
    INVESTMENT_DECISIONS,
    Decision,
    list_examples,
    load_decisions,
    load_example,
    read_decision,
    reader,
    values_of,
)
from reformlab.orchestrator.runner import years_kept
from reformlab.population import pipeline
from reformlab.population.pipeline.add import Link
from reformlab.population.pipeline.description import WORDS
from reformlab.population.pipeline.steps import Start
from reformlab.server.dependencies import (
    get_population_library,
    get_result_cache,
    get_result_store,
    result_of,
)
from reformlab.server.making import example, inputs_of, read_sent
from reformlab.server.models import (
    ComparedLine,
    GroupBy,
    PopulationLibraryItem,
    PortfolioPolicyRequest,
    ResultListItem,
    RunRequest,
    wrong_fields,
)
from reformlab.server.reading import (
    AID,
    DECILE,
    EVERYONE,
    IN_EUR,
    Answer,
    Reading,
    aid,
    causes_of_range,
    choices,
    english,
    equipment,
    equipment_by_group,
    read,
    received,
    recipe_of,
)
from reformlab.server.routes.making import make
from reformlab.server.routes.populations import list_populations
from reformlab.server.routes.results import list_results
from reformlab.server.routes.runs import group_columns, memory_check, simulate_and_save
from reformlab.server.routes.templates import list_templates
from reformlab.templates.current_law import ComparisonPoint, comparison_entry, law_in_force
from reformlab.templates.policy_format import policy_to_dict
from reformlab.templates.schema import parameters_class
from reformlab.templates.sensitivity import SENSITIVITY_FILE
from reformlab.text import Refusal, Text

MAX_COMBINATIONS = 60
MAX_SECONDS = 300  # then no other combination starts. An income tax reform and its range take about 35 s
MAX_ROWS_KEPT = 500_000  # population x years x combinations: above it, runs keep groups, not each row
_GROUP_BY = "'decile' (tenths), a column of the population, or several to cross them: ['decile', 'heating']"
_ONE_BY_ONE = anyio.CapacityLimiter(1)  # even when the assistant asks for several at once


class _Server(MCPServer[Any]):
    """The assistant reads why a call is refused, and can correct it. No argument is left out silently."""

    async def call_tool(self, name: str, arguments: Answer, context: Context[Any, Any] | None = None) -> Any:
        known = {tool.name: list(tool.input_schema["properties"]) for tool in await self.list_tools()}
        try:
            if unknown := [one for one in arguments if one not in known.get(name, arguments)]:
                fix = f"Its arguments are {', '.join(known[name])}" if known[name] else "Give no argument"
                raise _refusal(f"{name} cannot be called", f"It has no argument '{unknown[0]}'", fix)
            return await super().call_tool(name, arguments, context)
        except (Refusal, ToolError) as exc:
            refused = exc if isinstance(exc, Refusal) else exc.__cause__
            if isinstance(refused, ValidationError):
                refused = wrong_fields(refused.errors())
            if isinstance(refused, Refusal):
                raise ToolError(_words(refused)) from exc
            raise


mcp = _Server(
    "reformlab",
    version=__version__,
    log_level="WARNING",
    instructions=(
        "ReformLab simulates what a public policy changes for French households and for the State, on public "
        "data. Start with list_policies_and_populations, then simulate: one call tries many combinations. "
        "read_run and explain_run say more about one of them.\n"
        "Effects are the difference with the law in force, unless you choose otherwise, and the policies you "
        "give replace that law. A figure is [result, lowest, highest]: always give this range with the "
        "result. A single number has no range. Say the `limits` once in your answer. The results are orders "
        "of magnitude, not a forecast. Never fill a gap with a figure of your own: say what is missing.\n"
        "An aid for something that households buy is the policy purchase_aid: it changes a value of a "
        "decision, such as solar_panels. describe_decision shows how to write another decision.\n"
        "Another place or year: describe_population shows how to make its households from published tables.\n"
        "`unit` says what a population counts: households, or tax_households, the persons on one tax "
        "declaration. Say it in your answer, never one for the other. `tenths_by` says what sorts them.\n"
        "Runs stay on this computer, and the user finds them on the screen of ReformLab."
    ),
)


class Policy(BaseModel):
    """A policy to simulate."""

    model_config = ConfigDict(extra="forbid")

    policy: str = Field(description="A type, such as 'carbon_tax', or the id of an example to start from")
    name: str = Field("", pattern="^[^.]*$", description="Short name, used in `vary`. `policy` by default")
    parameters: dict[str, Any] = Field(
        {},
        description="Values by name. The others stay as in the example, or as in the law for a reform. "
        "`changes.first_rate` is one value inside `changes`. `rate_schedule` can be one number for all years",
    )


def _tool[**Given](title: str, reads: bool = True) -> Callable[..., Callable[Given, Awaitable[Answer]]]:
    """Make a tool of a function."""

    def register(function: Callable[Given, Awaitable[Answer]]) -> Callable[Given, Awaitable[Answer]]:
        @functools.wraps(function)
        async def answer(*args: Given.args, **kwargs: Given.kwargs) -> Answer:
            return dict(english(await function(*args, **kwargs)))

        hints = ToolAnnotations(read_only_hint=reads, destructive_hint=False, open_world_hint=False)
        return mcp.tool(title=title, annotations=hints)(answer)

    return register


def _refusal(what: str, why: str, fix: str) -> Refusal:
    return Refusal(Text.same(what), Text.same(why), Text.same(fix))


def _words(refusal: Refusal) -> str:
    return f"what: {refusal.what}\nwhy: {refusal.why}\nfix: {refusal.fix}"


@_tool("What can be simulated")
async def list_policies_and_populations() -> Answer:
    """List the policies that can be simulated, the law in force, and the populations. Call this first.

    A policy says what its parameters mean, their units and possible values, and gives examples to start
    from. `changes` lists the values that a reform can change by name, with the one of the law (`in_force`).
    A population says whom it describes, and the columns that can group its results (`group_by`). `decisions`
    are what its households can decide. `can_change` lists what a `purchase_aid` can change in a decision,
    with its value today. `decision_examples` can be used with a population that has the columns they read.
    """
    policies: dict[str, Answer] = {}
    for item in (await list_templates())["templates"]:
        about = inspect.getdoc(parameters_class(item.type)) or ""
        policy: Answer = {"about": about.replace("``", "`"), "examples": []}
        if item.parameters:
            left_out = {"group", "percent", "source"}
            policy["changes"] = [one.model_dump(exclude=left_out) for one in item.parameters]
            policy["source_of_law"] = [*dict.fromkeys(one.source for one in item.parameters)]
        given = {name: value for name, value in item.default_policy.items() if value not in ((), [], {}, "")}
        example = {"id": item.id, "about": item.description, "years": [item.start_year, item.end_year]}
        policies.setdefault(item.type, policy)["examples"].append(example | {"parameters": given})
    law = comparison_entry(law_in_force(policies, [date.today().year]))
    library = get_population_library()
    return {
        "policies": policies,
        "law_in_force": {**law["value"]["laws"], "source": law["source"]},
        "populations": [await _population(item) for item in list_populations(library)["populations"]],
        "decision_examples": _decisions([read_decision(load_example(name)) for name in list_examples()]),
    }


def _decisions(decisions: Iterable[Decision]) -> Answer:
    left_out = {"name", "role", "source"}
    return {
        decision.id: {
            "about": decision.name,
            "can_change": {
                entry["name"]: {key: entry[key] for key in entry.keys() - left_out}
                for entry in decision.changeable
            },
        }
        for decision in decisions
    }


async def _population(item: PopulationLibraryItem) -> Answer:
    kept = {"id", "name", "description", "years", "rows", "warnings", "problem"}
    about = item.model_dump(include=kept, exclude_none=True)
    if item.problem:
        return about
    folder = get_population_library().find(item.id).data_path.parent
    return about | {
        f"{item.unit}s": item.households,
        "checks_passed": f"{item.checks_passed} of {item.checks_total}",
        "group_by": {
            column.name: {"about": column.meaning, "values": column.values}
            for column in (await group_columns(item.id)).columns
        },
        "has_range": (folder / SENSITIVITY_FILE).exists(),
        "decisions": _decisions(load_decisions(folder)),
    }


@_tool("Read a decision of households")
async def describe_decision(
    decision: Annotated[str, Field(description="Id of an example, or of a decision of the population")],
    population: Annotated[str, Field(description="Id of a population, for one of its decisions")] = "",
) -> Answer:
    """Give a decision in full, and the format of all decisions: to write another one for `simulate`.

    Every number has a unit and a source. When there is no source, say that it is an assumption.
    """
    known = {}
    if population:
        folder = get_population_library().find(population).data_path.parent
        known = {one.id: dict(one.written) for one in load_decisions(folder)}
    written = known.get(decision) or load_example(decision)
    return {"format": inspect.getdoc(reader), "decision": written}


@_tool("Read what makes a population")
async def describe_population(
    population: Annotated[
        str, Field(description="Id of a population made here. By default, an example")
    ] = "",
) -> Answer:
    """Give the description and the tables that make a population, and their format: to write another one.

    ReformLab makes households from published tables, for a place or a year that no population describes.
    Every table has a source, and every number a source or a reason, with its range.
    """
    library = get_population_library()
    sent = inputs_of(library.find(population)) if population else example()
    words = {"start": Start, **WORDS, "link": Link}
    return {
        "format": inspect.getdoc(pipeline),
        "words": {word: inspect.getdoc(step) for word, step in words.items()},
        "description": sent.description,
        "tables": sent.tables,
    }


@_tool("Make a population", reads=False)
async def make_population(
    description: Annotated[dict[str, Any], Field(description="As describe_population shows")],
    tables: Annotated[dict[str, str], Field(description="The CSV text of each table, by its name")],
    keep: Annotated[
        bool, Field(description="Put it in the library, to simulate on it. False: only try, and compare")
    ] = False,
) -> Answer:
    """Make households from published tables, and compare each figure of the tables with what they give.

    Give only figures that the user or a source gave you, never your own. Try first, correct, then keep.
    `closeness` says how many figures the households give back `within` so many points, or % for a mean.
    `used` false: a table kept aside, which says more on the quality. In `lines`: `published`, as the table
    writes it, then `obtained` from the households, in % of all of them (`count`), in % of each group
    (`share`) or in the unit of the amount (`mean`). `in_percent`: the published figure when it is brought to
    a total of 100 to be compared. When the table is in %, it means that a case is missing or counted twice.
    `pairs` says what links two columns: `seen` in a table, `estimated` from a source, `assumed`, or `apart`,
    when nothing says that they go together: do not read a result by such a pair. `id` is for simulate.
    """
    files = {"description.json": json.dumps(description), **tables}
    sent = read_sent((name, text.encode()) for name, text in files.items())
    library = get_population_library()
    made = await anyio.to_thread.run_sync(make, sent, keep, library, limiter=_ONE_BY_ONE)
    pairs: dict[str, list[str]] = {}
    for pair in made.pairs:
        pairs.setdefault(pair.known, []).append(" and ".join(pair.columns))
    return {
        "id": made.id if keep else None,
        "rows": made.rows,
        f"{made.unit}s": made.households,
        "closeness": [one.model_dump() for one in made.closeness],
        "tables": {
            one.table: {
                "about": one.about,
                "gives": one.gives,
                "used": one.used,
                "lines": {
                    str(line.case): {
                        "published": line.published,
                        "obtained": _short(line.obtained),
                    }
                    | _brought_to_100(line)
                    for line in one.lines
                },
            }
            | ({"no_household_has": one.absent} if one.absent else {})
            for one in made.tables
        },
        "pairs": pairs,
    }


ROUNDED = 0.1  # points: a table in % can add up to 99.9


def _brought_to_100(line: ComparedLine) -> dict[str, float | None]:
    changed = line.in_percent is not None and abs(line.in_percent - line.published) > ROUNDED
    return {"in_percent": _short(line.in_percent)} if changed else {}


def _short(number: float | None) -> float | None:
    return None if number is None else float(f"{number:.4g}")


@_tool("Simulate policies", reads=False)
async def simulate(
    ctx: Context[Any, Any],
    population: Annotated[str, Field(description="Id of a population")],
    start_year: Annotated[
        int, Field(description="From the first of the `years` of the population, such as 2026")
    ],
    policies: Annotated[
        list[Policy],
        Field(
            description="Simulated together: their amounts add up. None: the law stays, and `decisions` say "
            "what households then do"
        ),
    ] = [],  # noqa: B006
    end_year: Annotated[int | None, Field(description="By default, the first year only")] = None,
    step_years: Annotated[
        Literal[1, 2, 5, 10],
        Field(
            description="Keep the results of one year in so many, and of the last one: lighter over many "
            "years. Households decide every year all the same, so the results of these years do not change"
        ),
    ] = 1,
    vary: Annotated[
        dict[str, Annotated[list[Any], Field(min_length=1)]],
        Field(
            description="Values to try, in every combination. A key is `name.parameter`, with the names of "
            "`parameters`, or `name` alone with [true, false], to try with and without it beside another "
            "policy. Example: {'tax.rate_schedule': [60, 80], 'cut.changes.first_rate': [0.1, 0.11], "
            "'aid.changes.small_aid': [0, 1000]}"
        ),
    ] = {},  # noqa: B006
    title: Annotated[str, Field(description="What is tried, for the list of runs on screen")] = "Assistant",
    group_by: Annotated[
        GroupBy,
        Field(
            description=f"{_GROUP_BY}. Above 500,000 rows in all, a run keeps nothing else for read_run than "
            "these columns and the tenths"
        ),
    ] = [DECILE],  # noqa: B006
    tenths: Annotated[
        list[Annotated[int, Field(ge=1, le=10)]],
        Field(description="Tenths shown, 1 has the lowest incomes"),
    ] = [1, 5, 10],  # noqa: B006
    compare_with: ComparisonPoint = "current_law",
    decisions: Annotated[
        list[str | dict[str, Any]],
        Field(
            description="What households decide during the years: ids of the `decisions` of the population "
            "or of `decision_examples`, or decisions that you write as describe_decision shows. Those that a "
            "`purchase_aid` changes are added"
        ),
    ] = [],  # noqa: B006
    save_table: Annotated[
        str,
        Field(description="Name of a new CSV file, to keep every year, group and range. Amounts are in EUR"),
    ] = "",
) -> Answer:
    """Simulate policies together, once or in many combinations, and compare them in the last year.

    One row per combination. `budget`: what the State gains in a year, in million EUR, net of what it pays
    back and of the taxes that the policies replace. `mean_effect` and `effects`: what a household, or a tax
    household, gains (+) or loses (-) in a year, in EUR, on average and by group. `winners_pct` and
    `losers_pct`: those who gain and those who lose more than one cent a year, in %. `entitled`: households
    that have a right to an energy voucher. A figure is [result, lowest, highest]. `official_cost`: what the
    State expected this very policy to cost.

    When households decide: `equipment` is what they own on 1 January, such as electric cars, in %, and the
    `effect` of the policies on it, in points. `choices` is what those who choose in the year do, in %, before
    the policies and after, and how many `more` take each option in the year. `aid_cost` is what the State
    pays more for the aid of these choices, already in `budget`. `aid_windfall` is how much more, at most,
    goes to those who would take the same option the same year anyway, and `aid_withdrawn` how much less goes
    to those who take the same all the same: a policy can do both, and the rest of `aid_cost` comes from those
    whose choice changes. `aid` gives them for each decision, with
    what others such as energy suppliers pay, which is not public money. `more` goes down once a policy has
    only brought forward what would have come later: read `more_so_far`, since the first year, and
    `cost_per_more`, the cost of each of these in EUR. Below 0, more is taken and the payer saves money. When
    `more_so_far` is below 0 too, it is what the payer saves for each one less. None: more is paid and
    nothing more is taken. It is higher over more years, when households would have bought later anyway.
    `aid_share_by_tenth` says who receives the aid of each payer, in %, from the lowest incomes, without a
    range: only the whole aid has one. An aid is never in `mean_effect` nor in the winners: those who
    receive it spend much more on what they choose.

    The range changes the same input in every combination: two ranges can overlap when one combination is
    better than the other whatever the input. After five minutes, the rest is in `not_tried`: call again.
    """
    found = get_population_library().find(population)
    last = start_year if end_year is None else end_year
    every_year = range(start_year, last + 1)
    names = [policy.name or policy.policy for policy in policies]
    parameters = [(name, policy.parameters) for name, policy in zip(names, policies, strict=True)]
    combinations = _combinations(parameters, vary)
    years = years_kept(start_year, last, step_years)
    rows = int(found.recipe["output"]["rows"]) * len(years) * len(combinations)
    asked = [
        (
            tried,
            RunRequest(
                portfolio_name=", ".join([title, *(f"{key} = {value}" for key, value in tried.items())]),
                policies=[
                    _policy(policy.model_copy(update={"parameters": kept[name]}), every_year)
                    for name, policy in zip(names, policies, strict=True)
                    if name in kept
                ],
                population_id=population,
                start_year=start_year,
                end_year=last,
                step_years=step_years,
                compare_with=compare_with,
                decisions=decisions,
                keep="households" if rows <= MAX_ROWS_KEPT else "groups",
                group_by=[column for column in group_by if column != DECILE],
            ),
        )
        for tried, kept in combinations
    ]
    size = await memory_check(asked[0][1])
    if size.should_warn:
        fix = "Simulate fewer years, or raise `step_years`"
        raise _refusal("There is not enough memory", str(size.message), fix)
    path = _table_path(save_table) if save_table else None
    runs: list[Answer] = []
    table: list[Answer] = []
    about: Answer = {}
    limits: dict[str, None] = {}
    end = anyio.current_time() + MAX_SECONDS
    for tried, request in asked:
        if runs and anyio.current_time() > end:
            break
        try:
            run = await anyio.to_thread.run_sync(_run, request, group_by, limiter=_ONE_BY_ONE)
        except Refusal as exc:
            if len(asked) == 1:
                raise
            runs.append(tried | {"refused": _words(exc)})
        else:
            everyone, groups = run.shown(last)
            told = ("budget", *AID, "mean_effect", "winners_pct", "losers_pct")
            row = {key: everyone[key] for key in (*told, "entitled") if key in everyone}
            row["effects"] = {
                name: group["mean_effect"]
                for name, group in groups.items()
                if group_by[0] != DECILE or int(name.partition(",")[0]) in tenths
            }
            if run.about["investment_decisions"]:
                row["equipment"] = equipment(run.id, last)
                row["choices"] = choices(run.id, last).get(EVERYONE, {})
                row["aid"] = aid(run.id, last)
                row["aid_share_by_tenth"] = {
                    payer: [group["share_pct"] for group in groups.values()]
                    for payer, groups in (received(run.id, last) if run.about["aid_paid_by"] else {}).items()
                }
            if "official_cost" in run.about:
                row["official_cost"] = run.about["official_cost"]
            runs.append(tried | {"run_id": run.id} | row)
            table += [tried | {"run_id": run.id} | row for row in run.rows]
            limits |= dict.fromkeys(run.limits)
            about = {key: run.about[key] for key in ("unit", "tenths_by", "compared_with")}
        await ctx.report_progress(len(runs), len(asked), str(request.portfolio_name))
    answer = {"year": last, **about, "runs": runs, "limits": [*limits]}
    if len(runs) < len(asked):
        answer["not_tried"] = [tried for tried, _ in asked[len(runs) :]]
    if path:
        _write_table(path, table)
        answer["table"] = str(path)
    return answer


@_tool("Read a run")
async def read_run(
    run_id: str,
    group_by: Annotated[GroupBy, Field(description=_GROUP_BY)] = [DECILE],  # noqa: B006
    year: Annotated[int | None, Field(description="Year of the groups, the last one by default")] = None,
) -> Answer:
    """Read the results of a run, made here or on the screen: totals of each year, and groups of one year.

    In million EUR a year, `revenue` is what the taxes collect, `spending` what all the policies pay to
    households, what a carbon tax gives back included, and `budget` what the State gains, compared with the
    law. `spending_by_policy` says what each of them pays: for the aid, all that the State pays with the
    policies, that of the law included. `budget_by_new_choices`, when there is one, is the part of `budget`
    that comes from a law that no policy replaces: homes that leave gas pay less of the tax in force. Other
    amounts are in EUR a year for one household, or tax household.
    Winners and losers are those who gain or lose more than one cent a year. `entitled`: those who have a
    right to an energy voucher. A figure is [result, lowest, highest].

    When households decide, `equipment`, `choices`, `aid` and the amounts named `aid_…` say the same as
    in simulate. `aid_received` says who receives the aid: for each payer and group, the amount and the
    households, with the policies and the change. `equipment_by_group` says what each group owns, in %, and
    the change in points, without a range. These two and `choices` are by group for one column, and by tenth
    when several are crossed.
    """
    run = await anyio.to_thread.run_sync(read, run_id, group_by, limiter=_ONE_BY_ONE)
    years = run.about["years"]
    year = years[-1] if year is None else year
    if year not in years:
        fix = "Choose one of them, or simulate other years"
        raise _refusal(f"This run has no year {year}", f"Its years are {', '.join(map(str, years))}", fix)
    return {
        **run.about,
        f"all_{run.about['unit']}": {one: run.shown(one)[0] for one in years},
        "groups": {"year": year, "by": group_by, "results": run.shown(year)[1]},
        **(_decided(run, year, group_by) if run.about["investment_decisions"] else {}),
        "limits": run.limits,
    }


def _decided(run: Reading, year: int, columns: list[str]) -> Answer:
    by = columns[0] if len(columns) == 1 else DECILE
    return {
        "equipment": equipment(run.id, year),
        "equipment_by_group": equipment_by_group(run.id, year, by),
        "choices": choices(run.id, year, by),
        "aid": aid(run.id, year),
        "aid_received": received(run.id, year, by) if run.about["aid_paid_by"] else {},
    }


@_tool("Explain a run")
async def explain_run(run_id: str) -> Answer:
    """Say what is behind a run: policies, comparison, causes of the range, assumptions, checks, sources.

    Longer than the other answers. Codes such as S9 name the entries of `sources`.
    """
    run = await anyio.to_thread.run_sync(read, run_id, [DECILE], limiter=_ONE_BY_ONE)
    manifest = result_of(run_id, get_result_cache(), get_result_store()).manifest
    recipe = recipe_of(run.about["population"])
    assumptions = {entry["key"].removeprefix("population."): entry["value"] for entry in manifest.assumptions}
    if bought := assumptions.get(INVESTMENT_DECISIONS):  # the values: read_run gives the shares
        shown = ("label", "value", "unit", "source")
        assumptions[INVESTMENT_DECISIONS] = [
            {key: entry[key] for key in shown} | {"range": tested}
            for entry, tested in values_of([read_decision(written) for written in bought["decisions"]])
        ]
    return {
        **run.about,
        "range": causes_of_range(run),
        "assumptions": assumptions,
        "checks": [
            {key: check[key] for key in ("name", "obtained", "unit", "source", "passed")}
            | {"our_other_calculation" if check.get("ours") else "published": check["published"]}
            for check in recipe.get("checks", [])
        ],
        "sources": {one["id"]: [one["title"], one["url"]] for one in recipe.get("sources", [])},
        "record": {"manifest_id": manifest.manifest_id, "data_sha256": manifest.data_hashes},
        "limits": run.limits,
    }


@_tool("List the runs")
async def list_runs(
    contains: Annotated[str, Field(description="Words of the title, to find a run")] = "", limit: int = 20
) -> Answer:
    """List the runs saved on this computer, by an assistant or on the screen, the last one first."""
    kept = {"run_id", "timestamp", "population_id", "start_year", "end_year", "status"}
    runs = [
        {"title": english(run.portfolio_name or run.template_name or "")}
        | (run.model_dump(include=kept) if run.problem is None else _unreadable(run))
        for run in await list_results(get_result_cache(), get_result_store())
    ]
    found = [run for run in runs if contains.lower() in run["title"].lower()]
    return {"runs": found[:limit], "not_shown": max(0, len(found) - limit)}


def _unreadable(run: ResultListItem) -> Answer:
    kept = {"run_id": run.run_id, "timestamp": run.timestamp, "problem": english(run.problem)}
    policies = [policy.model_dump() for policy in run.policies]
    return kept | ({"policies": english(policies)} if policies else {})


def _combinations(given: list[tuple[str, Answer]], vary: dict[str, list[Any]]) -> list[tuple[Answer, Answer]]:
    """Return the values tried in each combination, and the parameters that each policy then has.

    ``given`` has the name and the parameters of each policy.
    """
    names = [name for name, _ in given]
    if len(set(names)) < len(names):
        fix = "Give each policy its own `name`"
        raise _refusal("Two policies have the same name", f"The names are {', '.join(names)}", fix)
    for key, values in vary.items():
        name, _, parameter = key.partition(".")
        if name not in names or not (parameter or all(isinstance(value, bool) for value in values)):
            raise _refusal(
                f"`vary` cannot try '{key}'",
                f"A key is `name.parameter`, or `name` with true and false. The names are {', '.join(names)}",
                "Correct the key",
            )
    if (number := math.prod(map(len, vary.values()))) > MAX_COMBINATIONS:
        raise _refusal(
            f"{number} combinations are too many",
            f"One call tries {MAX_COMBINATIONS} at most",
            "Try fewer values first, then more of them around the best combination",
        )
    combinations: list[tuple[Answer, Answer]] = []
    for choice in itertools.product(*vary.values()):
        tried = dict(zip(vary, choice, strict=True))
        out = [name for name in names if tried.get(name) is False]
        # Without a policy, its parameters change nothing: they are not tried
        tried = {key: value for key, value in tried.items() if key in out or key.partition(".")[0] not in out}
        kept = {}
        for name, parameters in given:
            if name not in out:
                start = f"{name}."
                kept[name] = parameters | {
                    key.removeprefix(start): tried[key] for key in tried if key.startswith(start)
                }
        if (tried, kept) not in combinations:
            combinations.append((tried, kept))
    return combinations


def _policy(policy: Policy, years: range) -> PortfolioPolicyRequest:
    """Read a policy as the server and Python do, and write it as the screen sends it."""
    scenario = ScenarioConfig(
        template_name=policy.policy,
        policy=policy.parameters,
        start_year=years.start,
        end_year=years.stop - 1,
        policy_type=policy.policy,
    )
    read = resolve_policy(scenario)
    values = policy_to_dict(read)
    usual = {name: values.pop(name) for name in PortfolioPolicyRequest.model_fields if name in values}
    name = policy.name or policy.policy
    return PortfolioPolicyRequest(name=name, policy_type=read.policy_type, **usual, extra_params=values)


def _table_path(name: str) -> Path:
    """Return where to write a table: always a new file, in one folder beside the runs."""
    stem = name.removesuffix(".csv")
    path = get_result_store().folder.parent / "tables" / f"{stem}.csv"
    if not re.fullmatch(r"[\w-]+", stem) or path.exists():
        why = "The name can have letters, digits, - and _, and no other table can have it"
        raise _refusal(f"The table cannot be saved as '{name}'", why, "Give another name")
    return path


def _write_table(path: Path, rows: list[Answer]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", newline="", encoding="utf-8") as file:
        columns = dict.fromkeys(name for row in rows for name in row)
        writer = csv.DictWriter(file, columns)
        writer.writerow({name: f"{name}_eur" if name in IN_EUR else name for name in columns})
        writer.writerows(rows)


def _run(request: RunRequest, group_by: list[str]) -> Reading:
    return read(simulate_and_save(request, get_result_cache(), get_result_store()).run_id, group_by)


def main() -> None:
    """Start the server for the program that launched it, which talks to it on its standard streams."""
    if not get_population_library().ids():
        sys.exit(
            "ReformLab finds no population. Start it from its own folder, or give the full path of its "
            "folder `data` in REFORMLAB_DATA_DIR."
        )
    mcp.run()


if __name__ == "__main__":
    main()
