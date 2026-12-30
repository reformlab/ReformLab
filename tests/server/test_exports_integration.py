# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The rows of a result, sent as a CSV or Parquet file."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import MagicMock

import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from reformlab.interfaces.result import SimulationResult
from reformlab.orchestrator.panel import PanelOutput
from reformlab.server.dependencies import ResultCache, get_result_cache, get_result_store
from reformlab.server.result_store import ResultMetadata, ResultStore

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_panel(seed: int = 0) -> PanelOutput:
    """Minimal PanelOutput for export tests."""
    n = 50
    incomes = [10000.0 + i * 500.0 + seed * 100.0 for i in range(n)]
    table = pa.table(
        {
            "household_id": pa.array(list(range(n)), type=pa.int64()),
            "year": pa.array([2025] * n, type=pa.int64()),
            "income": pa.array(incomes, type=pa.float64()),
            "disposable_income": pa.array(incomes, type=pa.float64()),
            "tax_revenue": pa.array([inc * 0.1 for inc in incomes], type=pa.float64()),
            "region": pa.array([f"R{i % 3}" for i in range(n)], type=pa.string()),
        }
    )
    return PanelOutput(table=table, metadata={"start_year": 2025, "end_year": 2025})


def _make_sim_result(panel: PanelOutput | None = None) -> SimulationResult:
    manifest = MagicMock()
    manifest.manifest_id = "manifest-export-test"
    return SimulationResult(
        success=True,
        scenario_id="sc-export",
        yearly_states={},
        panel_output=panel or _make_panel(),
        manifest=manifest,
        metadata={},
    )


def _make_metadata(run_id: str) -> ResultMetadata:
    return ResultMetadata(
        run_id=run_id,
        timestamp="2026-03-08T00:00:00+00:00",
        run_kind="scenario",
        start_year=2025,
        end_year=2025,
        population_id=None,
        seed=42,
        row_count=50,
        manifest_id="manifest-export",
        scenario_id="sc-export",
        adapter_version="1.0.0",
        started_at="2026-03-08T00:00:00+00:00",
        finished_at="2026-03-08T00:00:03+00:00",
        status="completed",
        template_name="carbon_tax",
        portfolio_name=None,
        policy_type="carbon_tax",
    )


def _seed(store: ResultStore, cache: ResultCache, run_id: str) -> PanelOutput:
    """Store a run and return its rows."""
    panel = _make_panel()
    store.save_metadata(run_id, _make_metadata(run_id))
    cache.store(run_id, _make_sim_result(panel))
    return panel


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def tmp_store(tmp_path: Path) -> ResultStore:
    return ResultStore(base_dir=tmp_path)


@pytest.fixture()
def empty_cache() -> ResultCache:
    return ResultCache(max_size=20)


@pytest.fixture()
def client_with_deps(
    tmp_store: ResultStore,
    empty_cache: ResultCache,
) -> TestClient:
    """TestClient with ResultStore and ResultCache overridden."""
    from reformlab.server.app import create_app

    app = create_app()
    app.dependency_overrides[get_result_store] = lambda: tmp_store
    app.dependency_overrides[get_result_cache] = lambda: empty_cache
    return TestClient(app)


@pytest.fixture()
def auth_headers(client_with_deps: TestClient) -> dict[str, str]:
    response = client_with_deps.post(
        "/api/auth/login",
        json={"password": "test-password-123"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


# ---------------------------------------------------------------------------
# GET /api/results/{run_id}/export/{csv or parquet}
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("file_format", ["csv", "parquet"])
def test_the_file_holds_every_row_of_the_run(
    client_with_deps: TestClient,
    auth_headers: dict[str, str],
    tmp_store: ResultStore,
    empty_cache: ResultCache,
    file_format: str,
) -> None:
    panel = _seed(tmp_store, empty_cache, "a-long-run-id")
    response = client_with_deps.get(f"/api/results/a-long-run-id/export/{file_format}", headers=auth_headers)

    assert response.status_code == 200
    assert f'filename="reformlab-a-long-r.{file_format}"' in response.headers["content-disposition"]
    read = pq.read_table if file_format == "parquet" else pa_csv.read_csv
    assert read(io.BytesIO(response.content)).to_pydict() == panel.table.to_pydict()


@pytest.mark.parametrize("file_format", ["csv", "parquet"])
def test_a_run_without_rows_is_refused_with_a_reason(
    client_with_deps: TestClient, auth_headers: dict[str, str], tmp_store: ResultStore, file_format: str
) -> None:
    tmp_store.save_metadata("no-rows", _make_metadata("no-rows"))
    for run_id, status in (("unknown", 404), ("no-rows", 409)):
        response = client_with_deps.get(f"/api/results/{run_id}/export/{file_format}", headers=auth_headers)
        assert response.status_code == status
        assert {"what", "why", "fix"} <= response.json()["detail"].keys()


def test_another_format_is_refused(client_with_deps: TestClient, auth_headers: dict[str, str]) -> None:
    assert client_with_deps.get("/api/results/any/export/xlsx", headers=auth_headers).status_code == 422
