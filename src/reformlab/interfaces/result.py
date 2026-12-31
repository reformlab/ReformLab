# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a run gives back: its households year by year, its manifest, its indicators and its exports."""

from __future__ import annotations

import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from reformlab.interfaces.errors import RUN_AGAIN, HouseholdsNotKept, SimulationError
from reformlab.text import Text, listed

if TYPE_CHECKING:
    import pyarrow as pa
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

    from reformlab.governance.manifest import RunManifest
    from reformlab.indicators import IndicatorResult
    from reformlab.indicators.views import Bands, View
    from reformlab.orchestrator.panel import PanelOutput
    from reformlab.orchestrator.runner import YearState


A_FILE = Text("A full file", "Un fichier complet")


@dataclass(frozen=True)
class SimulationResult:
    """Result of a run.

    ``panel_output`` has one row per household and year: None if the run failed, or if it only kept
    its results by group. ``groups`` has them, see ``indicators/groups.py``: None when nobody asked
    for them yet, and ``by_group`` then computes them from the households. ``left_out`` has one row for each
    year simulated that the results do not keep, with the sum of each amount: see ``step_years``.
    """

    success: bool
    scenario_id: str
    yearly_states: dict[int, YearState]
    panel_output: PanelOutput | None
    manifest: RunManifest
    groups: pa.Table | None = None
    left_out: pa.Table | None = None

    def __repr__(self) -> str:
        years = sorted(self.yearly_states)
        return (
            f"SimulationResult({'SUCCESS' if self.success else 'FAILED'}, scenario={self.scenario_id!r}, "
            f"years={f'{years[0]}-{years[-1]}' if years else 'none'}, "
            f"rows={self.kept.shape[0] if self.kept is not None else 0}, "
            f"manifest={self.manifest.manifest_id!r})"
        )

    @property
    def kept(self) -> PanelOutput | pa.Table | None:
        """The most detailed table that the run kept: households, else groups, else none."""
        return self.panel_output if self.panel_output is not None else self.groups

    def by_group(self, *columns: str) -> pa.Table:
        """Return the table of groups that has these columns. It always has the tenths of households.

        Raises:
            HouseholdsNotKept: If the run kept other groups only.
            ValueError: If the results have no such groups.
        """
        from reformlab.indicators.groups import DECILE, group_columns, group_households

        others = [column for column in columns if column != DECILE]
        if self.groups is not None and {*others} <= {*group_columns(self.groups.schema)}:
            return self.groups
        names = listed(others)
        households = self.households(Text(f"The effect by {names.en}", f"L'effet par {names.fr}")).table
        return group_households(households, others)

    def view(
        self,
        name: str,
        by: Sequence[str] = (),
        year: int | None = None,
        bands: Bands | None = None,
        asked: Collection[str] | None = None,
    ) -> View:
        """Return the table of a chart: ``means``, ``spread``, ``distribution``, ``points`` or ``budget``.

        See ``indicators/views.py``. ``by`` takes ``year``, ``decile`` and the columns of the
        population that make groups. ``bands`` gives the lowest limit of ``distribution``, the highest and
        what separates two of them, in EUR. ``asked`` gives the types of policy that the ``budget`` compares
        with the law, all of them by default.
        """
        from reformlab.indicators.views import view_of

        return view_of(self, name, by, year, bands, asked)

    def households(self, need: Text = Text("This", "Ceci")) -> PanelOutput:
        """Return the table of households, or say why ``need`` cannot be done without it."""
        from reformlab.data.weights import unit_of
        from reformlab.indicators.groups import group_columns
        from reformlab.orchestrator.panel import meaning

        if self.panel_output is None and self.groups is not None:
            columns = [meaning(column) or column for column in group_columns(self.groups.schema)]
            raise HouseholdsNotKept(need, columns, unit_of(self.groups.column_names))
        if self.panel_output is None:
            raise SimulationError(
                Text("This run has no results", "Cette simulation n'a pas de résultats"),
                Text("It failed, or was not saved", "Elle a échoué, ou n'a pas été enregistrée"),
                RUN_AGAIN,
                status_code=409,
            )
        return self.panel_output

    def indicators(self, indicator_type: str, **options: Any) -> IndicatorResult:
        """Compute an indicator. The options are those of the function in ``indicators/tables.py``.

        - ``distributional``: statistics by tenth of households, or by ``group=`` a column of the results
        - ``fiscal``: revenue, cost and balance of the State each year
        - ``welfare``: winners and losers with another run, given as ``reform_result=``
        """
        from reformlab.indicators import budget, statistics_by_group, winners_and_losers

        if indicator_type == "distributional":
            need = Text("The median of each group", "La médiane de chaque groupe")
            return statistics_by_group(self.households(need).table, **options)
        if indicator_type == "fiscal":
            groups = self.groups if self.groups is not None else self.households().table
            return budget(groups, left_out=self.left_out, **options)
        if indicator_type == "welfare":
            other = options.pop("reform_result", None)
            if other is None:
                raise SimulationError(
                    Text.same("Winners and losers need two runs"),
                    Text.same("No other run was given"),
                    Text.same("Pass the other run as reform_result="),
                )
            need = Text("Finding who wins and who loses", "Trouver qui gagne et qui perd")
            return winners_and_losers(self.households(need).table, other.households(need).table, **options)
        raise SimulationError(
            Text.same(f"No indicator is called '{indicator_type}'"),
            Text.same("There are distributional, fiscal and welfare"),
            Text.same("Choose one of them"),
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
        return self.households(A_FILE).to_csv(path)

    def export_parquet(self, path: str | Path) -> Path:
        """Write the households, year by year, to a Parquet file that says which run they come from."""
        manifest = self.manifest
        about = {
            "reformlab_manifest_id": manifest.manifest_id,
            "reformlab_manifest_created_at": manifest.created_at,
            "reformlab_engine_version": manifest.engine_version,
            "reformlab_adapter_version": manifest.adapter_version,
        }
        return self.households(A_FILE).to_parquet(path, about)

    def plot_yearly(self, field: str, metric: str = "mean", **style: Any) -> tuple[Figure, Axes]:
        """Draw a column of the results year after year."""
        from reformlab.visualization.plotting import plot_yearly

        return plot_yearly(self.households(Text("This chart", "Ce graphique")).table, field, metric, **style)

    def plot_comparison(
        self, other: SimulationResult, field: str, metric: str = "mean", **style: Any
    ) -> tuple[Figure, Axes]:
        """Draw a column of this run and of another one by tenth of households, side by side."""
        from reformlab.visualization.plotting import plot_comparison

        mine, theirs = (result.indicators("distributional").table for result in (self, other))
        return plot_comparison(mine, theirs, field, metric, **style)
