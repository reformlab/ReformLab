# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""An assistant tries policies through the MCP server: a real client, the real server, no mock."""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any

import anyio
import pytest
from fastapi.testclient import TestClient
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

import reformlab.server.routes.templates as templates
from reformlab.server.mcp import MAX_COMBINATIONS, mcp

pytestmark = pytest.mark.usefixtures("api")

_FUELS = ["transport_fuel", "heating_fuel", "natural_gas"]
_PARAMETERS = {"covered_categories": _FUELS, "rate_schedule": 100}
_TAX = {"policy": "carbon_tax", "name": "tax", "parameters": _PARAMETERS}
_STUDY = {"population": "fr-types-2019", "policies": [_TAX], "start_year": 2026}


def _call(tool: str, server: Any = mcp, **arguments: Any) -> Any:
    """Return what the assistant reads: an answer, or the words of a refusal."""

    async def call() -> Any:
        async with Client(server) as client:
            answer = await client.call_tool(tool, arguments)
            return answer.content[0].text if answer.is_error else answer.structured_content

    return anyio.run(call)


def test_the_figures_are_those_of_the_screen_and_both_see_the_same_runs(api: TestClient) -> None:
    row = _call("simulate", **_STUDY)["runs"][0]
    ours = _call("read_run", run_id=row["run_id"], group_by="heating")

    policy = {"name": "tax", "policy_type": "carbon_tax"} | _PARAMETERS | {"rate_schedule": {"2026": 100}}
    request = {"portfolio_name": "On screen", "policies": [policy], "population_id": "fr-types-2019"}
    run = api.post("/api/runs", json=request | {"start_year": 2026, "end_year": 2026}).json()["run_id"]
    effects = api.post("/api/indicators/effects", json={"run_id": run}).json()["data"]
    heating = api.post("/api/indicators/effects", json={"run_id": run, "group_by": "heating"}).json()["data"]
    variants = api.post("/api/indicators/sensitivity", json={"run_id": run}).json()["data"]

    budgets = [effects["budget"][0], min(variants["budget"]), max(variants["budget"])]
    poorest = [effects["mean_effect"][1], min(variants["mean_effect_d1"]), max(variants["mean_effect_d1"])]
    assert row["budget"] == [round(value / 1e6) for value in budgets]
    assert row["effects"]["1"] == [round(value) for value in poorest]
    assert {name: group["mean_effect"] for name, group in ours["groups"]["results"].items()} == {
        name: round(value) for name, value in zip(heating["heating"], heating["mean_effect"], strict=True)
    }

    assert {run, row["run_id"]} == {one["run_id"] for one in _call("list_runs")["runs"]}
    assert {run, row["run_id"]} == {one["run_id"] for one in api.get("/api/results").json()}


def test_one_call_tries_every_combination_and_reports_what_is_done() -> None:
    done = []

    async def sweep() -> Any:
        async def progress(number: float, total: float | None, message: str | None) -> None:
            done.append((number, total))

        async with Client(mcp) as client:
            vary = {"tax.rate_schedule": [60, 100], "tax.redistribution_type": ["", "lump_sum"]}
            arguments = _STUDY | {"vary": vary, "tenths": [1]}
            return await client.call_tool("simulate", arguments, progress_callback=progress)

    answer = anyio.run(sweep).structured_content
    runs = {(run["tax.rate_schedule"], run["tax.redistribution_type"]): run for run in answer["runs"]}

    assert done == [(1, 4), (2, 4), (3, 4), (4, 4)]
    # What the State keeps goes with the rise above 44.6 EUR. Paid back, it keeps nothing at any rate.
    assert runs[100, ""]["budget"][0] / runs[60, ""]["budget"][0] == pytest.approx(55.4 / 15.4, rel=0.01)
    assert runs[100, "lump_sum"]["budget"] == runs[60, "lump_sum"]["budget"]
    assert runs[100, "lump_sum"]["effects"]["1"][0] > 0 > runs[100, ""]["effects"]["1"][0]
    assert sum("not a confidence interval" in limit for limit in answer["limits"]) == 1


def test_a_policy_can_be_left_out_of_some_combinations() -> None:
    law = _TAX | {"name": "law", "parameters": _PARAMETERS | {"rate_schedule": 44.6}}
    vary = {"tax": [True, False], "tax.rate_schedule": [10, 20]}
    runs = _call("simulate", **_STUDY | {"policies": [law, _TAX], "vary": vary})["runs"]
    tried = [(run["tax"], run.get("tax.rate_schedule")) for run in runs]
    assert tried == [(True, 10), (True, 20), (False, None)]  # without the tax, its rate changes nothing
    assert runs[2]["budget"] == [0, 0, 0]


def test_a_sweep_can_be_stopped_and_keeps_what_is_done() -> None:
    async def stop_after_the_first() -> None:
        async with Client(mcp) as client:
            with anyio.CancelScope() as scope:

                async def progress(number: float, total: float | None, message: str | None) -> None:
                    scope.cancel()

                arguments = _STUDY | {"vary": {"tax.rate_schedule": list(range(40, 90))}}
                await client.call_tool("simulate", arguments, progress_callback=progress)
            await anyio.sleep(0.5)

    anyio.run(stop_after_the_first)
    assert 1 <= len(_call("list_runs", limit=100)["runs"]) < 10


def test_a_policy_that_becomes_ready_appears_without_code_here(monkeypatch: pytest.MonkeyPatch) -> None:
    before = _call("list_policies_and_populations")
    monkeypatch.setattr(templates, "LIVE_READY_TYPES", {"carbon_tax", "subsidy"})
    after = _call("list_policies_and_populations")

    assert set(before["policies"]) == {"carbon_tax"}
    assert set(after["policies"]) == {"carbon_tax", "subsidy"}
    assert after["policies"]["subsidy"]["about"] and after["policies"]["subsidy"]["examples"]


def test_a_mistake_is_refused_with_its_reason_before_anything_runs() -> None:
    too_many = {"tax.rate_schedule": list(range(MAX_COMBINATIONS + 1))}
    misspelt = _TAX | {"parameters": {"covered_category": _FUELS}}
    refused = {
        "61 combinations are too many": {"vary": too_many},
        "There is no parameter with this name": {"policies": [misspelt]},
        "`vary` cannot try 'taxe.rate_schedule'": {"vary": {"taxe.rate_schedule": [1]}},
        "There is no population called": {"population": "fr-2050"},
        "The table cannot be saved": {"save_table": "../../table"},
    }
    for words, change in refused.items():
        answer = _call("simulate", **_STUDY | change)
        assert words in answer
        assert all(part in answer for part in ("what: ", "why: ", "fix: "))
    assert _call("list_runs")["runs"] == []


def test_a_combination_that_cannot_be_computed_does_not_stop_the_others() -> None:
    fuels = {"tax.covered_categories": [["coal"], _FUELS]}
    coal, usual = _call("simulate", **_STUDY, vary=fuels)["runs"]
    assert "coal" in coal["refused"]
    assert usual["budget"][0] > 0


def test_the_whole_table_goes_to_a_new_file() -> None:
    study = _STUDY | {"end_year": 2027, "vary": {"tax.rate_schedule": [60, 100]}, "save_table": "rates"}
    path = Path(_call("simulate", **study)["table"])
    with path.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 2 * 2 * 11  # rates, years, all households and ten tenths
    assert float(rows[0]["budget_lowest"]) < float(rows[0]["budget"]) < float(rows[0]["budget_highest"])
    assert "cannot be saved" in _call("simulate", **study)


def test_the_command_talks_to_the_program_that_starts_it(tmp_path: Path) -> None:
    """Nothing else than the protocol may be printed: one stray line would break the connection."""
    root = Path(__file__).resolve().parents[2]
    command = StdioServerParameters(
        command=sys.executable, args=["-m", "reformlab.server.mcp"], cwd=root, env={"HOME": str(tmp_path)}
    )
    assert _call("simulate", stdio_client(command), **_STUDY)["runs"][0]["budget"][0] > 0
    assert list((tmp_path / ".reformlab/results").iterdir())
