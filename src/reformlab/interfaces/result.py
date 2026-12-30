# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a run gives back: its households year by year, its manifest, its indicators and its exports."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from reformlab.interfaces.errors import SimulationError

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

    from reformlab.governance.manifest import RunManifest
    from reformlab.governance.replication import ReplicationPackageMetadata
    from reformlab.indicators.types import IndicatorResult
    from reformlab.orchestrator.panel import PanelOutput
    from reformlab.orchestrator.types import YearState


@dataclass(frozen=True)
class SimulationResult:
    """Result of a simulation run with notebook-friendly display.

    Provides access to yearly states, panel output, manifest, and
    computed indicators. Immutable after construction.

    Attributes:
        success: Whether the simulation completed successfully.
        scenario_id: Identifier for the scenario that was run.
        yearly_states: Dictionary mapping year to state for completed years.
        panel_output: Stacked panel dataset (household × year), or None if failed.
        manifest: Run manifest with provenance and parameters.
        metadata: Additional execution metadata.
    """

    success: bool
    scenario_id: str
    yearly_states: dict[int, YearState]
    panel_output: PanelOutput | None
    manifest: RunManifest
    metadata: dict[str, Any] = field(default_factory=dict)

    def __repr__(self) -> str:
        """Return notebook-friendly representation showing key run information."""
        years = sorted(self.yearly_states.keys())
        year_range = f"{years[0]}-{years[-1]}" if years else "none"
        rows = self.panel_output.table.num_rows if self.panel_output else 0
        status = "SUCCESS" if self.success else "FAILED"
        return (
            f"SimulationResult({status}, scenario={self.scenario_id!r}, "
            f"years={year_range}, rows={rows}, manifest={self.manifest.manifest_id!r})"
        )

    def _panel(self) -> PanelOutput:
        """The table of results, or an error that says why there is none."""
        if self.panel_output is None:
            raise SimulationError(
                "Operation failed — No panel output available — Ensure the simulation completed successfully",
                fix="Ensure the simulation completed successfully",
            )
        return self.panel_output

    def indicators(
        self,
        indicator_type: str,
        **kwargs: Any,
    ) -> IndicatorResult:
        """Compute indicators from panel output.

        Args:
            indicator_type: Type of indicator to compute
                (e.g., "distributional", "geographic", "welfare", "fiscal").
            **kwargs: Additional arguments passed to indicator computation.

        Returns:
            IndicatorResult with computed indicator data.

        Raises:
            SimulationError: If panel output is not available or indicator
                type is invalid.

        Example:
            >>> result = run_scenario(config)
            >>> indicators = result.indicators("distributional")
        """
        panel = self._panel()
        from reformlab.indicators import (
            compute_distributional_indicators,
            compute_fiscal_indicators,
            compute_geographic_indicators,
            compute_welfare_indicators,
        )

        indicator_type_lower = indicator_type.lower()

        if indicator_type_lower == "distributional":
            from reformlab.indicators.types import DistributionalConfig

            config = DistributionalConfig(
                income_field=kwargs.pop("income_field", "income"),
                by_year=kwargs.pop("by_year", False),
            )
            return compute_distributional_indicators(panel, config=config)
        elif indicator_type_lower == "geographic":
            from reformlab.indicators.types import GeographicConfig

            config_geo = GeographicConfig(
                region_field=kwargs.pop("region_field", "region_code"),
                by_year=kwargs.pop("by_year", False),
            )
            return compute_geographic_indicators(panel, config=config_geo)
        elif indicator_type_lower == "welfare":
            from reformlab.indicators.types import WelfareConfig

            reform_panel = kwargs.pop("reform_panel", None)
            reform_result = kwargs.pop("reform_result", None)

            if reform_panel is None and reform_result is not None:
                reform_panel = getattr(reform_result, "panel_output", None)

            if reform_panel is None:
                raise SimulationError(
                    "Welfare indicator computation failed — No reform panel provided — "
                    "Pass reform_result=<SimulationResult> or reform_panel=<PanelOutput>",
                    fix="Pass reform_result=<SimulationResult> or reform_panel=<PanelOutput>",
                )

            config_welfare = WelfareConfig(
                welfare_field=kwargs.pop("welfare_field", "disposable_income"),
                threshold=kwargs.pop("threshold", 0.0),
            )
            return compute_welfare_indicators(
                panel,
                reform_panel,
                config=config_welfare,
            )
        elif indicator_type_lower == "fiscal":
            from reformlab.indicators.types import FiscalConfig

            revenue_fields = list(kwargs.pop("revenue_fields", None) or [])
            cost_fields = list(kwargs.pop("cost_fields", None) or [])
            # Auto-detect fiscal columns when none explicitly configured
            if not revenue_fields and not cost_fields:
                _rev_suffixes = ("_revenue", "_tax", "_levy", "_duty")
                column_names = panel.table.schema.names
                revenue_fields = [
                    c for c in column_names if any(c.endswith(s) for s in _rev_suffixes)
                ]
                # Revenue handed back to households is spending.
                cost_fields = [c for c in column_names if c.endswith("redistribution")]
            config_fiscal = FiscalConfig(
                revenue_fields=revenue_fields,
                cost_fields=cost_fields,
                by_year=kwargs.pop("by_year", False),
            )
            return compute_fiscal_indicators(panel, config=config_fiscal)
        else:
            raise SimulationError(
                f"Indicator computation failed — Unknown indicator type '{indicator_type}' — "
                "Use one of: distributional, geographic, welfare, fiscal",
                fix="Use one of the supported indicator types: distributional, geographic, welfare, fiscal",
            )

    def export_replication_package(
        self,
        output_path: Path,
        *,
        compress: bool = False,
        population_provenance: dict[str, Any] | None = None,
        calibration_provenance: dict[str, Any] | None = None,
    ) -> ReplicationPackageMetadata:
        """Export this simulation run as a self-contained replication package.

        Delegates to ``governance.export_replication_package()``. Creates a
        structured directory (or ZIP archive) with panel output, policy
        configuration, scenario metadata, and run manifest, plus a
        ``package-index.json`` with SHA-256 hashes for all artifacts.

        Optionally includes population generation provenance and calibration
        provenance files when the caller provides them.

        Args:
            output_path: Existing directory where the package is written.
            compress: If True, produce a ``.zip`` archive.
            population_provenance: Optional population pipeline config dict.
            calibration_provenance: Optional calibration provenance dict.

        Returns:
            ReplicationPackageMetadata with package location and index.

        Raises:
            ReplicationPackageError: If the result is not successful or
                panel output is missing.

        Story 16.1 / FR54.
        Story 16.3 / AC-1, AC-2.
        """
        from reformlab.governance.replication import export_replication_package

        return export_replication_package(
            self,
            output_path,
            compress=compress,
            population_provenance=population_provenance,
            calibration_provenance=calibration_provenance,
        )

    def export_manifest(self, path: str | Path) -> Path:
        """Export run manifest to JSON file.

        Writes the complete manifest (parameters, seeds, data hashes, versions,
        assumptions) as canonical JSON. Useful for audit trails and reproducibility.

        Args:
            path: Destination file path for JSON export.

        Returns:
            Path to the written JSON file.

        Example:
            >>> result = run_scenario(config)
            >>> manifest_path = result.export_manifest("output/manifest.json")
        """
        import json

        dest = Path(path)
        dest.parent.mkdir(parents=True, exist_ok=True)

        # Use to_json() for canonical content, then pretty-print for readability
        canonical = self.manifest.to_json()
        parsed = json.loads(canonical)
        dest.write_text(json.dumps(parsed, indent=2, sort_keys=True), encoding="utf-8")

        return dest

    def export_csv(self, path: str | Path) -> Path:
        """Export simulation panel output to CSV file.

        Args:
            path: Destination file path for CSV export.

        Returns:
            Path to the written CSV file.

        Raises:
            SimulationError: If panel output is not available.

        Example:
            >>> result = run_scenario(config)
            >>> output_path = result.export_csv("output/simulation.csv")
        """
        return self._panel().to_csv(path)

    def export_parquet(self, path: str | Path) -> Path:
        """Export simulation panel output to Parquet file.

        Parquet export includes run provenance metadata in the schema metadata,
        including manifest ID and engine version context for traceability.

        Args:
            path: Destination file path for Parquet export.

        Returns:
            Path to the written Parquet file.

        Raises:
            SimulationError: If panel output is not available.

        Example:
            >>> result = run_scenario(config)
            >>> output_path = result.export_parquet("output/simulation.parquet")
        """
        provenance_metadata: dict[str, str | bytes] = {
            "reformlab_manifest_id": self.manifest.manifest_id,
            "reformlab_manifest_created_at": self.manifest.created_at,
            "reformlab_engine_version": self.manifest.engine_version,
            "reformlab_openfisca_version": self.manifest.openfisca_version,
            "reformlab_adapter_version": self.manifest.adapter_version,
            "reformlab_scenario_version": self.manifest.scenario_version,
        }

        return self._panel().to_parquet(
            path,
            schema_metadata=provenance_metadata,
        )

    def plot_yearly(
        self,
        field: str,
        metric: str = "mean",
        *,
        title: str | None = None,
        color: str = "steelblue",
    ) -> tuple[Figure, Axes]:
        """Line chart of a field's metric over time from panel output.

        Args:
            field: Name of the field to plot (e.g., "carbon_tax").
            metric: Aggregation metric ("mean", "median", "sum").
            title: Chart title. Auto-generated if None.
            color: Line color. Defaults to "steelblue".

        Returns:
            Tuple of (Figure, Axes).

        Raises:
            SimulationError: If panel output is not available.
        """
        from reformlab.visualization.plotting import plot_yearly

        return plot_yearly(
            self._panel().table, field, metric, title=title, color=color,
        )

    def plot_comparison(
        self,
        other: SimulationResult,
        field: str,
        metric: str = "mean",
        *,
        baseline_label: str = "Baseline",
        reform_label: str = "Reform",
        title: str | None = None,
    ) -> tuple[Figure, Axes]:
        """Side-by-side bar chart comparing this result with another by decile.

        Computes distributional indicators for both results and plots them
        as a grouped bar chart.

        Args:
            other: Other SimulationResult to compare against.
            field: Name of the field to compare (e.g., "carbon_tax").
            metric: Metric to compare (e.g., "mean").
            baseline_label: Legend label for this result's bars.
            reform_label: Legend label for the other result's bars.
            title: Chart title. Auto-generated if None.

        Returns:
            Tuple of (Figure, Axes).

        Raises:
            SimulationError: If panel output is not available on either result.
        """
        from reformlab.visualization.plotting import plot_comparison

        baseline_indicators = self.indicators("distributional")
        reform_indicators = other.indicators("distributional")

        return plot_comparison(
            baseline_indicators.to_table(),
            reform_indicators.to_table(),
            field,
            metric,
            baseline_label=baseline_label,
            reform_label=reform_label,
            title=title,
        )
