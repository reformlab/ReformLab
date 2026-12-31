# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A reform of family benefits from the request of the screen to its results, on six families made by hand.

The amounts by family are checked in ``tests/computation/test_family_benefits.py``. The real table of 2019 is
judged by ``validation/family_benefits_2019``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps
from reformlab.computation.openfisca_api_adapter import OpenFiscaApiAdapter
from reformlab.interfaces.api import create_adapter
from tests.acceptance.test_screen_answers import FIXTURES, check_recorded_answers
from tests.assistant import ask

SENT = json.loads((FIXTURES / "benefits-run.json").read_text(encoding="utf-8"))
YEAR = 3 * 411.92 + 9 * 413.16  # the monthly bases of the twelve months of 2019
# 0.40 instead of 0.32 for two children or more: a year for four families, six months for the twins of June
ALLOWANCES = [0.08 * YEAR, 0.08 * YEAR, 0, 0.08 * YEAR, 0.08 * 6 * 413.16, 0.08 * YEAR]
# 0.20 instead of 0.4165 for a child under 3: seven months for the one born in May 2019. For the twins of
# June, six months and two halves, as their parents are over the first ceiling
BABIES = [0, 0, (0.20 - 0.4165) * 7 * 413.16, 0, (0.20 - 0.4165) * 6 * 413.16, 0]
EACH = 1_000  # families that one row stands for
GAINS = [one + other for one, other in zip(ALLOWANCES, BABIES, strict=True)]


@pytest.fixture(scope="module")
def france() -> OpenFiscaApiAdapter:
    return create_adapter()


@pytest.fixture()
def server(
    api: TestClient, france: OpenFiscaApiAdapter, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> TestClient:
    """The server, with another value of what the six families declared for 2017: they have a range."""
    monkeypatch.setattr(deps, "_adapter", france)  # OpenFisca is loaded once for this file
    folder: Path = tmp_path / "uploaded/made-up-families"
    pq.write_table(pa.table({"income_2017": [120_000] * 6}), folder / "richer.parquet")
    text = {"en": "Made up: 120,000 EUR declared by each", "fr": "Inventé : 120 000 € déclarés par chacune"}
    variant = {"name": "richer", "label": text, "source": text, "data": "richer.parquet"}
    (folder / "sensitivity.json").write_text(json.dumps([variant]), encoding="utf-8")
    return api


def _run(api: TestClient, **change: Any) -> dict[str, Any]:
    answer = api.post("/api/runs", json=SENT | change)
    assert answer.status_code == 200, answer.text
    return {"run_id": answer.json()["run_id"]}


def test_a_user_changes_two_benefits_and_reads_who_gains_and_what_it_costs(server: TestClient) -> None:
    run = _run(server)
    effects = server.post("/api/indicators/effects", json=run).json()

    about, data = effects["metadata"], effects["data"]
    sorted_by = (about["unit"], about["tenths_by"], about["compared_with"])
    assert sorted_by == ("family", "declared_income", "law_before")
    assert about["official_cost"] is None
    assert -data["budget"][0] == pytest.approx(EACH * sum(GAINS), rel=1e-4)
    assert (data["households"][0], data["winners"][0], data["losers"][0]) == (6 * EACH, 4 * EACH, 2 * EACH)
    benefits = {
        one["name"]["fr"]: one["with_policy"] - one["by_law"] for one in about["family_benefits"]["benefits"]
    }
    assert benefits == {
        "Allocations familiales": pytest.approx(EACH * sum(ALLOWANCES), rel=1e-4),
        "Complément familial": 0,
        "Allocation de rentrée scolaire": 0,
        "Allocation de base de la Paje": pytest.approx(EACH * sum(BABIES), rel=1e-4),
    }
    # Over the second ceiling, a quarter of the allowances, and nothing for babies
    ranged = server.post("/api/indicators/sensitivity", json=run).json()["data"]
    assert ranged["variant"] == ["central", "richer"]
    assert -ranged["budget"][1] == pytest.approx(EACH * sum(ALLOWANCES) / 4, rel=1e-4)
    check_recorded_answers(server, "benefits-answers.json", run["run_id"])


def test_results_are_read_by_type_of_family_and_number_of_children(server: TestClient) -> None:
    for run in (_run(server), _run(server, keep="groups", group_by=["family_type", "children"])):
        means = {}
        for column in ("family_type", "children"):
            asked = run | {"group_by": [column]}
            effects = server.post("/api/indicators/effects", json=asked).json()["data"]
            means[column] = dict(zip(effects[column], effects["mean_effect"], strict=True))
        assert means["family_type"]["one parent"] == pytest.approx((GAINS[2] + GAINS[5]) / 2, abs=0.1)
        assert means["children"][3] == pytest.approx(GAINS[3], abs=0.1)
        assert means["children"][1] == pytest.approx(BABIES[2], abs=0.1)


def test_an_assistant_tries_two_amounts_and_never_calls_families_households(server: TestClient) -> None:
    reform = {"policy": "family_benefits", "name": "benefits", "parameters": {"changes": {"baby": 0.2}}}
    study = {"population": "made-up-families", "policies": [reform], "start_year": 2019}
    answer = ask("simulate", **study, vary={"benefits.changes.allowance_two_children": [0.32, 0.40]})

    assert (answer["unit"], answer["tenths_by"]) == ("families", "declared_income")
    kept, more = answer["runs"]
    assert (kept["mean_effect"][0], more["mean_effect"][0]) == (
        pytest.approx(sum(BABIES) / 6, abs=0.5),
        pytest.approx(sum(GAINS) / 6, rel=0.01),
    )
    read = ask("read_run", run_id=more["run_id"])
    assert read["all_families"]["2019"]["families"] == 6 * EACH
    assert "households" not in json.dumps(read | {"limits": []})


@pytest.mark.parametrize(
    ("change", "why", "fix"),
    [
        ({"population_id": "fr-types-2019"}, "the age of each child", "families with children"),
        ({"start_year": 2026, "end_year": 2026}, "those of 2019", "Simulate 2019 alone"),
    ],
)
def test_a_reform_that_cannot_be_computed_is_explained(
    server: TestClient, change: dict[str, Any], why: str, fix: str
) -> None:
    answer = server.post("/api/runs", json=SENT | change)

    assert answer.status_code == 422, answer.text
    assert why in answer.json()["why"]["en"]
    assert fix in answer.json()["fix"]["en"]


def test_a_gap_with_published_figures_stops_nothing_and_is_said_once(
    server: TestClient, tmp_path: Path
) -> None:
    path = tmp_path / "uploaded/made-up-families/recipe.json"
    recipe = json.loads(path.read_text(encoding="utf-8"))
    words = {name: {"en": name, "fr": name} for name in ("unit", "source", "explanation")}
    name = {"en": "Allowances: spending", "fr": "Allocations : dépense"}
    check = {"name": name, "obtained": 90, "published": 120, "tolerance": 0.05, "passed": False, **words}
    known = recipe | {"checks": [check | {"policy": "family_benefits"}]}
    gap = {"en": "A quarter is missing here.", "fr": "Il manque un quart ici."}
    reform = {"policy": "family_benefits", "parameters": {"changes": {"baby": 0.2}}}

    def said(content: dict[str, Any]) -> tuple[Any, list[Any], str]:
        path.write_text(json.dumps(content), encoding="utf-8")
        effects = server.post("/api/indicators/effects", json=_run(server)).json()
        about = effects["metadata"]["family_benefits"]
        told = ask("simulate", population="made-up-families", policies=[reform], start_year=2019)
        return about["gap"], [one["name"] for one in about["failed_checks"]], json.dumps(told)

    shown, checks, told = said(known)
    assert (shown, checks) == (None, [name])
    assert told.count("Allowances: spending: 90 here, 120 published") == 1

    shown, checks, told = said(known | {"family_benefits": {"gap": gap}})
    assert (shown, checks) == (gap, [])
    assert told.count(gap["en"]) == 1 and name["en"] not in told


def test_a_user_sends_their_own_table_of_families(server: TestClient, tmp_path: Path) -> None:
    table = (tmp_path / "uploaded/made-up-families/data.csv").read_bytes()
    sent = server.post("/api/populations/upload", files={"file": ("mine.csv", table)})
    assert (sent.status_code, sent.json()["unit"]) == (200, "family"), sent.text

    run = _run(server, population_id=sent.json()["id"])
    effects = server.post("/api/indicators/effects", json=run).json()
    assert -effects["data"]["budget"][0] == pytest.approx(EACH * sum(GAINS), rel=1e-4)
    refused = server.post("/api/indicators/sensitivity", json=run).json()
    assert "shipped with ReformLab" in refused["fix"]["en"]


def test_a_run_of_families_is_not_compared_with_a_run_of_households(server: TestClient) -> None:
    tax = {"name": "tax", "policy_type": "carbon_tax", "rate_schedule": {"2026": 44.6},
           "covered_categories": ["transport_fuel"]}  # fmt: skip
    years = {"start_year": 2026, "end_year": 2026}
    other = _run(server, policies=[tax], population_id="fr-deciles-2017", **years)
    answer = server.post("/api/comparison", json={"run_ids": [_run(server)["run_id"], other["run_id"]]})

    assert answer.status_code == 422, answer.text
    assert "households and families" in answer.json()["why"]["en"]
