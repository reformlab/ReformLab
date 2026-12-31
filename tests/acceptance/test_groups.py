# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A run keeps every household, or only its results by group: the figures are the same."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps
import reformlab.templates.sensitivity as sensitivity

_YEARS = (2026, 2027)
_RATES = {2026: 100.0, 2027: 110.0}
_LAW = 44.6  # EUR per tonne of CO2, in force in France

# Twelve lines, each for as many households as its weight. The last four columns: persons in the
# household, consumption units, tCO2 per year, and a number that is not the carbon tax of the run.
_TENURE = {"en": "Owner or tenant", "fr": "Propriétaire ou locataire"}
_HOUSEHOLDS = """\
household_id,household_weight,income,tenure,cars,persons,consumption_units,carbon_emissions,carbon_tax
a,100,12000,tenant,0,1,1.0,1.0,7
b,150,15000,tenant,1,2,1.5,2.0,7
c,100,18000,owner,1,1,1.0,2.5,7
d,200,21000,tenant,0,3,1.8,1.5,7
e,120,24000,owner,2,4,2.1,6.0,7
f,130,27000,owner,1,2,1.5,3.0,7
g,100,30000,tenant,1,5,2.5,4.0,8
h,100,36000,owner,1,1,1.0,2.0,8
i,110,42000,owner,2,2,1.5,5.0,8
j,90,48000,tenant,0,1,1.0,1.0,8
k,140,60000,owner,2,4,2.1,7.0,8
l,60,90000,owner,2,2,1.5,8.0,8
"""


@pytest.fixture()
def population(api: TestClient) -> str:
    return _upload(api, _HOUSEHOLDS)


def _upload(api: TestClient, households: str) -> str:
    answer = api.post("/api/populations/upload", files={"file": ("mine.csv", households.encode())})
    assert answer.status_code == 200, answer.text
    return str(answer.json()["id"])


def _launch(api: TestClient, population: str, **request: Any) -> Any:
    policy = {"rate_schedule": {str(year): rate for year, rate in _RATES.items()}}
    template = {} if "policies" in request else {"policy": policy, "template_name": _DIVIDEND}
    years = {"start_year": _YEARS[0], "end_year": _YEARS[1]}
    return api.post("/api/runs", json={"population_id": population} | years | template | request)


_DIVIDEND = "carbon-tax-flat-lump-sum-dividend"


def _run(api: TestClient, population: str, **request: Any) -> str:
    answer = _launch(api, population, **request)
    assert answer.status_code == 200, answer.text
    return str(answer.json()["run_id"])


def _ask(api: TestClient, what: str, run_id: str, **request: Any) -> dict[str, Any]:
    answer = api.post(f"/api/indicators/{what}", json={"run_id": run_id, **request})
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def _folder(run_id: str) -> Path:
    return deps.get_result_store()._folder(run_id)


def test_the_same_run_kept_both_ways_has_the_same_figures(api: TestClient, population: str) -> None:
    full = _run(api, population, group_by=["tenure", "cars"])
    groups = _run(api, population, keep="groups", group_by=["tenure", "cars"])
    assert {file.name for file in _folder(full).iterdir()} == {
        "metadata.json", "manifest.json", "groups.parquet", "panel.parquet",
    }  # fmt: skip
    assert not (_folder(groups) / "panel.parquet").exists()

    for what in ({}, {"group_by": "tenure"}, {"group_by": "cars"}):
        first, second = (_ask(api, "effects", run, **what) for run in (full, groups))
        assert first["data"] == second["data"]
        assert (first["metadata"].pop("keep"), second["metadata"].pop("keep")) == ("households", "groups")
        choices = [answer["metadata"].pop("group_columns") for answer in (first, second)]
        names = [column["name"] for column in choices[0]]
        assert names == ["tenure", "cars", "persons", "population_carbon_tax"]
        assert choices[1] == [
            {"name": "tenure", "meaning": _TENURE, "labels": {}},
            {"name": "cars", "meaning": {"en": "Number of cars", "fr": "Nombre de voitures"}, "labels": {}},
        ]
        assert first["metadata"] == second["metadata"]
    assert _ask(api, "fiscal", full)["data"] == _ask(api, "fiscal", groups)["data"]

    listed = {run["run_id"]: run for run in api.get("/api/results").json()}
    assert (listed[full]["keep"], listed[groups]["keep"]) == ("households", "groups")
    assert listed[full]["data_available"] and listed[groups]["data_available"]
    assert (listed[full]["row_count"], api.get(f"/api/results/{full}").json()["row_count"]) == (24, 24)
    assert "tenure" in api.get(f"/api/results/{groups}").json()["columns"]


def test_one_group_checked_by_hand(api: TestClient, population: str) -> None:
    """The tenants with no car are lines a, d and j: 390 households that emit 1, 1.5 and 1 tCO2."""
    run_id = _run(api, population, keep="groups", group_by=["tenure", "cars"], compare_with="none")
    table = pq.read_table(_folder(run_id) / "groups.parquet")
    chosen = (pc.field("year") == 2026) & (pc.field("tenure") == "tenant") & (pc.field("cars") == 0)
    rows = table.filter(chosen).drop_columns(["tenure"]).to_pydict()
    group = {name: sum(values) for name, values in rows.items()}

    everyone = 1400
    all_tax = 100 * (100 + 300 + 250 + 300 + 720 + 390 + 400 + 200 + 550 + 90 + 980 + 480)
    dividend = all_tax / everyone  # the whole tax is given back, the same amount to each household
    tax = 100 * (100 * 1 + 200 * 1.5 + 90 * 1)
    income = 100 * 12_000 + 200 * 21_000 + 90 * 48_000
    assert (group["rows"], group["households"]) == (3, 390)
    assert group["income"] == pytest.approx(income)
    assert group["carbon_tax"] == pytest.approx(tax)
    assert group["redistribution"] == pytest.approx(390 * dividend)
    assert group["disposable_income"] == pytest.approx(income - tax + 390 * dividend)
    assert (group["winners"], group["losers"]) == (390, 0)

    tenants = _ask(api, "effects", run_id, group_by="tenure")["data"]
    row = [tenants[name][tenants["tenure"].index("tenant")] for name in ("households", "mean_effect")]
    # Lines b and g too: 150 households with 2 tCO2, and 100 with 4 that pay more than they get back
    assert row == [640, pytest.approx(dividend - (tax + 100 * (150 * 2 + 100 * 4)) / 640)]
    assert tenants["losers"][tenants["tenure"].index("tenant")] == 100
    assert tenants["budget"] == pytest.approx([0.0] * 4, abs=1e-6)
    assert tenants["revenue"][0] == pytest.approx(all_tax)


def test_the_comparison_with_the_law_counts_what_changes(api: TestClient, population: str) -> None:
    run_id = _run(api, population, keep="groups", group_by=["tenure"])
    effects = _ask(api, "effects", run_id, group_by="tenure")["data"]
    owners = effects["tenure"].index("owner")
    emissions = {"owner": 250 + 720 + 390 + 200 + 550 + 980 + 480, "tenant": 100 + 300 + 300 + 400 + 90}
    dividend = 100 * sum(emissions.values()) / 1400
    assert effects["households"][owners] == 760
    # The law takes 44.6 EUR per tonne and gives nothing back
    assert effects["mean_effect"][owners] == pytest.approx(
        dividend - (100 - _LAW) * emissions["owner"] / 760
    )
    assert effects["budget"][owners] == pytest.approx(-_LAW * sum(emissions.values()))


def test_tenths_follow_the_standard_of_living(api: TestClient, population: str) -> None:
    """Household g has 30,000 EUR for five persons: less by unit than b, c or d."""
    by_unit = _run(api, population, compare_with="none")
    cells = [line.split(",") for line in _HOUSEHOLDS.splitlines()]
    without_units = "\n".join(",".join(line[:6] + line[7:]) for line in cells)
    by_income = _run(api, _upload(api, without_units), compare_with="none")

    answers = [_ask(api, "effects", run_id) for run_id in (by_unit, by_income)]
    assert [answer["metadata"]["tenths_by"] for answer in answers] == ["standard_of_living", "income"]
    first_tenth = [answer["data"]["mean_income"][1] for answer in answers]
    # Per unit: b 10,000, then e 11,429, d 11,667, and a and g 12,000. By income: a, then b.
    assert first_tenth == [15_000, pytest.approx((100 * 12_000 + 150 * 15_000) / 250)]
    assert answers[0]["data"]["mean_effect"][0] == pytest.approx(answers[1]["data"]["mean_effect"][0])

    statistics = _ask(api, "distributional", by_unit)["data"]
    mean = [
        value
        for name, tenth, metric, value in zip(
            *(statistics[key] for key in ("field_name", "decile", "metric", "value")), strict=True
        )
        if (name, tenth, metric) == ("income", 1, "mean")
    ]
    assert mean == [15_000]
    manifest = json.loads((_folder(by_unit) / "manifest.json").read_text())
    assert "standard of living" in json.dumps(manifest["assumptions"])


def test_what_needs_every_household_says_so(api: TestClient, population: str) -> None:
    run_id = _run(api, population, keep="groups", group_by=["tenure"])
    refused = [
        api.post("/api/indicators/distributional", json={"run_id": run_id}),
        api.post("/api/indicators/effects", json={"run_id": run_id, "group_by": "cars"}),
        api.get(f"/api/results/{run_id}/export/csv"),
        api.get(f"/api/results/{run_id}/export/parquet"),
        api.get(f"/api/results/{run_id}/export/replication"),
    ]
    for answer in refused:
        assert answer.status_code == 409, answer.text
        assert "needs every household" in answer.json()["what"]["en"]
        assert "owner or tenant" in answer.json()["why"]["en"]
        assert answer.json()["fix"]["en"] == "Run the simulation again and keep every household"


def test_a_full_run_can_be_read_by_another_column_later(api: TestClient, population: str) -> None:
    run_id = _run(api, population)
    effects = _ask(api, "effects", run_id, group_by="persons")
    assert effects["data"]["persons"] == [1, 2, 3, 4, 5] * 2
    assert effects["data"]["households"][:5] == [390, 450, 200, 260, 100]
    refused = api.post("/api/indicators/effects", json={"run_id": run_id, "group_by": "carbon_tax"})
    assert refused.status_code == 422
    assert "cannot be grouped by carbon_tax" in refused.json()["why"]["en"]


def test_a_column_that_makes_no_groups_is_refused_before_the_run(api: TestClient, population: str) -> None:
    lines = _HOUSEHOLDS.splitlines()
    many = [lines[0] + ",street"] + [
        f"{i}{line[1:]},street {i}" for i, line in enumerate(line for _ in range(5) for line in lines[1:])
    ]
    other = _upload(api, "\n".join(many))
    for chosen, columns, why in (
        (population, ["heating"], "no such column"),
        (population, ["income"], "an amount"),
        (other, ["street"], "60 different values"),
        (population, ["carbon_tax"], "'population_carbon_tax' in the results"),
        (population, ["tenure", "cars", "persons", "population_carbon_tax"], "at most 3"),
        (population, ["tenure", "tenure"], "each given once"),
    ):
        answer = _launch(api, chosen, keep="groups", group_by=columns)
        assert answer.status_code == 422, answer.text
        assert why in answer.json()["why"]["en"]
        assert "tenure" in answer.json()["fix"]["en"] or "3 columns" in answer.json()["fix"]["en"]
    assert api.get("/api/results").json() == []


def test_the_columns_to_choose_from_are_described(api: TestClient, population: str) -> None:
    answer = api.get("/api/runs/group-columns", params={"population_id": population}).json()
    assert answer["rows"] == 12
    assert answer["columns"][0] == {
        "name": "tenure",
        "meaning": _TENURE,
        "values": ["owner", "tenant"],
        "labels": {},
    }
    assert [column["name"] for column in answer["columns"]] == [
        "tenure", "cars", "persons", "population_carbon_tax",
    ]  # fmt: skip
    assert api.get("/api/runs/group-columns", params={"population_id": "nothing"}).status_code == 404


def test_a_column_of_the_population_never_replaces_an_amount(api: TestClient, population: str) -> None:
    run_id = _run(api, population, compare_with="none", group_by=["population_carbon_tax"])
    panel = pq.read_table(_folder(run_id) / "panel.parquet").filter(pc.field("year") == 2026)
    assert panel["carbon_tax"].to_pylist()[:3] == pytest.approx([100.0, 200.0, 250.0])
    assert set(panel["population_carbon_tax"].to_pylist()) == {7, 8}
    warnings = json.loads((_folder(run_id) / "manifest.json").read_text())["warnings"]
    assert any("'population_carbon_tax'" in warning["en"] for warning in warnings)


def test_a_set_of_policies_keeps_the_same_columns(api: TestClient, population: str) -> None:
    taxes = [
        {
            "name": name,
            "policy_type": "carbon_tax",
            "rate_schedule": {str(year): rate for year in _YEARS},
            "covered_categories": ["transport_fuel", "heating_fuel", "natural_gas"],
            "extra_params": {"redistribution_type": kind} if kind else {},
        }
        for name, rate, kind in (("first", 30.0, ""), ("second", 70.0, "lump_sum"))
    ]
    full = _run(api, population, policies=taxes, portfolio_name="both", group_by=["tenure"])
    groups = _run(api, population, policies=taxes, portfolio_name="both", keep="groups", group_by=["tenure"])
    for by in ("decile", "tenure"):
        first, second = (_ask(api, "effects", run, group_by=by)["data"] for run in (full, groups))
        assert first == second
    panel = pq.read_table(_folder(full) / "panel.parquet")
    assert {"household_weight", "consumption_units", "tenure", "cars"} <= set(panel.column_names)
    assert pa.types.is_dictionary(panel.schema.field("tenure").type)
    kept = pq.read_table(_folder(groups) / "groups.parquet").filter(pc.field("year") == 2026)
    emissions = 4760  # tCO2 per year of the twelve lines, each with its weight
    names = [name for name in kept.column_names if name.startswith("carbon_tax_")]
    taxes_paid = [name for name in names if name.endswith("_carbon_tax")]
    assert [pc.sum(kept[name]).as_py() for name in taxes_paid] == pytest.approx(
        [30 * emissions, 70 * emissions]
    )


def test_the_range_does_not_need_the_households(api: TestClient) -> None:
    full, groups = (_run(api, "fr-deciles-2017", keep=keep) for keep in ("households", "groups"))
    assert _ask(api, "sensitivity", full) == _ask(api, "sensitivity", groups)
    decided = [
        _run(api, "fr-deciles-2017", keep=keep, decisions=["car", "heating"])
        for keep in ("households", "groups")
    ]
    for what in ("effects", "investment", "sensitivity"):
        first, second = (_ask(api, what, run)["data"] for run in decided)
        assert first == second


def test_a_long_range_does_not_make_the_others_wait(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    started, others_answered = threading.Event(), threading.Event()
    compute = sensitivity.household_sensitivity

    def slow(*args: Any, **options: Any) -> Any:
        started.set()
        assert others_answered.wait(10), "the server answered nobody during the calculation"
        return compute(*args, **options)

    monkeypatch.setattr(sensitivity, "household_sensitivity", slow)
    run_id = _run(api, "fr-deciles-2017")
    answers = []
    # With one connection for all, the requests share the loop of the server as they do online.
    with api:
        range_asked = threading.Thread(target=lambda: answers.append(_ask(api, "sensitivity", run_id)))
        range_asked.start()
        assert started.wait(10)
        assert _ask(api, "effects", run_id)["data"]
        others_answered.set()
        range_asked.join()
    assert answers[0]["data"]["variant"][0] == "central"


def test_runs_kept_both_ways_are_compared(api: TestClient, population: str) -> None:
    full = _run(api, population, group_by=["tenure"])
    groups = _run(api, population, keep="groups", group_by=["tenure"])
    for by in ("decile", "tenure"):
        answer = api.post("/api/comparison", json={"run_ids": [full, groups], "group_by": by})
        assert answer.status_code == 200, answer.text
        compared = answer.json()
        first, second = compared["labels"]
        assert compared["comparisons"]["fiscal"][f"delta_{second}"] == [0.0] * 12
        table = compared["comparisons"]["distributional"]
        for metric, ours, theirs in zip(table["metric"], table[first], table[second], strict=True):
            if metric in ("count", "mean", "sum"):
                assert theirs == pytest.approx(ours)
            else:
                assert theirs is None
        assert "welfare" not in compared["comparisons"]
        assert any("no median" in warning for warning in compared["warnings"])


def test_a_run_saved_before_the_groups_existed_still_opens(api: TestClient, population: str) -> None:
    run_id = _run(api, population)
    before = _ask(api, "effects", run_id)["data"]
    folder = _folder(run_id)
    (folder / "groups.parquet").unlink()
    metadata = json.loads((folder / "metadata.json").read_text())
    del metadata["keep"]
    (folder / "metadata.json").write_text(json.dumps(metadata))
    described = {"tenure", "cars", "persons", "population_carbon_tax", "consumption_units"}
    panel = pq.read_table(folder / "panel.parquet")
    pq.write_table(panel.drop_columns(sorted(described)), folder / "panel.parquet")
    deps.get_result_cache().delete(run_id)

    answer = _ask(api, "effects", run_id)
    assert answer["metadata"]["tenths_by"] == "income"
    assert (answer["metadata"]["keep"], answer["metadata"]["group_columns"]) == ("households", [])
    assert answer["data"]["mean_effect"][0] == pytest.approx(before["mean_effect"][0])
    assert answer["data"]["budget"][0] == pytest.approx(before["budget"][0])
