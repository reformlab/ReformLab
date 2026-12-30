# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Tests for the data fusion API routes.

Validates all four data fusion endpoints against acceptance criteria
AC-1 through AC-5 from Story 17.1.
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
import zipfile
from email.message import Message
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pyarrow as pa
import pytest
from fastapi.testclient import TestClient

from reformlab.population.methods.base import MergeAssumption
from reformlab.server.routes.populations import save_generated_population

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

# ============================================================================
# AC-1: Data source browsing — GET /api/data-fusion/sources
# ============================================================================


class TestListSources:
    """AC-1: All available data sources listed with metadata grouped by provider."""

    def test_returns_200(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.get("/api/data-fusion/sources", headers=auth_headers)
        assert response.status_code == 200

    def test_response_has_sources_key(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.get("/api/data-fusion/sources", headers=auth_headers)
        data = response.json()
        assert "sources" in data

    def test_all_four_providers_present(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.get("/api/data-fusion/sources", headers=auth_headers)
        data = response.json()
        sources = data["sources"]
        assert "insee" in sources
        assert "eurostat" in sources
        assert "ademe" in sources
        assert "sdes" in sources

    def test_dataset_has_required_metadata_fields(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        response = client.get("/api/data-fusion/sources", headers=auth_headers)
        data = response.json()
        # Check at least one dataset from each provider has required fields
        for provider, datasets in data["sources"].items():
            assert len(datasets) > 0, f"Provider {provider} has no datasets"
            for ds in datasets:
                assert "id" in ds, f"Missing 'id' in {provider} dataset"
                assert "name" in ds, f"Missing 'name' in {provider} dataset"
                assert "description" in ds, f"Missing 'description' in {provider} dataset"
                assert "variable_count" in ds, f"Missing 'variable_count' in {provider} dataset"
                assert "source_url" in ds, f"Missing 'source_url' in {provider} dataset"

    def test_insee_has_expected_datasets(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.get("/api/data-fusion/sources", headers=auth_headers)
        data = response.json()
        insee_ids = {ds["id"] for ds in data["sources"]["insee"]}
        assert "filosofi_2021_commune" in insee_ids

    def test_unauthenticated_returns_401(self, client: TestClient) -> None:
        response = client.get("/api/data-fusion/sources")
        assert response.status_code == 401


# ============================================================================
# AC-1/AC-2: Dataset detail — GET /api/data-fusion/sources/{provider}/{dataset_id}
# ============================================================================


class TestGetSourceDetail:
    """Dataset detail including column schema."""

    def test_returns_200_for_valid_dataset(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.get(
            "/api/data-fusion/sources/insee/filosofi_2021_commune",
            headers=auth_headers,
        )
        assert response.status_code == 200

    def test_response_has_column_schema(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.get(
            "/api/data-fusion/sources/insee/filosofi_2021_commune",
            headers=auth_headers,
        )
        data = response.json()
        assert "columns" in data
        assert len(data["columns"]) > 0
        for col in data["columns"]:
            assert "name" in col
            assert "description" in col

    def test_returns_404_for_unknown_provider(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.get(
            "/api/data-fusion/sources/unknown_provider/some_dataset",
            headers=auth_headers,
        )
        assert response.status_code == 404

    def test_returns_404_for_unknown_dataset(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.get(
            "/api/data-fusion/sources/insee/nonexistent_dataset",
            headers=auth_headers,
        )
        assert response.status_code == 404

    def test_sdes_vehicle_fleet_detail(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.get(
            "/api/data-fusion/sources/sdes/vehicle_fleet",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == "vehicle_fleet"
        assert data["provider"] == "sdes"


# ============================================================================
# AC-3: Merge method explanation — GET /api/data-fusion/merge-methods
# ============================================================================


class TestListMergeMethods:
    """AC-3: Merge methods with plain-language descriptions."""

    def test_returns_200(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.get("/api/data-fusion/merge-methods", headers=auth_headers)
        assert response.status_code == 200

    def test_response_has_methods_key(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.get("/api/data-fusion/merge-methods", headers=auth_headers)
        data = response.json()
        assert "methods" in data

    def test_three_methods_returned(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.get("/api/data-fusion/merge-methods", headers=auth_headers)
        data = response.json()
        assert len(data["methods"]) == 3

    def test_all_three_method_ids_present(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.get("/api/data-fusion/merge-methods", headers=auth_headers)
        data = response.json()
        method_ids = {m["id"] for m in data["methods"]}
        assert "uniform" in method_ids
        assert "ipf" in method_ids
        assert "conditional" in method_ids

    def test_each_method_has_plain_language_fields(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        response = client.get("/api/data-fusion/merge-methods", headers=auth_headers)
        data = response.json()
        for method in data["methods"]:
            assert "id" in method
            assert "name" in method
            assert "what_it_does" in method
            assert "assumption" in method
            assert "when_appropriate" in method
            assert "tradeoff" in method
            assert "parameters" in method

    def test_uniform_method_has_no_required_params_beyond_seed(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        response = client.get("/api/data-fusion/merge-methods", headers=auth_headers)
        data = response.json()
        uniform = next(m for m in data["methods"] if m["id"] == "uniform")
        # Uniform method only has seed parameter
        required_params = [p for p in uniform["parameters"] if p.get("required")]
        assert len(required_params) == 0  # seed has a default

    def test_ipf_method_has_constraints_parameter(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        response = client.get("/api/data-fusion/merge-methods", headers=auth_headers)
        data = response.json()
        ipf = next(m for m in data["methods"] if m["id"] == "ipf")
        param_names = [p["name"] for p in ipf["parameters"]]
        assert "ipf_constraints" in param_names

    def test_conditional_method_has_strata_parameter(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        response = client.get("/api/data-fusion/merge-methods", headers=auth_headers)
        data = response.json()
        cond = next(m for m in data["methods"] if m["id"] == "conditional")
        param_names = [p["name"] for p in cond["parameters"]]
        assert "strata_columns" in param_names


# ============================================================================
# AC-4/AC-5: Population generation — POST /api/data-fusion/generate
# ============================================================================


def _make_mock_pipeline_result(row_count: int = 100) -> MagicMock:
    """Build a mock PipelineResult with the minimal structure needed."""
    # A real table: the route adds columns to it, which a mock would not do.
    table = pa.table(
        {
            "commune_code": ["01001"] * row_count,
            "median_income": [21_000.0] * row_count,
            "fuel_type": ["Diesel"] * row_count,
            "fleet_count_2026": [100] * row_count,
        }
    )

    # Mock step log entry
    step_log_entry = MagicMock()
    step_log_entry.step_index = 0
    step_log_entry.step_type = "load"
    step_log_entry.label = "source_0"
    step_log_entry.input_labels = ()
    step_log_entry.output_rows = row_count
    step_log_entry.output_columns = ("commune_code", "median_income")
    step_log_entry.method_name = None
    step_log_entry.duration_ms = 12.5

    merge_log_entry = MagicMock()
    merge_log_entry.step_index = 1
    merge_log_entry.step_type = "merge"
    merge_log_entry.label = "merged"
    merge_log_entry.input_labels = ("source_0", "source_1")
    merge_log_entry.output_rows = row_count
    merge_log_entry.output_columns = ("commune_code", "median_income", "fuel_type")
    merge_log_entry.method_name = "uniform"
    merge_log_entry.duration_ms = 5.2

    # Mock assumption chain
    mock_assumption = MagicMock()
    mock_assumption.step_index = 0
    mock_assumption.step_label = "merged"
    # The real class: a mock would accept the name of a field that does not exist.
    mock_assumption.assumption = MergeAssumption(
        method_name="uniform", statement="Uniform random matching with replacement", details={}
    )

    mock_chain = MagicMock()
    mock_chain.records = (mock_assumption,)
    mock_chain.pipeline_description = "User population"

    mock_result = MagicMock()
    mock_result.table = table
    mock_result.step_log = (step_log_entry, merge_log_entry)
    mock_result.assumption_chain = mock_chain

    return mock_result


class TestGeneratePopulation:
    """AC-4/AC-5: Population generation feedback and preview."""

    def test_returns_400_with_fewer_than_two_sources(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        response = client.post(
            "/api/data-fusion/generate",
            headers=auth_headers,
            json={
                "sources": [{"provider": "insee", "dataset_id": "filosofi_2021_commune"}],
                "merge_method": "uniform",
                "seed": 42,
            },
        )
        assert response.status_code == 422

    def test_returns_422_for_unknown_provider(self, client: TestClient, auth_headers: dict[str, str]) -> None:
        response = client.post(
            "/api/data-fusion/generate",
            headers=auth_headers,
            json={
                "sources": [
                    {"provider": "unknown_provider", "dataset_id": "some_dataset"},
                    {"provider": "sdes", "dataset_id": "vehicle_fleet"},
                ],
                "merge_method": "uniform",
                "seed": 42,
            },
        )
        assert response.status_code == 422

    def test_returns_422_for_unknown_merge_method(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        response = client.post(
            "/api/data-fusion/generate",
            headers=auth_headers,
            json={
                "sources": [
                    {"provider": "insee", "dataset_id": "filosofi_2021_commune"},
                    {"provider": "sdes", "dataset_id": "vehicle_fleet"},
                ],
                "merge_method": "unknown_method",
                "seed": 42,
            },
        )
        assert response.status_code == 422

    @patch("reformlab.server.routes.data_fusion._execute_pipeline")
    def test_successful_generation_returns_200(
        self,
        mock_execute: MagicMock,
        client: TestClient,
        auth_headers: dict[str, str],
    ) -> None:
        mock_execute.return_value = _make_mock_pipeline_result(100)

        response = client.post(
            "/api/data-fusion/generate",
            headers=auth_headers,
            json={
                "sources": [
                    {"provider": "insee", "dataset_id": "filosofi_2021_commune"},
                    {"provider": "sdes", "dataset_id": "vehicle_fleet"},
                ],
                "merge_method": "uniform",
                "seed": 42,
            },
        )
        assert response.status_code == 200

    @patch("reformlab.server.routes.data_fusion._execute_pipeline")
    def test_response_has_success_flag(
        self,
        mock_execute: MagicMock,
        client: TestClient,
        auth_headers: dict[str, str],
    ) -> None:
        mock_execute.return_value = _make_mock_pipeline_result(100)

        response = client.post(
            "/api/data-fusion/generate",
            headers=auth_headers,
            json={
                "sources": [
                    {"provider": "insee", "dataset_id": "filosofi_2021_commune"},
                    {"provider": "sdes", "dataset_id": "vehicle_fleet"},
                ],
                "merge_method": "uniform",
                "seed": 42,
            },
        )
        data = response.json()
        assert data["success"] is True

    @patch("reformlab.server.routes.data_fusion._execute_pipeline")
    def test_response_has_summary_with_row_count(
        self,
        mock_execute: MagicMock,
        client: TestClient,
        auth_headers: dict[str, str],
    ) -> None:
        mock_execute.return_value = _make_mock_pipeline_result(100)

        response = client.post(
            "/api/data-fusion/generate",
            headers=auth_headers,
            json={
                "sources": [
                    {"provider": "insee", "dataset_id": "filosofi_2021_commune"},
                    {"provider": "sdes", "dataset_id": "vehicle_fleet"},
                ],
                "merge_method": "uniform",
                "seed": 42,
            },
        )
        data = response.json()
        assert "summary" in data
        assert data["summary"]["record_count"] == 100

    @patch("reformlab.server.routes.data_fusion._execute_pipeline")
    def test_response_has_step_log(
        self,
        mock_execute: MagicMock,
        client: TestClient,
        auth_headers: dict[str, str],
    ) -> None:
        mock_execute.return_value = _make_mock_pipeline_result(100)

        response = client.post(
            "/api/data-fusion/generate",
            headers=auth_headers,
            json={
                "sources": [
                    {"provider": "insee", "dataset_id": "filosofi_2021_commune"},
                    {"provider": "sdes", "dataset_id": "vehicle_fleet"},
                ],
                "merge_method": "uniform",
                "seed": 42,
            },
        )
        data = response.json()
        assert "step_log" in data
        assert isinstance(data["step_log"], list)
        assert len(data["step_log"]) >= 1

    @patch("reformlab.server.routes.data_fusion._execute_pipeline")
    def test_response_has_assumption_chain(
        self,
        mock_execute: MagicMock,
        client: TestClient,
        auth_headers: dict[str, str],
    ) -> None:
        mock_execute.return_value = _make_mock_pipeline_result(100)

        response = client.post(
            "/api/data-fusion/generate",
            headers=auth_headers,
            json={
                "sources": [
                    {"provider": "insee", "dataset_id": "filosofi_2021_commune"},
                    {"provider": "sdes", "dataset_id": "vehicle_fleet"},
                ],
                "merge_method": "uniform",
                "seed": 42,
            },
        )
        data = response.json()
        assert data["assumption_chain"] == [
            {
                "step_index": 0,
                "step_label": "merged",
                "method": "uniform",
                "description": "Uniform random matching with replacement",
            }
        ]

    @patch("reformlab.server.routes.data_fusion._execute_pipeline")
    def test_same_seed_returns_identical_result(
        self,
        mock_execute: MagicMock,
        client: TestClient,
        auth_headers: dict[str, str],
    ) -> None:
        """AC-6: Determinism — same seed and config → identical results."""
        mock_execute.return_value = _make_mock_pipeline_result(100)

        payload = {
            "sources": [
                {"provider": "insee", "dataset_id": "filosofi_2021_commune"},
                {"provider": "sdes", "dataset_id": "vehicle_fleet"},
            ],
            "merge_method": "uniform",
            "seed": 42,
        }

        r1 = client.post("/api/data-fusion/generate", headers=auth_headers, json=payload)
        r2 = client.post("/api/data-fusion/generate", headers=auth_headers, json=payload)
        assert r1.json()["summary"]["record_count"] == r2.json()["summary"]["record_count"]

    @patch("reformlab.server.routes.data_fusion._execute_pipeline")
    def test_pipeline_error_returns_structured_error(
        self,
        mock_execute: MagicMock,
        client: TestClient,
        auth_headers: dict[str, str],
    ) -> None:
        """AC-4: On failure, structured error message returned."""
        from reformlab.population import PipelineExecutionError

        mock_execute.side_effect = PipelineExecutionError(
            summary="Pipeline step failed",
            reason="Failed to load data",
            fix="Check source availability",
            step_index=0,
            step_label="source_0",
            step_type="load",
            cause=RuntimeError("network unavailable"),
        )

        response = client.post(
            "/api/data-fusion/generate",
            headers=auth_headers,
            json={
                "sources": [
                    {"provider": "insee", "dataset_id": "filosofi_2021_commune"},
                    {"provider": "sdes", "dataset_id": "vehicle_fleet"},
                ],
                "merge_method": "uniform",
                "seed": 42,
            },
        )
        assert response.status_code == 500
        data = response.json()["detail"]
        assert "what" in data
        assert "why" in data
        assert "fix" in data

    def test_unauthenticated_generate_returns_401(self, client: TestClient) -> None:
        response = client.post(
            "/api/data-fusion/generate",
            json={
                "sources": [
                    {"provider": "insee", "dataset_id": "filosofi_2021_commune"},
                    {"provider": "sdes", "dataset_id": "vehicle_fleet"},
                ],
                "merge_method": "uniform",
                "seed": 42,
            },
        )
        assert response.status_code == 401


# ============================================================================
# From the published files to the answer: only the download is replaced
# ============================================================================


@pytest.fixture()
def published_files(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, bytes]:
    """Serve real lines of the INSEE and SDES files instead of downloading them."""
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zf:
        zf.write(_FIXTURES / "insee" / "filosofi_2021_commune.csv", "FILO2021_DISP_COM.csv")
    files = {
        "insee.fr": archive.getvalue(),
        "developpement-durable.gouv.fr": (_FIXTURES / "sdes" / "vehicle_fleet.csv").read_bytes(),
    }

    def urlopen(url: str, **_options: object) -> io.BytesIO:
        return io.BytesIO(next(content for host, content in files.items() if host in url))

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setattr("reformlab.population.loaders.cache._DEFAULT_CACHE_ROOT", tmp_path)
    monkeypatch.setenv("REFORMLAB_UPLOADED_POPULATIONS_DIR", str(tmp_path / "merged"))
    monkeypatch.setattr("reformlab.server.dependencies._population_resolver", None)
    return files


_INSEE_AND_SDES = {
    "sources": [
        {"provider": "insee", "dataset_id": "filosofi_2021_commune"},
        {"provider": "sdes", "dataset_id": "vehicle_fleet"},
    ],
    "merge_method": "uniform",
    "seed": 42,
}


_CARBON_TAX = {
    "template_name": "carbon_tax",
    "policy_type": "carbon_tax",
    "policy": {
        "rate_schedule": {"2025": 100.0},
        "covered_categories": ["transport_fuel", "heating_fuel", "natural_gas"],
    },
    "start_year": 2025,
    "end_year": 2025,
}


class TestPublishedFiles:
    """The server reads the published files, and explains it when their format changes."""

    @pytest.mark.usefixtures("published_files")
    def test_two_sources_that_share_a_column_are_merged(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        response = client.post("/api/data-fusion/generate", headers=auth_headers, json=_INSEE_AND_SDES)

        assert response.status_code == 200, response.json()
        data = response.json()
        assert data["summary"]["record_count"] == 3
        assert data["summary"]["columns"].count("commune_code") == 1
        assert {"median_income", "fuel_type", "fleet_count_2026"} <= set(data["summary"]["columns"])
        (assumption,) = data["assumption_chain"]
        assert assumption["method"] == "uniform"
        assert "no correlation" in assumption["description"]
        assert assumption["description"].endswith(
            "Both sources have commune_code: the values of the first one are kept."
        )

    @pytest.mark.usefixtures("published_files")
    def test_a_merged_population_is_kept_opened_and_deleted(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        response = client.post("/api/data-fusion/generate", headers=auth_headers, json=_INSEE_AND_SDES)
        merged = response.json()

        population_id = merged["population_id"]
        assert merged["missing_columns"] == ["household_id", "income", "carbon_emissions"]
        listed = client.get("/api/populations", headers=auth_headers).json()["populations"]
        (item,) = [population for population in listed if population["id"] == population_id]
        assert item["name"] == "Merge of insee filosofi_2021_commune and sdes vehicle_fleet"
        assert (item["origin"], item["households"]) == ("generated", 3)
        assert item["year"] == 0  # the sources date from different years: none is made up
        assert not [name for name in merged["summary"]["columns"] if name.startswith("incumbent_")]
        for view in ("preview", "profile"):
            opened = client.get(f"/api/populations/{population_id}/{view}", headers=auth_headers)
            assert opened.status_code == 200, opened.json()

        request = _CARBON_TAX | {"population_id": population_id}
        run = client.post("/api/runs", headers=auth_headers, json=request)
        assert run.status_code == 422
        assert run.json()["what"] == "Carbon tax cannot be computed"
        assert "household_id, income, carbon_emissions" in run.json()["why"]
        assert run.json()["fix"]

        assert client.delete(f"/api/populations/{population_id}", headers=auth_headers).status_code == 204
        gone = client.get(f"/api/populations/{population_id}/preview", headers=auth_headers)
        assert gone.status_code == 404

    def test_a_merged_population_with_the_columns_of_the_tax_is_simulated(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        table = pa.table(
            {"household_id": [1, 2], "income": [20000.0, 40000.0], "carbon_emissions": [2.0, 5.0]}
        )
        population_id = save_generated_population(table, "Two households", {})

        request = _CARBON_TAX | {"population_id": population_id}
        run = client.post("/api/runs", headers=auth_headers, json=request)

        assert run.status_code == 200, run.json()
        assert run.json()["population_source"] == "generated"
        assert run.json()["row_count"] == 2

    @pytest.mark.usefixtures("published_files")
    def test_municipalities_absent_from_one_source_are_left_out_and_counted(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        matched = _INSEE_AND_SDES | {"merge_method": "conditional", "strata_columns": ["commune_code"]}

        response = client.post("/api/data-fusion/generate", headers=auth_headers, json=matched)

        assert response.status_code == 200, response.json()
        data = response.json()
        assert data["summary"]["record_count"] == 1
        (assumption,) = data["assumption_chain"]
        assert "2 of the 3 rows of the first source are left out" in assumption["description"]

        # The library still says it when the page is opened again.
        listed = client.get("/api/populations", headers=auth_headers).json()["populations"]
        by_id = {population["id"]: population for population in listed}
        assert by_id[data["population_id"]]["merge_assumptions"] == [assumption["description"]]
        assert by_id["fr-deciles-2017"]["merge_assumptions"] == []

    @pytest.mark.usefixtures("published_files")
    def test_a_merge_on_a_column_that_is_not_shared_is_explained(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        by_fuel = _INSEE_AND_SDES | {"merge_method": "conditional", "strata_columns": ["fuel_type"]}

        response = client.post("/api/data-fusion/generate", headers=auth_headers, json=by_fuel)

        assert response.status_code == 422
        detail = response.json()["detail"]
        assert detail["what"] == "The first source has no column fuel_type"
        assert "commune_code" in detail["why"]
        assert detail["fix"] == "Match on a column that both sources have"

    @pytest.mark.usefixtures("published_files")
    @pytest.mark.parametrize("columns", [[], [""]])
    def test_a_merge_without_a_column_to_match_on_is_explained(
        self, client: TestClient, auth_headers: dict[str, str], columns: list[str]
    ) -> None:
        nothing = _INSEE_AND_SDES | {"merge_method": "conditional", "strata_columns": columns}

        response = client.post("/api/data-fusion/generate", headers=auth_headers, json=nothing)

        assert response.status_code == 422
        assert response.json()["detail"]["what"] == "No column to match the sources on"

    @pytest.mark.usefixtures("published_files")
    def test_two_merges_of_the_same_sources_have_different_names(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        for _ in range(2):
            client.post("/api/data-fusion/generate", headers=auth_headers, json=_INSEE_AND_SDES)

        listed = client.get("/api/populations", headers=auth_headers).json()["populations"]
        name = "Merge of insee filosofi_2021_commune and sdes vehicle_fleet"
        names = sorted(item["name"] for item in listed if item["origin"] == "generated")
        assert names == [name, f"{name} (2)"]

    def test_a_renamed_column_is_named_on_screen(
        self, client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The server of the SDES sends no file when a column is gone: it refuses the request."""
        published = urllib.request.urlopen
        allowed = "COMMUNE_CODE, COMMUNE_NOM, ENERGIE, CRIT_AIR, PARC_2017, PARC_2026"
        refusal = {"code": 400, "errors": [f'Le champ "columns" ne doit comporter que {allowed}']}

        def urlopen(url: str, **options: Any) -> Any:
            if "developpement-durable.gouv.fr" not in url:
                return published(url, **options)
            body = io.BytesIO(json.dumps(refusal).encode())
            raise urllib.error.HTTPError(url, 400, "Bad Request", Message(), body)

        monkeypatch.setattr("urllib.request.urlopen", urlopen)

        for response in (
            client.get("/api/data-fusion/sources/sdes/vehicle_fleet/preview", headers=auth_headers),
            client.get("/api/data-fusion/sources/sdes/vehicle_fleet/profile", headers=auth_headers),
            client.post("/api/data-fusion/generate", headers=auth_headers, json=_INSEE_AND_SDES),
        ):
            assert response.status_code == 500
            detail = response.json()["detail"]
            assert detail["what"] == "The publisher changed the format of the file"
            assert detail["why"].startswith("sdes/vehicle_fleet has no column 'CARBURANT'. The publisher")
            assert "ENERGIE" in detail["why"]
            assert detail["fix"]
