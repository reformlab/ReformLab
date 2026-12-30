# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A user sends a table: what is refused, what is only pointed out, and what a run does with it."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from reformlab.governance.hashing import hash_file
from reformlab.server import dependencies as deps

_GOOD = """\
household_id,household_weight,income,energy_transport_fuel,energy_transport_diesel,energy_heating_fuel,energy_natural_gas,region
1,1000,18000,600,0,0,900,North
2,2000,30000,0,800,1200,0,South
3,500,52000,900,700,0,1500,South
"""
_FUELS = ("energy_transport_fuel", "energy_transport_diesel", "energy_heating_fuel", "energy_natural_gas")


def _send(api: TestClient, content: str | bytes, name: str = "my table.csv") -> Any:
    data = content.encode() if isinstance(content, str) else content
    return api.post("/api/populations/upload", files={"file": (name, data)})


def _without(*columns: str) -> str:
    rows = [line.split(",") for line in _GOOD.splitlines()]
    kept = [i for i, name in enumerate(rows[0]) if name not in columns]
    return "\n".join(",".join(row[i] for i in kept) for row in rows)


def _run(api: TestClient, population_id: str, rate: float = 100.0) -> Any:
    return api.post(
        "/api/runs",
        json={
            "template_name": "carbon-tax-flat-no-redistribution",
            "policy": {"rate_schedule": {"2026": rate}},
            "start_year": 2026,
            "end_year": 2026,
            "population_id": population_id,
            "compare_with": "no_carbon_tax",
        },
    )


@pytest.mark.parametrize(
    ("table", "what", "why", "fix"),
    [
        pytest.param(
            _without("household_id"),
            "has no household_id",
            "name or number",
            "exactly",
            id="no identifier",
        ),
        pytest.param(
            _without("household_weight"),
            "has no household_weight",
            "in households",
            "Write 1",
            id="no weight",
        ),
        pytest.param(
            _without("income"),
            "has no income",
            "before the policy, in EUR per year",
            "exactly",
            id="no income",
        ),
        pytest.param(
            _without(*_FUELS),
            "nothing about energy",
            "no column gives it",
            "litres per year",
            id="no energy",
        ),
        pytest.param(
            _GOOD.replace("30000", ""),
            "income has empty cells",
            "line 3.",
            "EUR per year",
            id="empty income",
        ),
        pytest.param(
            _GOOD.replace(",1200,", ",,"),
            "energy_heating_fuel has empty cells",
            "line 3.",
            "Write 0",
            id="empty energy",
        ),
        pytest.param(
            _GOOD.replace("52000", "high"),
            "income has cells that are not numbers",
            "'high', on line 4",
            "EUR per year",
            id="text",
        ),
        pytest.param(
            _GOOD.replace("1,1000,", "1,-1,"),
            "household_weight must be above 0",
            "-1 on line 2",
            "Correct",
            id="negative weight",
        ),
        pytest.param(
            _GOOD.replace("1,1000,", "1,0,"),
            "household_weight must be above 0",
            "0 on line 2",
            "Correct",
            id="no household",
        ),
        pytest.param(
            _GOOD.replace(",600,", ",-600,"),
            "energy_transport_fuel must be 0 or more",
            "-600 on line 2",
            "Correct",
            id="negative energy",
        ),
        pytest.param(
            _GOOD.replace("\n2,", "\n1,"),
            "same household_id",
            "lines 2 and 3",
            "sum of their",
            id="one line per person",
        ),
    ],
)
def test_a_table_that_would_give_wrong_results_is_refused(
    api: TestClient, table: str, what: str, why: str, fix: str
) -> None:
    before = api.get("/api/populations").json()
    answer = _send(api, table)
    assert answer.status_code == 422, answer.text
    problem = answer.json()
    assert what in problem["what"]["en"]
    assert why in problem["why"]["en"]
    assert fix in problem["fix"]["en"]
    assert api.get("/api/populations").json() == before


def test_files_that_are_not_tables_are_refused(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert ".xlsx" in _send(api, b"PK", "table.xlsx").json()["why"]["en"]
    assert "separated by commas" in _send(api, _GOOD.replace(",", ";")).json()["what"]["en"]

    monkeypatch.setattr("reformlab.server.routes.populations.MAX_UPLOAD_SIZE", 100)
    large = _send(api, _GOOD)
    assert (large.status_code, large.json()["what"]["en"]) == (413, "The file is too large")


@pytest.mark.parametrize(
    ("table", "words"),
    [
        pytest.param(_GOOD, [], id="nothing"),
        pytest.param(
            _without("energy_heating_fuel"),
            ["no energy_heating_fuel: heating oil is counted as zero for every household"],
            id="no heating oil",
        ),
        pytest.param(
            _GOOD.replace("18000", "1500").replace("30000", "2500").replace("52000", "4300"),
            ["it looks like a monthly income"],
            id="monthly",
        ),
        pytest.param(
            _GOOD.replace(",1200,", ",20001,"),
            ["above 20,000 on line 3: it looks like kWh"],
            id="kWh",
        ),
    ],
)
def test_what_looks_wrong_is_said_on_the_screen_and_in_the_manifest(
    api: TestClient, table: str, words: list[str]
) -> None:
    sent = _send(api, table)
    assert sent.status_code == 200, sent.text
    warnings = sent.json()["warnings"]
    assert len(warnings) == len(words)
    assert all(text in warning["en"] for text, warning in zip(words, warnings, strict=True))
    assert api.get(f"/api/populations/{sent.json()['id']}").json()["warnings"] == warnings

    run = _run(api, sent.json()["id"])
    assert run.status_code == 200, run.text
    assert deps.get_result_store().load_manifest(run.json()["run_id"]).warnings == warnings


@pytest.mark.parametrize("name", ["my table.csv", "my table.parquet"])
def test_a_good_table_is_simulated(api: TestClient, tmp_path: Path, name: str) -> None:
    content = _GOOD.encode()
    if name.endswith(".parquet"):
        file = io.BytesIO()
        pq.write_table(pa_csv.read_csv(io.BytesIO(content)), file)
        content = file.getvalue()
    sent = _send(api, content, name).json()
    assert (sent["name"], sent["origin"], sent["rows"], sent["households"]) == (name, "uploaded", 3, 3_500)

    answer = _run(api, sent["id"])
    assert answer.status_code == 200, answer.text
    run_id = answer.json()["run_id"]

    # Tonnes of CO2 of each household, from kg per litre of petrol, diesel, heating oil and m3 of gas
    tonnes = [
        (600 * 2.32 + 900 * 2.086) / 1000,
        (800 * 2.62 + 1200 * 2.65) / 1000,
        (900 * 2.32 + 700 * 2.62 + 1500 * 2.086) / 1000,
    ]
    revenue = 100 * (1000 * tonnes[0] + 2000 * tonnes[1] + 500 * tonnes[2])
    fiscal = api.post("/api/indicators/fiscal", json={"run_id": run_id}).json()["data"]
    assert dict(zip(fiscal["metric"], fiscal["value"], strict=True))["revenue"] == pytest.approx(revenue)
    effects = api.post("/api/indicators/effects", json={"run_id": run_id}).json()
    assert effects["metadata"]["population_name"] == name
    assert effects["data"]["mean_effect"][0] == pytest.approx(-revenue / 3500)

    manifest = deps.get_result_store().load_manifest(run_id)
    folder = tmp_path / "uploaded" / sent["id"]
    assert (manifest.population_id, manifest.population_source) == (sent["id"], "uploaded")
    assert manifest.data_hashes == {
        "population": hash_file(folder / f"data{Path(name).suffix}"),
        "recipe": hash_file(folder / "recipe.json"),
    }

    assert api.delete(f"/api/populations/{sent['id']}").status_code == 204
    assert _run(api, sent["id"]).status_code == 404
    (kept,) = api.get("/api/results").json()  # the run made before keeps the name of its table
    assert kept["population_name"] == name


def test_emissions_can_replace_energy(api: TestClient) -> None:
    table = "household_id,household_weight,income,carbon_emissions\na,10,20000,2\nb,30,40000,5\n"
    sent = _send(api, table).json()
    assert sent["warnings"] == []
    run_id = _run(api, sent["id"]).json()["run_id"]
    fiscal = api.post("/api/indicators/fiscal", json={"run_id": run_id}).json()["data"]
    assert dict(zip(fiscal["metric"], fiscal["value"], strict=True))["revenue"] == pytest.approx(
        100 * (10 * 2 + 30 * 5)
    )


def test_a_table_damaged_after_the_upload_is_not_simulated(api: TestClient, tmp_path: Path) -> None:
    sent = _send(api, _GOOD).json()
    file = tmp_path / "uploaded" / sent["id"] / "data.csv"
    file.write_text(_GOOD.replace("18000", "18001"), encoding="utf-8")
    refused = _run(api, sent["id"])
    assert refused.status_code == 422
    assert "changed after" in refused.json()["why"]["en"]
    file.write_text(_GOOD.replace("18000", ""), encoding="utf-8")
    assert "income has empty cells" in _run(api, sent["id"]).json()["what"]["en"]
    assert api.get(f"/api/populations/{sent['id']}/profile").status_code == 422
