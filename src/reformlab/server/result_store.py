# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Runs saved on disk, one folder each, so that they are still there after a restart.

``~/.reformlab/results/<run_id>/`` has:

- ``metadata.json``: what the list of runs shows. A run that failed only has this file;
- ``manifest.json``: the policies, the data and the assumptions;
- ``groups.parquet``: the results by group of households, see ``indicators/groups.py``. Runs saved
  before it existed do not have it: it is computed from the households;
- ``panel.parquet``: one row per household and year, unless the run only kept the groups;
- ``range.json``: the results with each other value of the inputs, once somebody has asked for them.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pyarrow as pa
import pyarrow.parquet as pq

from reformlab.governance.manifest import RunManifest
from reformlab.orchestrator.panel import PanelOutput
from reformlab.text import Written, read_written

if TYPE_CHECKING:
    from reformlab.interfaces.result import SimulationResult

logger = logging.getLogger(__name__)

# Raise it when what is saved of a run changes: those saved before then have to be run again
VERSION = 1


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
    portfolio_name: Written | None = None
    # What was computed, and on whom: a name can say something else, and a population can be deleted
    policies: list[dict[str, Any]] = field(default_factory=list)
    population_name: Written | None = None
    population_source: str | None = None  # "bundled" or "uploaded"
    keep: str = "households"  # or "groups"
    # None in a run of an older version, which did not keep them here
    investment_decisions: bool | None = None
    compare_with: str | None = None  # "current_law" or "no_carbon_tax"
    version: int = VERSION


class SavedPanel(PanelOutput):
    """The households of a saved run. They stay on disk until they are read, each time they are."""

    def __init__(self, path: Path) -> None:
        object.__setattr__(self, "_path", path)
        pq.read_metadata(path)  # a file that is not whole is found now

    _path: Path

    @property
    def table(self) -> pa.Table:
        return pq.read_table(self._path)

    @property
    def schema(self) -> pa.Schema:
        return pq.read_schema(self._path)

    @property
    def shape(self) -> tuple[int, int]:
        about = pq.read_metadata(self._path)
        return (about.num_rows, about.num_columns)


class ResultStore:
    """The folder of saved runs."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.folder = base_dir or Path.home() / ".reformlab" / "results"
        self.folder.mkdir(parents=True, exist_ok=True)

    def save_metadata(self, run_id: str, metadata: ResultMetadata) -> None:
        text = json.dumps(asdict(metadata), indent=2)
        self._write(run_id, "metadata.json", lambda path: path.write_text(text, encoding="utf-8"))

    def save_panel(self, run_id: str, panel_output: PanelOutput) -> None:
        self._write(run_id, "panel.parquet", panel_output.to_parquet)

    def save_groups(self, run_id: str, groups: pa.Table) -> None:
        self._write(run_id, "groups.parquet", lambda path: pq.write_table(groups, path))

    def save_manifest(self, run_id: str, manifest_json: str) -> None:
        self._write(run_id, "manifest.json", lambda path: path.write_text(manifest_json, encoding="utf-8"))

    def save_range(self, run_id: str, range_json: str) -> None:
        self._write(run_id, "range.json", lambda path: path.write_text(range_json, encoding="utf-8"))

    def load_range(self, run_id: str) -> str | None:
        path = self._folder(run_id) / "range.json"
        return path.read_text(encoding="utf-8") if path.exists() else None

    def get_metadata(self, run_id: str) -> ResultMetadata:
        return _read_metadata(self._file(run_id, "metadata.json"))

    def list_results(self) -> list[ResultMetadata]:
        """Return all the runs, the last one first. One that cannot be read is left out."""
        results = []
        for path in self.folder.glob("*/metadata.json"):
            try:
                results.append(_read_metadata(path))
            except Exception:
                logger.warning("event=corrupt_metadata run_id=%s", path.parent.name)
        return sorted(results, key=lambda run: datetime.fromisoformat(run.timestamp), reverse=True)

    def has_results(self, run_id: str) -> bool:
        """Say whether the results of a run are there, by household or by group."""
        return any((self._folder(run_id) / name).exists() for name in ("panel.parquet", "groups.parquet"))

    def load_panel(self, run_id: str) -> PanelOutput:
        path = self._file(run_id, "panel.parquet")
        try:
            return SavedPanel(path)
        except Exception as exc:
            raise ResultStoreError(f"panel.parquet of run {run_id!r} cannot be read: {exc}") from exc

    def load_groups(self, run_id: str) -> pa.Table:
        path = self._file(run_id, "groups.parquet")
        try:
            return pq.read_table(path)
        except Exception as exc:
            raise ResultStoreError(f"groups.parquet of run {run_id!r} cannot be read: {exc}") from exc

    def load_manifest(self, run_id: str) -> RunManifest:
        path = self._file(run_id, "manifest.json")
        try:
            return RunManifest.from_json(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ResultStoreError(f"manifest.json of run {run_id!r} cannot be read: {exc}") from exc

    def load_from_disk(self, run_id: str) -> SimulationResult | None:
        """Return a saved run, without the state of each year. None when its results cannot be read."""
        from reformlab.interfaces.result import SimulationResult

        try:
            metadata = self.get_metadata(run_id)
        except ResultStoreError:
            return None
        panel, groups = self._read(run_id, self.load_panel), self._read(run_id, self.load_groups)
        if panel is None and groups is None:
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
            groups=groups,
        )

    def _read[Table](self, run_id: str, load: Callable[[str], Table]) -> Table | None:
        """Read a table of a run, or return None when it is not there or cannot be read."""
        try:
            return load(run_id)
        except ResultNotFound:
            return None
        except ResultStoreError as exc:
            logger.warning("event=saved_run_unreadable run_id=%s error=%s", run_id, exc)
            return None

    def delete_result(self, run_id: str) -> None:
        folder = self._folder(run_id)
        if not folder.exists():
            raise ResultNotFound(f"No saved run {run_id!r}")
        shutil.rmtree(folder)

    def _folder(self, run_id: str) -> Path:
        """Return the folder of a run, which can only be directly in the store."""
        folder = (self.folder / run_id).resolve()
        if folder.parent != self.folder.resolve():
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
    data = {"version": 0, **json.loads(path.read_text(encoding="utf-8"))}
    known = {one.name for one in fields(ResultMetadata)}  # older runs have more
    for name in ("portfolio_name", "population_name"):
        if data.get(name) is not None:
            data[name] = read_written(data[name])
    return ResultMetadata(**{name: value for name, value in data.items() if name in known})
