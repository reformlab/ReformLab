# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a run gives back: its households year by year, its manifest, its indicators and its exports."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from reformlab.interfaces.errors import SimulationError

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

    from reformlab.governance.manifest import RunManifest
    from reformlab.indicators import IndicatorResult
    from reformlab.orchestrator.panel import PanelOutput
    from reformlab.orchestrator.runner import YearState


@dataclass(frozen=True)
class SimulationResult:
    """Result of a run. ``panel_output`` has one row per household and year, None if the run failed."""

    success: bool
    scenario_id: str
    yearly_states: dict[int, YearState]
    panel_output: PanelOutput | None
    manifest: RunManifest

    def __repr__(self) -> str:
        years = sorted(self.yearly_states)
        return (
            f"SimulationResult({'SUCCESS' if self.success else 'FAILED'}, scenario={self.scenario_id!r}, "
            f"years={f'{years[0]}-{years[-1]}' if years else 'none'}, "
            f"rows={self.panel_output.table.num_rows if self.panel_output else 0}, "
            f"manifest={self.manifest.manifest_id!r})"
        )

    def _panel(self) -> PanelOutput:
        """The table of results, or an error that says why there is none."""
        if self.panel_output is None:
            raise SimulationError(
                "Operation failed — No panel output available — Ensure the simulation completed successfully",
                fix="Ensure the simulation completed successfully",
            )
        return self.panel_output

    def indicators(self, indicator_type: str, **options: Any) -> IndicatorResult:
        """Compute an indicator. The options are those of the function in ``indicators/tables.py``.

        - ``distributional``: statistics by tenth of income, or by ``group=`` a column of the results
        - ``fiscal``: revenue, cost and balance of the State each year
        - ``welfare``: winners and losers with another run, given as ``reform_result=``
        """
        from reformlab.indicators import budget, statistics_by_group, winners_and_losers

        panel = self._panel().table
        if indicator_type == "distributional":
            return statistics_by_group(panel, **options)
        if indicator_type == "fiscal":
            return budget(panel, **options)
        if indicator_type == "welfare":
            other = options.pop("reform_result", None)
            if other is None:
                raise SimulationError(
                    "Winners and losers need two runs — No other run was given — Pass reform_result=",
                    fix="Pass the other run as reform_result=",
                )
            return winners_and_losers(panel, other._panel().table, **options)
        raise SimulationError(
            f"No indicator is called '{indicator_type}' — There are distributional, fiscal and welfare — "
            "Choose one of them",
            fix="Choose distributional, fiscal or welfare",
        )

    def export_replication_package(self, folder: Path) -> Path:
        """Write a ZIP file that lets someone else check this run: see ``governance/replication.py``."""
        from reformlab.governance.replication import export_replication_package

        return export_replication_package(self, folder)

    def export_manifest(self, path: str | Path) -> Path:
        """Write the policies, data, versions and assumptions of the run to a JSON file."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        manifest = json.loads(self.manifest.to_json())
        path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
        return path

    def export_csv(self, path: str | Path) -> Path:
        """Write the households, year by year, to a CSV file."""
        return self._panel().to_csv(path)

    def export_parquet(self, path: str | Path) -> Path:
        """Write the households, year by year, to a Parquet file that says which run they come from."""
        manifest = self.manifest
        about = {
            "reformlab_manifest_id": manifest.manifest_id,
            "reformlab_manifest_created_at": manifest.created_at,
            "reformlab_engine_version": manifest.engine_version,
            "reformlab_adapter_version": manifest.adapter_version,
        }
        return self._panel().to_parquet(path, about)

    def plot_yearly(self, field: str, metric: str = "mean", **style: Any) -> tuple[Figure, Axes]:
        """Draw a column of the results year after year."""
        from reformlab.visualization.plotting import plot_yearly

        return plot_yearly(self._panel().table, field, metric, **style)

    def plot_comparison(
        self, other: SimulationResult, field: str, metric: str = "mean", **style: Any
    ) -> tuple[Figure, Axes]:
        """Draw a column of this run and of another one by tenth of income, side by side."""
        from reformlab.visualization.plotting import plot_comparison

        mine, theirs = (result.indicators("distributional").table for result in (self, other))
        return plot_comparison(mine, theirs, field, metric, **style)
