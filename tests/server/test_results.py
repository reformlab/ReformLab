# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Saved runs: listed, read again after a restart, compared, exported and deleted."""

from __future__ import annotations

import io
import json
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from reformlab.governance.manifest import RunManifest
from reformlab.orchestrator.panel import PanelOutput
from reformlab.server.result_store import ResultMetadata, ResultNotFound, ResultStore, ResultStoreError

RUN = ResultMetadata(
    run_id="run-1",
    timestamp="2026-03-07T22:00:00+00:00",
    run_kind="scenario",
    start_year=2025,
    end_year=2025,
    population_id=None,
    seed=42,
    row_count=3,
    manifest_id="manifest-1",
    scenario_id="scenario-1",
    adapter_version="1.0.0",
    started_at="2026-03-07T22:00:00+00:00",
    finished_at="2026-03-07T22:00:05+00:00",
    status="completed",
    template_name="carbon_tax",
    policy_type="carbon_tax",
)
MANIFEST = RunManifest(
    "manifest-1", RUN.started_at, "0.1.0", "1.0.0", policy={"rate_schedule": {"2025": 44.0}}
)

_POLICY = {
    "name": {"en": "Tax", "fr": "Taxe"},
    "policy_type": "carbon_tax",
    "rate_schedule": {"2025": 80.0},
    "parameters": {},
}


def _panel(tax: float = 100.0) -> PanelOutput:
    return PanelOutput(
        pa.table(
            {
                "household_id": [1, 2, 3],
                "year": [2025] * 3,
                "income": [10_000.0, 20_000.0, 30_000.0],
                "disposable_income": [10_000.0 - tax, 20_000.0 - tax, 30_000.0 + tax],
                "carbon_tax": [tax] * 3,
                "region_code": ["11", "11", "24"],
            }
        )
    )


def _save(store: ResultStore, run_id: str = "run-1", tax: float = 100.0, **changes: Any) -> ResultMetadata:
    run = replace(RUN, run_id=run_id, **changes)
    store.save_metadata(run_id, run)
    store.save_panel(run_id, _panel(tax))
    store.save_manifest(run_id, MANIFEST.to_json())
    return run


class TestStore:
    def test_a_run_is_read_as_it_was_saved(self, store: ResultStore) -> None:
        run = _save(store)

        assert store.get_metadata("run-1") == run
        loaded = store.load_from_disk("run-1")
        assert loaded is not None and loaded.success and loaded.panel_output is not None
        assert loaded.panel_output.table.equals(_panel().table)
        assert loaded.manifest == MANIFEST

    def test_the_last_run_comes_first(self, store: ResultStore) -> None:
        for day in (2, 9, 5):
            _save(store, f"run-{day}", timestamp=f"2026-03-0{day}T00:00:00+00:00")
        _save(store, "run-7", timestamp="2026-03-07T00:00:00")  # no time zone

        assert [run.run_id for run in store.list_results()] == ["run-9", "run-7", "run-5", "run-2"]

    def test_without_its_manifest_nothing_says_what_a_run_is_compared_with(
        self, store: ResultStore, tmp_path: Path
    ) -> None:
        _save(store)
        (tmp_path / "results" / "run-1" / "manifest.json").write_text("{")

        assert store.load_from_disk("run-1") is None

    def test_without_its_rows_a_run_has_no_figures(self, store: ResultStore, tmp_path: Path) -> None:
        _save(store)
        (tmp_path / "results" / "run-1" / "panel.parquet").write_bytes(b"not parquet")

        assert store.load_from_disk("run-1") is None
        with pytest.raises(ResultStoreError, match="panel.parquet"):
            store.load_panel("run-1")

    def test_a_file_is_never_half_written(self, store: ResultStore, tmp_path: Path) -> None:
        _save(store)

        class Stops(PanelOutput):
            def to_parquet(self, path: str | Path, about: object = None) -> Path:
                Path(path).write_bytes(b"half")
                raise OSError("Disk full")

        with pytest.raises(OSError, match="Disk full"):
            store.save_panel("run-1", Stops(_panel().table))

        assert store.load_panel("run-1").shape[0] == 3
        assert not list((tmp_path / "results").rglob("*.tmp"))

    @pytest.mark.parametrize("run_id", ["../secrets", "run-1/../../secrets", "/etc", "a/b", "."])
    def test_an_identifier_cannot_leave_the_folder(self, run_id: str, store: ResultStore) -> None:
        for action in (store.get_metadata, store.load_panel, store.load_manifest, store.delete_result):
            with pytest.raises(ResultStoreError, match="Invalid run_id"):
                action(run_id)

    def test_a_deleted_run_is_gone(self, store: ResultStore) -> None:
        _save(store)
        store.delete_result("run-1")

        assert store.list_results() == []
        for action in (store.get_metadata, store.delete_result):
            with pytest.raises(ResultNotFound):
                action("run-1")


class TestRoutes:
    def test_a_login_is_needed(self, client: TestClient) -> None:
        assert client.get("/api/results").status_code == 401
        assert client.post("/api/comparison", json={"run_ids": ["a", "b"]}).status_code == 401

    def test_the_list_says_which_runs_still_have_their_rows(
        self, runs_api: TestClient, store: ResultStore
    ) -> None:
        _save(store)
        store.save_metadata("run-2", replace(RUN, run_id="run-2", status="failed", row_count=0))

        listed = {run["run_id"]: run for run in runs_api.get("/api/results").json()}

        assert listed["run-1"]["data_available"] is True
        assert (listed["run-2"]["status"], listed["run-2"]["data_available"]) == ("failed", False)
        assert (listed["run-1"]["template_name"], listed["run-1"]["population_id"]) == ("carbon_tax", None)

    @pytest.mark.parametrize(
        ("record", "problem", "title"),
        [
            # What this version wrote before: a name of the comparison that is not one any more
            ({"version": None, "compare_with": "no_carbon_tax", "portfolio_name": "green"}, "older", "green"),
            ({"version": None, "start_year": None, "runtime_mode": "live"}, "older", "carbon_tax"),
            (
                {"version": None, "template_name": None, "policies": [{"name": "tax"}, {"name": "voucher"}]},
                "older",
                {"en": "tax + voucher", "fr": "tax + voucher"},
            ),
            ({"version": 1, "policies": [_POLICY], "portfolio_name": "green"}, "older", "green"),
            ({"version": 0, "timestamp": "last week", "portfolio_name": {"de": "?"}}, "older", None),
            ({"compare_with": "no_carbon_tax", "portfolio_name": "green"}, "damaged", "green"),
            ({"policies": [{"policy_type": "a type nobody knows", "name": "x"}]}, "damaged", "carbon_tax"),
            ({"policies": 3}, "damaged", "carbon_tax"),
            ({"timestamp": 12}, "damaged", "carbon_tax"),
            ("{not json", "damaged", None),
            ("[]", "damaged", None),
            (None, "damaged", None),
        ],
    )
    def test_a_run_that_cannot_be_read_stays_in_the_list_and_hides_no_other(
        self,
        record: dict[str, Any] | str | None,
        problem: str,
        title: dict[str, str] | str | None,
        runs_api: TestClient,
        store: ResultStore,
        tmp_path: Path,
    ) -> None:
        _save(store, "good", timestamp="2026-03-08T00:00:00+00:00")
        _save(store, "bad")
        path = tmp_path / "results" / "bad" / "metadata.json"
        if isinstance(record, dict):
            written = {**asdict(RUN), "run_id": "good", **record}
            for name in [name for name, value in record.items() if value is None]:
                del written[name]
            path.write_text(json.dumps(written))
        elif record is None:
            path.unlink()
        else:
            path.write_text(record)

        listed = {run["run_id"]: run for run in runs_api.get("/api/results").json()}
        assert set(listed) == {"good", "bad"}
        assert listed["good"]["problem"] is None and listed["good"]["data_available"] is True
        said = {"older": "Faite avec une version antérieure", "damaged": "abîmés"}
        bad, text = listed["bad"], said[problem]
        assert text in bad["problem"]["fr"] and "relancez-la" in bad["problem"]["fr"]
        assert (bad["portfolio_name"], bad["data_available"]) == (title, False)
        # Two runs of the same name differ by their policies, when the record still gives them
        written = record.get("policies") if isinstance(record, dict) else None
        assert bad["policies"] == ([_POLICY] if written == [_POLICY] else [])
        assert datetime.fromisoformat(bad["timestamp"]).tzinfo is not None

        assert runs_api.get("/api/results/good").json()["data_available"] is True
        assert runs_api.get("/api/results/bad").status_code < 500
        assert runs_api.delete("/api/results/bad").status_code == 204
        assert [run["run_id"] for run in runs_api.get("/api/results").json()] == ["good"]

    def test_a_run_of_an_older_version_says_to_run_it_again(
        self, runs_api: TestClient, store: ResultStore
    ) -> None:
        _save(store, "old", version=0)
        _save(store, "new")

        assert runs_api.get("/api/results/old").json()["data_available"] is False
        for answer in (
            runs_api.get("/api/results/old/export/csv"),
            runs_api.post("/api/indicators/effects", json={"run_id": "old"}),
            runs_api.post("/api/indicators/sensitivity", json={"run_id": "old"}),
            runs_api.post("/api/comparison", json={"run_ids": ["new", "old"]}),
        ):
            assert answer.status_code == 409
            assert "plus ancienne de ReformLab" in answer.json()["why"]["fr"]
            assert answer.json()["fix"]["fr"] == "Relancez la simulation"

    def test_a_run_with_a_type_of_policy_that_no_longer_exists_says_to_run_it_again(
        self, runs_api: TestClient, store: ResultStore
    ) -> None:
        _save(store, "gone", policies=[{**_POLICY, "policy_type": "scrappage_bonus"}])
        _save(store, "new", policies=[_POLICY])

        assert runs_api.get("/api/results/gone").status_code == 200
        for answer in (
            runs_api.post("/api/indicators/effects", json={"run_id": "gone"}),
            runs_api.post("/api/indicators/sensitivity", json={"run_id": "gone"}),
            runs_api.post("/api/comparison", json={"run_ids": ["new", "gone"]}),
        ):
            assert answer.status_code == 409, answer.text
            assert answer.json()["fix"]["fr"] == "Relancez la simulation"

    def test_the_detail_describes_the_run(self, runs_api: TestClient, store: ResultStore) -> None:
        _save(
            store,
            run_kind="portfolio",
            template_name=None,
            portfolio_name="green",
            population_source="uploaded",
        )

        detail = runs_api.get("/api/results/run-1").json()

        assert (detail["portfolio_name"], detail["population_source"]) == ("green", "uploaded")
        assert (detail["seed"], detail["manifest_id"], detail["data_available"]) == (42, "manifest-1", True)
        assert (detail["columns"], detail["investment_decisions"]) == (_panel().table.column_names, False)

    def test_both_files_hold_every_row(self, runs_api: TestClient, store: ResultStore) -> None:
        _save(store)

        parquet = runs_api.get("/api/results/run-1/export/parquet")
        csv = runs_api.get("/api/results/run-1/export/csv")

        assert pq.read_table(io.BytesIO(parquet.content)).equals(_panel().table)
        assert pa_csv.read_csv(io.BytesIO(csv.content))["disposable_income"].to_pylist() == [
            9_900,
            19_900,
            30_100,
        ]
        assert "reformlab-run-1.csv" in csv.headers["content-disposition"]
        assert runs_api.get("/api/results/run-1/export/xlsx").status_code == 422

    def test_a_run_without_rows_cannot_be_used(self, runs_api: TestClient, store: ResultStore) -> None:
        store.save_metadata("run-1", RUN)
        _save(store, "run-2")

        for answer in (
            runs_api.get("/api/results/run-1/export/csv"),
            runs_api.post("/api/indicators/distributional", json={"run_id": "run-1"}),
            runs_api.post("/api/comparison", json={"run_ids": ["run-1", "run-2"]}),
        ):
            assert answer.status_code == 409
            assert "no longer stored" in answer.json()["why"]["en"]

    def test_an_unknown_run_is_a_404(self, runs_api: TestClient, store: ResultStore) -> None:
        _save(store)
        for answer in (
            runs_api.get("/api/results/missing"),
            runs_api.delete("/api/results/missing"),
            runs_api.get("/api/results/missing/export/csv"),
            runs_api.post("/api/indicators/fiscal", json={"run_id": "missing"}),
            runs_api.post("/api/comparison", json={"run_ids": ["run-1", "missing"]}),
        ):
            assert answer.status_code == 404
            assert "missing" in answer.json()["what"]["en"]

    @pytest.mark.parametrize("run_id", ["..%2Fetc%2Fpasswd", "....//....//etc", "%2E%2E"])
    def test_an_address_cannot_leave_the_folder(self, run_id: str, runs_api: TestClient) -> None:
        for path in (f"/api/results/{run_id}", f"/api/results/{run_id}/export/csv"):
            assert runs_api.get(path).status_code in (400, 404)
        assert runs_api.delete(f"/api/results/{run_id}").status_code in (400, 404, 405)

    def test_a_deleted_run_is_gone_from_memory_too(self, runs_api: TestClient, store: ResultStore) -> None:
        _save(store)
        assert runs_api.get("/api/results/run-1").json()["data_available"]

        assert runs_api.delete("/api/results/run-1").status_code == 204
        assert runs_api.get("/api/results/run-1").status_code == 404


class TestIndicators:
    @staticmethod
    def _values(answer: Any, *keys: str) -> dict[tuple[Any, ...], float]:
        assert answer.status_code == 200, answer.text
        data = answer.json()["data"]
        return dict(zip(zip(*(data[key] for key in keys), strict=True), data["value"], strict=True))

    def test_figures_of_a_saved_run(self, runs_api: TestClient, store: ResultStore) -> None:
        _save(store)

        fiscal = runs_api.post("/api/indicators/fiscal", json={"run_id": "run-1"})
        assert self._values(fiscal, "metric", "year")[("revenue", 2025)] == 300.0
        by_region = runs_api.post(
            "/api/indicators/distributional", json={"run_id": "run-1", "group_by": "region_code"}
        )
        figures = self._values(by_region, "field_name", "region_code", "metric")
        assert figures[("income", "11", "mean")] == 15_000.0
        by_tenth = runs_api.post(
            "/api/indicators/distributional", json={"run_id": "run-1", "income_field": "disposable_income"}
        )
        figures = self._values(by_tenth, "field_name", "decile", "metric")
        # Three households share ten tenths: each is in the one where its third of them starts.
        assert [figures[("carbon_tax", tenth, "sum")] for tenth in (1, 4, 7)] == [100.0] * 3

    @pytest.mark.parametrize(
        ("name", "text"), [("welfare", "two runs"), ("unknown", "unknown"), ("distributional", "no such")]
    )
    def test_what_is_not_an_indicator_of_one_run(
        self, name: str, text: str, runs_api: TestClient, store: ResultStore
    ) -> None:
        _save(store)
        answer = runs_api.post(f"/api/indicators/{name}", json={"run_id": "run-1", "group_by": "size"})

        assert answer.status_code == 422
        assert text in answer.json()["what"]["en"]


class TestComparison:
    def test_runs_are_compared_under_the_names_of_their_policies(
        self, runs_api: TestClient, store: ResultStore
    ) -> None:
        _save(store, "one", tax=100.0)
        _save(store, "two", tax=150.0)
        _save(store, "set", tax=200.0, portfolio_name="green")

        answer = runs_api.post(
            "/api/comparison", json={"run_ids": ["one", "two", "set"], "baseline_run_id": "two"}
        )

        assert answer.status_code == 200, answer.text
        body = answer.json()
        assert body["labels"] == ["carbon_tax", "carbon_tax_2", "green"]
        assert body["baseline"] == "carbon_tax_2"
        fiscal = body["comparisons"]["fiscal"]
        row = fiscal["metric"].index("revenue")
        assert [fiscal[name][row] for name in body["labels"]] == [300.0, 450.0, 600.0]
        assert (fiscal["delta_carbon_tax"][row], fiscal["delta_green"][row]) == (-150.0, 150.0)
        welfare = body["comparisons"]["welfare"]
        assert "carbon_tax_2" not in welfare  # the others are compared with it
        changes = zip(welfare["metric"], welfare["green"], strict=True)
        assert sum(value for metric, value in changes if metric == "net_change") == -50.0

    def test_each_run_keeps_its_own_name(self, runs_api: TestClient, store: ResultStore) -> None:
        for run_id, name in (("one", "a"), ("two", "a"), ("three", "a_2")):
            _save(store, run_id, portfolio_name=name)

        answer = runs_api.post("/api/comparison", json={"run_ids": ["one", "two", "three"]})

        assert answer.json()["labels"] == ["a", "a_3", "a_2"]

    @pytest.mark.parametrize(
        ("request_", "text"),
        [
            ({"run_ids": []}, "0 runs"),
            ({"run_ids": ["one"]}, "1 runs"),
            ({"run_ids": list("abcdef")}, "6 runs"),
            ({"run_ids": ["one", "one"]}, "twice"),
            ({"run_ids": ["one", "two"], "baseline_run_id": "three"}, "baseline_run_id"),
            ({"run_ids": ["one", "two"], "group_by": "size"}, "cannot be compared"),
            ({"run_ids": ["one", "column"]}, "cannot be compared"),
            ({"run_ids": ["one", "tax households"]}, "do not count the same thing"),
        ],
    )
    def test_comparisons_that_are_refused(
        self, request_: dict[str, Any], text: str, runs_api: TestClient, store: ResultStore
    ) -> None:
        for name in ("one", "two"):
            _save(store, name)
        _save(store, "column", template_name="decile")
        _save(store, "tax households")
        declarations = _panel().table.append_column("tax_parts", pa.array([1.0, 2.0, 1.5]))
        store.save_panel("tax households", PanelOutput(declarations))

        answer = runs_api.post("/api/comparison", json=request_)

        assert answer.status_code == 422
        assert text in answer.json()["what"]["en"]


def test_the_server_keeps_in_memory_only_the_runs_read_last() -> None:
    """The limit is a size: ten runs of a large population would not hold in the memory of a small server."""
    from reformlab.interfaces.result import SimulationResult
    from reformlab.server.dependencies import ResultCache

    panel = _panel()
    cache = ResultCache(max_bytes=2 * panel.table.nbytes)
    for run_id in ("a", "b"):
        cache.store(run_id, SimulationResult(True, {}, [], panel, MANIFEST))
    assert cache.get("a") is not None  # read again: "b" is now the oldest
    cache.store("c", SimulationResult(True, {}, [], panel, MANIFEST))
    assert [cache.has_results(run_id) for run_id in ("a", "b", "c")] == [True, False, True]

    alone = ResultCache(max_bytes=0)
    alone.store("a", SimulationResult(True, {}, [], panel, MANIFEST))
    assert alone.has_results("a")  # the run that is being read always stays
