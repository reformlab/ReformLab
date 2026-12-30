# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""POST /api/runs: what is recorded, and what is refused. The figures are checked in tests/acceptance."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps
from reformlab.computation.mock_adapter import MockAdapter
from reformlab.server.population_resolver import PopulationResolver
from reformlab.server.result_store import ResultStore

RUN = {
    "template_name": "carbon_tax",
    "policy": {"rate_schedule": {"2025": 44}},
    "start_year": 2025,
    "end_year": 2026,
}


@pytest.fixture
def populations(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """One population of each source."""
    shipped, uploaded = tmp_path / "populations", tmp_path / "uploaded"
    for folder, name in ((shipped, "mine-bundled"), (shipped, "mine-generated"), (uploaded, "mine-uploaded")):
        folder.mkdir(exist_ok=True)
        (folder / f"{name}.csv").write_text("household_id,income\n1,50000\n", encoding="utf-8")
    (shipped / "mine-generated.manifest.json").write_text('{"seed": 42}', encoding="utf-8")
    monkeypatch.setattr(deps, "_population_resolver", PopulationResolver(shipped, uploaded))


def test_a_run_is_answered_and_saved(runs_api: TestClient, store: ResultStore) -> None:
    answer = runs_api.post("/api/runs", json={**RUN, "seed": 7})

    assert answer.status_code == 200, answer.text
    run = answer.json()
    UUID(run["run_id"])
    assert (run["success"], run["years"], run["row_count"]) == (True, [2025, 2026], 2)
    saved = store.get_metadata(run["run_id"])
    assert (saved.status, saved.run_kind, saved.template_name) == ("completed", "scenario", "carbon_tax")
    assert (saved.start_year, saved.end_year, saved.seed, saved.row_count) == (2025, 2026, 7, 2)
    assert saved.adapter_version == "mock-1.0.0"
    manifest = store.load_manifest(run["run_id"])
    manifest.verify_integrity()
    assert manifest.manifest_id == saved.manifest_id == run["manifest_id"]
    assert store.load_panel(run["run_id"]).shape[0] == 2


@pytest.mark.parametrize("source", ["bundled", "generated", "uploaded"])
def test_a_run_records_where_its_population_comes_from(
    source: str, runs_api: TestClient, store: ResultStore, populations: None
) -> None:
    run = runs_api.post("/api/runs", json={**RUN, "population_id": f"mine-{source}"}).json()

    assert run["population_source"] == source
    assert store.get_metadata(run["run_id"]).population_source == source
    manifest = store.load_manifest(run["run_id"])
    assert (manifest.population_id, manifest.population_source) == (f"mine-{source}", source)


def test_a_run_without_population_says_so(runs_api: TestClient, store: ResultStore) -> None:
    run = runs_api.post("/api/runs", json=RUN).json()

    assert run["population_source"] is None
    assert store.load_manifest(run["run_id"]).population_id == ""


def test_an_unknown_population_is_named(runs_api: TestClient, populations: None) -> None:
    answer = runs_api.post("/api/runs", json={**RUN, "population_id": "missing"})

    assert answer.status_code == 404
    assert "missing" in answer.json()["detail"]["what"]


@pytest.mark.parametrize(
    ("change", "status", "text"),
    [
        ({"start_year": 2027}, 422, "start_year"),
        ({"population_id": "../../etc/passwd"}, 422, "population_id"),
        ({"portfolio_name": "mine"}, 422, "not both"),
        ({"template_name": None, "portfolio_name": "missing"}, 404, "missing"),
        ({"template_name": "missing", "policy": {}}, 404, "No template is called"),
        ({"runtime_mode": "replay"}, 422, "runtime_mode"),
    ],
)
def test_requests_that_cannot_run(
    change: dict[str, Any], status: int, text: str, runs_api: TestClient
) -> None:
    answer = runs_api.post("/api/runs", json={**RUN, **change})

    assert answer.status_code == status
    assert text in answer.text


def test_a_run_that_fails_is_saved_as_failed(
    runs_api: TestClient, store: ResultStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(deps, "_adapter", MockAdapter(compute_fn=lambda *_: 1 / 0))  # type: ignore[arg-type,return-value]
    answer = runs_api.post("/api/runs", json=RUN)

    assert answer.status_code == 500
    assert "division by zero" in answer.text
    (saved,) = store.list_results()
    assert (saved.status, saved.row_count, saved.manifest_id) == ("failed", 0, "")
    assert not store.has_panel(saved.run_id)


def test_results_without_a_column_to_read_are_explained(
    runs_api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pyarrow as pa

    monkeypatch.setattr(deps, "_adapter", MockAdapter(default_output=pa.table({"unknown": [1.0]})))
    answer = runs_api.post("/api/runs", json=RUN)

    assert answer.status_code == 422
    assert {"what", "why", "fix"} <= set(answer.json())
    assert "unknown" in answer.json()["why"]


def test_a_full_disk_does_not_lose_the_answer(
    runs_api: TestClient, store: ResultStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*_: object) -> None:
        raise OSError("Disk full")

    for name in ("save_metadata", "save_panel", "save_manifest"):
        monkeypatch.setattr(store, name, full)

    assert runs_api.post("/api/runs", json=RUN).status_code == 200


def test_memory_is_estimated_before_a_run(runs_api: TestClient, populations: None) -> None:
    answer = runs_api.post("/api/runs/memory-check", json={**RUN, "population_id": "mine-bundled"}).json()

    assert answer["should_warn"] is False
    assert 0 < answer["estimated_gb"] < answer["available_gb"]


def test_without_openfisca_nothing_is_computed(monkeypatch: pytest.MonkeyPatch, runs_api: TestClient) -> None:
    """A mock would answer with made-up figures that look like results."""
    import sys

    monkeypatch.setattr(deps, "_adapter", None)
    monkeypatch.setitem(sys.modules, "reformlab.computation.openfisca_api_adapter", None)
    answer = runs_api.post("/api/runs", json=RUN)

    assert answer.status_code == 503
    assert "OpenFisca" in answer.json()["detail"]["why"]


def test_folders_of_populations_come_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for folder, name in ((tmp_path / "data" / "populations", "shipped"), (tmp_path / "uploaded", "sent")):
        folder.mkdir(parents=True)
        (folder / f"{name}.csv").write_text("household_id,income\n1,1\n", encoding="utf-8")
    monkeypatch.setenv("REFORMLAB_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("REFORMLAB_UPLOADED_POPULATIONS_DIR", str(tmp_path / "uploaded"))
    monkeypatch.setattr(deps, "_population_resolver", None)

    resolver = deps.get_population_resolver()

    assert resolver.resolve("shipped").source == "bundled"
    assert resolver.resolve("sent").source == "uploaded"
