# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The tables that the charts of a run draw, asked to the real server.

The tests of the screen draw the answers recorded in ``frontend/src/__tests__/fixtures/view-answers.json``.
To record them again: ``REFORMLAB_RECORD=1 uv run pytest`` with this file.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pyarrow as pa
import pytest
from fastapi.testclient import TestClient

from reformlab.population.synthesis import Recipe, write_population
from reformlab.text import Text

# Ten households in four lines, of 1 to 6 tCO2 each. At EUR 100 a tonne they pay EUR 3,000 in all,
# and each gets EUR 300 back: +200, 0, -100 and -300 EUR
_HOUSEHOLDS = """\
household_id,household_weight,income,tenure,carbon_emissions
a,4,10000,tenant,1
b,2,20000,tenant,3
c,1,30000,owner,4
d,3,40000,owner,5.3333333333333
"""


_RECORDED = Path(__file__).resolve().parents[2] / "frontend/src/__tests__/fixtures/view-answers.json"


def _run(api: TestClient, **request: Any) -> str:
    files = {"file": ("mine.csv", _HOUSEHOLDS.encode())}
    population = api.post("/api/populations/upload", files=files).json()["id"]
    body = {
        "population_id": population,
        "template_name": "carbon-tax-flat-lump-sum-dividend",
        "policy": {"rate_schedule": {"2026": 100.0, "2027": 200.0}},
        "start_year": 2026,
        "end_year": 2027,
        "compare_with": "none",
        "group_by": ["tenure"],
    }
    answer = api.post("/api/runs", json=body | request)
    assert answer.status_code == 200, answer.text
    return str(answer.json()["run_id"])


def _view(api: TestClient, run_id: str, view: str, **request: Any) -> dict[str, Any]:
    answer = api.post("/api/views", json={"run_id": run_id, "view": view, **request})
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def test_a_column_that_does_not_explain_the_energy_burnt_is_said_so(
    api: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The recipe of the population names it. Grouped by it, the results and the charts warn the user."""
    homes = {"household_id": [1, 2], "household_weight": [1.0, 1.0], "income": [20_000.0, 30_000.0]}
    homes |= {"energy_natural_gas": [900.0, 900.0]}
    table = pa.table(homes | {"energy_label": ["A", "G"], "tenure": ["owner", "tenant"]})
    word = Text("Made up", "Inventé")
    not_by = {"not_by": ["energy_label"]}
    recipe = Recipe("labelled", word, word, [2026], [], [], [], [], carbon_tax=not_by)
    write_population(tmp_path / "data" / "populations" / "labelled", table, recipe)
    monkeypatch.setenv("REFORMLAB_DATA_DIR", str(tmp_path / "data"))
    policy = {"rate_schedule": {"2026": 100.0}, "covered_categories": ["natural_gas"]}
    template = {"template_name": "carbon-tax-flat-no-redistribution", "policy": policy}
    body = {"population_id": "labelled", **template, "start_year": 2026, "end_year": 2026}
    answer = api.post("/api/runs", json=body)
    assert answer.status_code == 200, answer.text
    run_id = answer.json()["run_id"]

    def warnings(column: str) -> list[dict[str, str]]:
        answer = api.post("/api/indicators/effects", json={"run_id": run_id, "group_by": column})
        assert _view(api, run_id, "distribution", by=[column])["warnings"] == answer.json()["warnings"]
        return list(answer.json()["warnings"])

    (warning,) = warnings("energy_label")
    assert "do not conclude on what these groups pay" in warning["en"]
    assert "ne concluez pas sur ce que paient ces groupes" in warning["fr"]
    assert warnings("tenure") == []


def test_each_view_of_a_run_checked_by_hand(api: TestClient) -> None:
    run_id = _run(api)
    means = _view(api, run_id, "means", by=["tenure"])
    assert means["data"]["tenure"] == ["owner", "tenant"]
    # Two owners: 1 household at -100 and 3 at -233.33. Tenants: 4 at +200, 2 whose income stays
    assert means["data"]["mean_effect"] == pytest.approx([-(100 + 3 * 233.33333) / 4, 4 * 200 / 6])
    assert means["data"]["share_of_income"] == pytest.approx([-100 * 800 / 150_000, 100 * 800 / 80_000])
    assert means["data"]["losers"] == [100, 0]
    assert means["data"]["unchanged"] == pytest.approx([0, 100 * 2 / 6])
    assert (means["metadata"]["unit"], means["metadata"]["by"]) == ("household", ["tenure"])

    later = _view(api, run_id, "means", by=["tenure"], year=2027)["data"]
    assert later["mean_effect"] == pytest.approx([2 * effect for effect in means["data"]["mean_effect"]])
    spread = _view(api, run_id, "spread", by=["tenure"])["data"]
    assert (spread["p10"][1], spread["p50"][1], spread["p90"][1]) == pytest.approx((0, 200, 200))
    amounts = _view(api, run_id, "distribution")["data"]
    assert (sum(amounts["households"]), sum(amounts["share"])) == (10, pytest.approx(100))
    points = _view(api, run_id, "points", by=["tenure"])
    assert points["data"]["household_id"] == ["a", "b", "c", "d"]
    assert points["metadata"]["rows"] == 4 and "drawn" not in points["metadata"]
    state = _view(api, run_id, "budget")["data"]
    assert state["received"] == pytest.approx([3000, 6000])
    assert state["paid_carbon_tax"] == pytest.approx([-3000, -6000])
    assert state["change"] == [0, 0] and "replaced_carbon_tax" not in state
    # Given back in full: no mean effect, to the last digit
    by_year = _view(api, run_id, "means", by=["year"])["data"]
    assert by_year["mean_effect"] == by_year["share_of_income"] == [0, 0]


def test_a_view_that_cannot_be_drawn_says_why_and_what_to_do(api: TestClient) -> None:
    groups = _run(api, keep="groups")
    assert (
        _view(api, groups, "means", by=["tenure"])["data"]
        == (_view(api, _run(api), "means", by=["tenure"])["data"])
    )
    for view, name in (
        ("spread", "La dispersion dans un groupe"),
        ("distribution", "La répartition des montants"),
        ("points", "Un point par ligne"),
    ):
        answer = api.post("/api/views", json={"run_id": groups, "view": view})
        assert answer.status_code == 409
        said = answer.json()
        assert said["why"]["en"].startswith("This run only kept its results by group")
        assert said["what"]["fr"] == f"{name} demande le détail de chaque ménage"
        assert said["fix"]["fr"] == "Relancez la simulation en conservant chaque ménage"
    for request, status in (
        ({"by": ["income"]}, 422),
        ({"by": ["tenure"], "year": 2050}, 422),
        ({"by": ["tenure"], "view": "budget"}, 422),
    ):
        answer = api.post("/api/views", json={"run_id": groups, "view": "means"} | request)
        assert answer.status_code == status and set(answer.json()) >= {"what", "why", "fix"}
        assert answer.json()["what"]["fr"] != answer.json()["what"]["en"]


def _rounded(answer: Any) -> Any:
    """The last digits of a figure depend on the machine."""
    if isinstance(answer, dict):
        return {name: _rounded(part) for name, part in answer.items()}
    if isinstance(answer, list):
        return [_rounded(part) for part in answer]
    return round(answer, 6) + 0.0 if isinstance(answer, float) else answer


def test_the_screen_draws_what_the_server_answers(api: TestClient) -> None:
    """``run-1`` kept every household, ``run-2`` only its groups, ``run-3`` gives nothing back."""
    runs = {
        "run-1": _run(api),
        "run-2": _run(api, keep="groups"),
        "run-3": _run(api, template_name="carbon-tax-flat-no-redistribution"),
    }
    recorded = json.loads(_RECORDED.read_text(encoding="utf-8"))
    answers = []
    for one in recorded:
        request = one["request"]
        answer = api.post("/api/views", json=request | {"run_id": runs[request["run_id"]]})
        answers.append({"request": request, "status": answer.status_code, "answer": _rounded(answer.json())})
    if os.environ.get("REFORMLAB_RECORD"):
        lines = [json.dumps(one, ensure_ascii=False) for one in answers]
        _RECORDED.write_text("[\n" + ",\n".join(lines) + "\n]\n", encoding="utf-8")
    else:
        assert answers == recorded
