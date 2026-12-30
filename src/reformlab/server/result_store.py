# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Runs saved on disk, one folder each, so that they are still there after a restart.

``~/.reformlab/results/<run_id>/`` has ``metadata.json``, ``panel.parquet`` and ``manifest.json``.
A run that failed only has the first one.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pyarrow.parquet as pq

from reformlab.governance.manifest import RunManifest
from reformlab.orchestrator.panel import PanelOutput

if TYPE_CHECKING:
    from reformlab.interfaces.result import SimulationResult

logger = logging.getLogger(__name__)


class ResultStoreError(Exception):
    """A run cannot be read, or its identifier is not one."""


class ResultNotFound(ResultStoreError):
    """No run has this identifier."""


@dataclass(frozen=True)
class ResultMetadata:
    """What the list of runs shows. Dates are ISO 8601, in UTC."""

    run_id: str
    timestamp: str
    run_kind: str  # "scenario" for one policy, "portfolio" for a set
    start_year: int
    end_year: int
    population_id: str | None
    seed: int | None
    row_count: int
    manifest_id: str  # empty when the run failed, as scenario_id
    scenario_id: str
    adapter_version: str  # "unknown" when the run failed
    started_at: str
    finished_at: str
    status: str  # "completed" or "failed"
    template_name: str | None = None
    policy_type: str | None = None
    portfolio_name: str | None = None
    portfolio_policy_count: int | None = None
    population_source: str | None = None  # "bundled", "uploaded" or "generated"


class ResultStore:
    """The folder of saved runs."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self._base_dir = base_dir or Path.home() / ".reformlab" / "results"
        self._base_dir.mkdir(parents=True, exist_ok=True)

    def save_metadata(self, run_id: str, metadata: ResultMetadata) -> None:
        text = json.dumps(asdict(metadata), indent=2)
        self._write(run_id, "metadata.json", lambda path: path.write_text(text, encoding="utf-8"))

    def save_panel(self, run_id: str, panel_output: PanelOutput) -> None:
        self._write(run_id, "panel.parquet", panel_output.to_parquet)

    def save_manifest(self, run_id: str, manifest_json: str) -> None:
        self._write(run_id, "manifest.json", lambda path: path.write_text(manifest_json, encoding="utf-8"))

    def get_metadata(self, run_id: str) -> ResultMetadata:
        return _read_metadata(self._file(run_id, "metadata.json"))

    def list_results(self) -> list[ResultMetadata]:
        """Return all the runs, the last one first. One that cannot be read is left out."""
        results = []
        for path in self._base_dir.glob("*/metadata.json"):
            try:
                results.append(_read_metadata(path))
            except Exception:
                logger.warning("event=corrupt_metadata run_id=%s", path.parent.name)
        return sorted(results, key=lambda run: datetime.fromisoformat(run.timestamp), reverse=True)

    def has_panel(self, run_id: str) -> bool:
        return (self._folder(run_id) / "panel.parquet").exists()

    def load_panel(self, run_id: str) -> PanelOutput:
        path = self._file(run_id, "panel.parquet")
        try:
            return PanelOutput(pq.read_table(path))
        except Exception as exc:
            raise ResultStoreError(f"panel.parquet of run {run_id!r} cannot be read: {exc}") from exc

    def load_manifest(self, run_id: str) -> RunManifest:
        path = self._file(run_id, "manifest.json")
        try:
            return RunManifest.from_json(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ResultStoreError(f"manifest.json of run {run_id!r} cannot be read: {exc}") from exc

    def load_from_disk(self, run_id: str) -> SimulationResult | None:
        """Return a saved run, without the state of each year. None when its rows cannot be read."""
        from reformlab.interfaces.result import SimulationResult

        try:
            metadata, panel = self.get_metadata(run_id), self.load_panel(run_id)
        except ResultNotFound:
            return None
        except ResultStoreError:
            logger.warning("event=saved_run_unreadable run_id=%s", run_id)
            return None
        try:
            manifest = self.load_manifest(run_id)
        except ResultStoreError:
            manifest = RunManifest(
                manifest_id=metadata.manifest_id or "unknown",
                created_at=metadata.started_at,
                engine_version="unknown",
                adapter_version=metadata.adapter_version,
            )
        return SimulationResult(
            success=metadata.status == "completed",
            scenario_id=metadata.scenario_id,
            yearly_states={},
            panel_output=panel,
            manifest=manifest,
        )

    def delete_result(self, run_id: str) -> None:
        folder = self._folder(run_id)
        if not folder.exists():
            raise ResultNotFound(f"No saved run {run_id!r}")
        shutil.rmtree(folder)

    def _folder(self, run_id: str) -> Path:
        """Return the folder of a run, which can only be directly in the store."""
        folder = (self._base_dir / run_id).resolve()
        if folder.parent != self._base_dir.resolve():
            raise ResultStoreError(f"Invalid run_id: {run_id!r}")
        return folder

    def _file(self, run_id: str, name: str) -> Path:
        path = self._folder(run_id) / name
        if not path.exists():
            raise ResultNotFound(f"No {name} for run {run_id!r}")
        return path

    def _write(self, run_id: str, name: str, write: Callable[[Path], Any]) -> None:
        """Write a file under another name first: a crash never leaves half a file."""
        folder = self._folder(run_id)
        folder.mkdir(parents=True, exist_ok=True)
        draft = folder / f".{name}.tmp"
        try:
            write(draft)
            os.replace(draft, folder / name)
        finally:
            draft.unlink(missing_ok=True)


def _read_metadata(path: Path) -> ResultMetadata:
    data = json.loads(path.read_text(encoding="utf-8"))
    known = {field.name for field in fields(ResultMetadata)}  # older runs have more
    return ResultMetadata(**{name: value for name, value in data.items() if name in known})
