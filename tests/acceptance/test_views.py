# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The tables that the charts of a run draw, asked to the real server."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

# Ten households in four lines, of 1 to 6 tCO2 each. At EUR 100 a tonne they pay EUR 3,000 in all,
# and each gets EUR 300 back: +200, 0, -100 and -300 EUR
_HOUSEHOLDS = """\
household_id,household_weight,income,tenure,carbon_emissions
a,4,10000,tenant,1
b,2,20000,tenant,3
c,1,30000,owner,4
d,3,40000,owner,5.3333333333333
"""


def _run(api: TestClient, **request: Any) -> str:
    files = {"file": ("mine.csv", _HOUSEHOLDS.encode())}
    population = api.post("/api/populations/upload", files=files).json()["id"]
    body = {
        "population_id": population,
        "template_name": "carbon-tax-flat-lump-sum-dividend",
        "policy": {"rate_schedule": {"2026": 100.0, "2027": 200.0}},
        "start_year": 2026,
        "end_year": 2027,
        "compare_with": "no_carbon_tax",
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
    assert (points["metadata"]["rows"], points["metadata"]["drawn"]) == (4, 4)
    state = _view(api, run_id, "budget")["data"]
    assert state["received"] == pytest.approx([3000, 6000]) == state["given_back"]
    assert state["change"] == pytest.approx([0, 0], abs=1e-6)


def test_a_view_that_cannot_be_drawn_says_why_and_what_to_do(api: TestClient) -> None:
    groups = _run(api, keep="groups")
    assert (
        _view(api, groups, "means", by=["tenure"])["data"]
        == (_view(api, _run(api), "means", by=["tenure"])["data"])
    )
    for view in ("spread", "distribution", "points"):
        answer = api.post("/api/views", json={"run_id": groups, "view": view})
        assert answer.status_code == 409
        said = answer.json()
        assert said["why"]["en"].startswith("This run only kept its results by group")
        assert said["what"]["fr"] == "Ce que chaque ménage gagne ou perd demande le détail de chaque ménage"
        assert said["fix"]["fr"] == "Relancez la simulation en conservant chaque ménage"
    for request, status in (
        ({"by": ["income"]}, 422),
        ({"by": ["tenure"], "year": 2050}, 422),
        ({"by": ["tenure"], "view": "budget"}, 422),
    ):
        answer = api.post("/api/views", json={"run_id": groups, "view": "means"} | request)
        assert answer.status_code == status and set(answer.json()) >= {"what", "why", "fix"}
        assert answer.json()["what"]["fr"] != answer.json()["what"]["en"]
