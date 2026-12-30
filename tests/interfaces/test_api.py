# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The public Python API: what a run accepts, refuses, records and gives back."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pyarrow as pa
import pytest
import yaml

from reformlab import (
    ConfigurationError,
    ScenarioConfig,
    SimulationError,
    ValidationErrors,
    run_scenario,
)
from reformlab.computation.exceptions import ApiMappingError
from reformlab.computation.mock_adapter import MockAdapter
from reformlab.computation.types import PolicyConfig, PopulationData
from reformlab.governance.hashing import hash_file
from reformlab.governance.manifest import RunManifest
from reformlab.orchestrator.panel import PanelOutput
from reformlab.orchestrator.types import YearState
from reformlab.templates.schema import BaselineScenario, CarbonTaxParameters, YearSchedule


class TestSimulationResult:
    """Test SimulationResult dataclass."""

    def test_simulation_result_is_frozen(self) -> None:
        """SimulationResult is immutable after construction."""
        from datetime import datetime, timezone

        from reformlab import SimulationResult

        result = SimulationResult(
            success=True,
            scenario_id="test-scenario",
            yearly_states={},
            panel_output=None,
            manifest=RunManifest(
                manifest_id="test-id",
                created_at=datetime.now(timezone.utc).isoformat(),
                engine_version="1.0",
                openfisca_version="1.0",
                adapter_version="1.0",
                scenario_version="1.0",
            ),
        )

        with pytest.raises(AttributeError):
            result.success = False  # type: ignore[misc]

    def test_simulation_result_repr_success(self) -> None:
        """__repr__ shows success status, years, rows, and manifest ID."""
        from datetime import datetime, timezone

        from reformlab import SimulationResult

        yearly_states = {
            2025: YearState(year=2025, data={}, seed=42),
            2026: YearState(year=2026, data={}, seed=43),
        }

        panel_table = pa.table(
            {
                "household_id": pa.array([1, 2, 3], type=pa.int64()),
                "year": pa.array([2025, 2025, 2025], type=pa.int64()),
            }
        )

        panel_output = PanelOutput(table=panel_table, metadata={})

        result = SimulationResult(
            success=True,
            scenario_id="carbon-tax",
            yearly_states=yearly_states,
            panel_output=panel_output,
            manifest=RunManifest(
                manifest_id="abc123",
                created_at=datetime.now(timezone.utc).isoformat(),
                engine_version="1.0",
                openfisca_version="1.0",
                adapter_version="1.0",
                scenario_version="1.0",
            ),
        )

        repr_str = repr(result)

        assert "SUCCESS" in repr_str
        assert "scenario='carbon-tax'" in repr_str
        assert "years=2025-2026" in repr_str
        assert "rows=3" in repr_str
        assert "manifest='abc123'" in repr_str

    def test_simulation_result_repr_failure(self) -> None:
        """__repr__ shows FAILED status for unsuccessful runs."""
        from datetime import datetime, timezone

        from reformlab import SimulationResult

        result = SimulationResult(
            success=False,
            scenario_id="failed-scenario",
            yearly_states={},
            panel_output=None,
            manifest=RunManifest(
                manifest_id="fail-id",
                created_at=datetime.now(timezone.utc).isoformat(),
                engine_version="1.0",
                openfisca_version="1.0",
                adapter_version="1.0",
                scenario_version="1.0",
            ),
        )

        repr_str = repr(result)

        assert "FAILED" in repr_str
        assert "years=none" in repr_str
        assert "rows=0" in repr_str

    def test_simulation_result_indicators_no_panel(self) -> None:
        """indicators() raises SimulationError when panel_output is None."""
        from datetime import datetime, timezone

        from reformlab import SimulationError, SimulationResult

        result = SimulationResult(
            success=False,
            scenario_id="test",
            yearly_states={},
            panel_output=None,
            manifest=RunManifest(
                manifest_id="test-id",
                created_at=datetime.now(timezone.utc).isoformat(),
                engine_version="1.0",
                openfisca_version="1.0",
                adapter_version="1.0",
                scenario_version="1.0",
            ),
        )

        with pytest.raises(SimulationError, match="No panel output available"):
            result.indicators("distributional")

    def test_simulation_result_indicators_unknown_type(self) -> None:
        """indicators() raises SimulationError for unknown indicator type."""
        from datetime import datetime, timezone

        from reformlab import SimulationError, SimulationResult

        panel_table = pa.table(
            {
                "household_id": pa.array([1], type=pa.int64()),
                "year": pa.array([2025], type=pa.int64()),
            }
        )

        result = SimulationResult(
            success=True,
            scenario_id="test",
            yearly_states={},
            panel_output=PanelOutput(table=panel_table, metadata={}),
            manifest=RunManifest(
                manifest_id="test-id",
                created_at=datetime.now(timezone.utc).isoformat(),
                engine_version="1.0",
                openfisca_version="1.0",
                adapter_version="1.0",
                scenario_version="1.0",
            ),
        )

        with pytest.raises(SimulationError, match="Unknown indicator type"):
            result.indicators("invalid_type")

    def test_simulation_result_welfare_requires_reform_input(self) -> None:
        """welfare indicators require a reform panel/result argument."""
        from datetime import datetime, timezone

        from reformlab import SimulationError, SimulationResult

        panel_table = pa.table(
            {
                "household_id": pa.array([1, 2], type=pa.int64()),
                "year": pa.array([2025, 2025], type=pa.int64()),
                "income": pa.array([20000.0, 30000.0], type=pa.float64()),
                "disposable_income": pa.array([19800.0, 29650.0], type=pa.float64()),
            }
        )

        result = SimulationResult(
            success=True,
            scenario_id="baseline",
            yearly_states={},
            panel_output=PanelOutput(table=panel_table, metadata={}),
            manifest=RunManifest(
                manifest_id="test-id",
                created_at=datetime.now(timezone.utc).isoformat(),
                engine_version="1.0",
                openfisca_version="1.0",
                adapter_version="1.0",
                scenario_version="1.0",
            ),
        )

        with pytest.raises(SimulationError, match="Welfare indicator computation failed"):
            result.indicators("welfare")

    def test_simulation_result_welfare_accepts_reform_result(self) -> None:
        """welfare indicators compute successfully with reform_result input."""
        from datetime import datetime, timezone

        from reformlab import SimulationResult

        household_ids = list(range(1, 11))
        income = [20000.0 + (i * 2000.0) for i in range(10)]
        baseline_disposable_income = [v - 150.0 for v in income]
        reform_disposable_income = [v - 300.0 for v in income]

        baseline_table = pa.table(
            {
                "household_id": pa.array(household_ids, type=pa.int64()),
                "year": pa.array([2025] * 10, type=pa.int64()),
                "income": pa.array(income, type=pa.float64()),
                "disposable_income": pa.array(
                    baseline_disposable_income,
                    type=pa.float64(),
                ),
            }
        )
        reform_table = pa.table(
            {
                "household_id": pa.array(household_ids, type=pa.int64()),
                "year": pa.array([2025] * 10, type=pa.int64()),
                "income": pa.array(income, type=pa.float64()),
                "disposable_income": pa.array(
                    reform_disposable_income,
                    type=pa.float64(),
                ),
            }
        )

        baseline_result = SimulationResult(
            success=True,
            scenario_id="baseline",
            yearly_states={},
            panel_output=PanelOutput(table=baseline_table, metadata={}),
            manifest=RunManifest(
                manifest_id="baseline-id",
                created_at=datetime.now(timezone.utc).isoformat(),
                engine_version="1.0",
                openfisca_version="1.0",
                adapter_version="1.0",
                scenario_version="1.0",
            ),
        )
        reform_result = SimulationResult(
            success=True,
            scenario_id="reform",
            yearly_states={},
            panel_output=PanelOutput(table=reform_table, metadata={}),
            manifest=RunManifest(
                manifest_id="reform-id",
                created_at=datetime.now(timezone.utc).isoformat(),
                engine_version="1.0",
                openfisca_version="1.0",
                adapter_version="1.0",
                scenario_version="1.0",
            ),
        )

        indicators = baseline_result.indicators("welfare", reform_result=reform_result)

        assert indicators.indicators
        assert indicators.metadata["group_type"] == "decile"

    def test_simulation_result_export_csv(self, tmp_path: Path) -> None:
        """export_csv() writes panel output to CSV and returns Path."""
        from datetime import datetime, timezone

        from reformlab import SimulationResult

        panel_table = pa.table(
            {
                "household_id": pa.array([1, 2, 3], type=pa.int64()),
                "year": pa.array([2025, 2025, 2025], type=pa.int64()),
                "income": pa.array([20000.0, 30000.0, 40000.0], type=pa.float64()),
            }
        )

        result = SimulationResult(
            success=True,
            scenario_id="test-scenario",
            yearly_states={},
            panel_output=PanelOutput(table=panel_table, metadata={}),
            manifest=RunManifest(
                manifest_id="test-id",
                created_at=datetime.now(timezone.utc).isoformat(),
                engine_version="1.0",
                openfisca_version="1.0",
                adapter_version="1.0",
                scenario_version="1.0",
            ),
        )

        output_path = tmp_path / "output.csv"
        returned_path = result.export_csv(output_path)

        # AC-1: export_csv returns Path to written file
        assert returned_path == output_path
        assert output_path.exists()

        # Verify CSV content is readable
        import pyarrow.csv as pa_csv

        loaded_table = pa_csv.read_csv(output_path)
        assert loaded_table.num_rows == 3
        assert set(loaded_table.column_names) == {"household_id", "year", "income"}

    def test_simulation_result_export_parquet(self, tmp_path: Path) -> None:
        """export_parquet() writes panel output to Parquet and returns Path."""
        from datetime import datetime, timezone

        from reformlab import SimulationResult

        created_at = datetime.now(timezone.utc).isoformat()

        panel_table = pa.table(
            {
                "household_id": pa.array([1, 2], type=pa.int64()),
                "year": pa.array([2025, 2025], type=pa.int64()),
                "carbon_tax": pa.array([150.0, 200.0], type=pa.float64()),
            }
        )

        result = SimulationResult(
            success=True,
            scenario_id="carbon-tax",
            yearly_states={},
            panel_output=PanelOutput(table=panel_table, metadata={}),
            manifest=RunManifest(
                manifest_id="manifest-123",
                created_at=created_at,
                engine_version="1.0.0",
                openfisca_version="2.0.0",
                adapter_version="2.0.0",
                scenario_version="1.0.0",
            ),
        )

        output_path = tmp_path / "output.parquet"
        returned_path = result.export_parquet(output_path)

        # AC-1: export_parquet returns Path to written file
        assert returned_path == output_path
        assert output_path.exists()

        # Verify Parquet content is readable with schema metadata
        import pyarrow.parquet as pq

        loaded_table = pq.read_table(output_path)
        assert loaded_table.num_rows == 2
        assert set(loaded_table.column_names) == {"household_id", "year", "carbon_tax"}

        # AC-4: Parquet schema metadata includes provenance
        schema_metadata = loaded_table.schema.metadata
        assert schema_metadata is not None
        assert b"reformlab_panel_version" in schema_metadata
        assert schema_metadata[b"reformlab_manifest_id"] == b"manifest-123"
        assert schema_metadata[b"reformlab_manifest_created_at"] == created_at.encode()
        assert schema_metadata[b"reformlab_engine_version"] == b"1.0.0"
        assert schema_metadata[b"reformlab_openfisca_version"] == b"2.0.0"
        assert schema_metadata[b"reformlab_adapter_version"] == b"2.0.0"
        assert schema_metadata[b"reformlab_scenario_version"] == b"1.0.0"

    def test_simulation_result_export_manifest(self, tmp_path: Path) -> None:
        """export_manifest() writes manifest to JSON and returns Path."""
        import json
        from datetime import datetime, timezone

        from reformlab import SimulationResult

        created_at = datetime.now(timezone.utc).isoformat()

        result = SimulationResult(
            success=True,
            scenario_id="carbon-tax",
            yearly_states={},
            panel_output=PanelOutput(
                table=pa.table({"household_id": pa.array([1], type=pa.int64())}),
                metadata={},
            ),
            manifest=RunManifest(
                manifest_id="manifest-456",
                created_at=created_at,
                engine_version="1.0.0",
                openfisca_version="2.0.0",
                adapter_version="2.0.0",
                scenario_version="1.0.0",
                policy={"rate_schedule": {"2025": 44.0}},
                seeds={"master": 42},
            ),
        )

        output_path = tmp_path / "manifest.json"
        returned_path = result.export_manifest(output_path)

        # Returns Path to written file
        assert returned_path == output_path
        assert output_path.exists()

        # Verify JSON content is readable and complete
        loaded = json.loads(output_path.read_text(encoding="utf-8"))
        assert loaded["manifest_id"] == "manifest-456"
        assert loaded["engine_version"] == "1.0.0"
        assert loaded["policy"] == {"rate_schedule": {"2025": 44.0}}
        assert loaded["seeds"] == {"master": 42}

    def test_simulation_result_export_manifest_creates_parent_dirs(
        self, tmp_path: Path
    ) -> None:
        """export_manifest() creates parent directories if needed."""
        from datetime import datetime, timezone

        from reformlab import SimulationResult

        result = SimulationResult(
            success=True,
            scenario_id="carbon-tax",
            yearly_states={},
            panel_output=PanelOutput(
                table=pa.table({"household_id": pa.array([1], type=pa.int64())}),
                metadata={},
            ),
            manifest=RunManifest(
                manifest_id="manifest-789",
                created_at=datetime.now(timezone.utc).isoformat(),
                engine_version="1.0.0",
                openfisca_version="1.0.0",
                adapter_version="1.0.0",
                scenario_version="1.0.0",
            ),
        )

        nested_path = tmp_path / "sub" / "dir" / "manifest.json"
        returned_path = result.export_manifest(nested_path)

        assert returned_path == nested_path
        assert nested_path.exists()

    def test_simulation_result_export_no_panel(self, tmp_path: Path) -> None:
        """export methods raise SimulationError when panel_output is None."""
        from datetime import datetime, timezone

        from reformlab import SimulationError, SimulationResult

        result = SimulationResult(
            success=False,
            scenario_id="failed",
            yearly_states={},
            panel_output=None,
            manifest=RunManifest(
                manifest_id="fail-id",
                created_at=datetime.now(timezone.utc).isoformat(),
                engine_version="1.0",
                openfisca_version="1.0",
                adapter_version="1.0",
                scenario_version="1.0",
            ),
        )

        output_csv = tmp_path / "output.csv"
        output_parquet = tmp_path / "output.parquet"

        # AC-1: Raise clear SimulationError when panel_output is unavailable
        with pytest.raises(SimulationError, match="No panel output available"):
            result.export_csv(output_csv)

        with pytest.raises(SimulationError, match="No panel output available"):
            result.export_parquet(output_parquet)


class TestConfigurationTypes:
    """Test configuration dataclasses."""

    def test_scenario_config_is_frozen(self) -> None:
        """ScenarioConfig is immutable after construction."""
        from reformlab import ScenarioConfig

        config = ScenarioConfig(
            template_name="test",
            policy={},
            start_year=2025,
            end_year=2030,
        )

        with pytest.raises(AttributeError):
            config.start_year = 2026  # type: ignore[misc]


SCENARIO: dict[str, Any] = {
    "template_name": "test-scenario",
    "policy": {"rate_schedule": {2025: 50.0}},
    "start_year": 2025,
    "end_year": 2026,
}


class TestRunScenario:
    """What a run accepts, and what it says when it cannot run."""

    @pytest.mark.parametrize("form", ["object", "dict", "file"])
    def test_a_scenario_is_an_object_a_dict_or_a_file(self, form: str, tmp_path: Path) -> None:
        config: Any = {**SCENARIO, "seed": 42}
        if form == "object":
            config = ScenarioConfig(**config)
        elif form == "file":
            config = tmp_path / "scenario.yaml"
            config.write_text(yaml.safe_dump({**SCENARIO, "seed": 42}), encoding="utf-8")

        result = run_scenario(config, adapter=MockAdapter())

        assert result.success and result.scenario_id == "test-scenario"
        assert sorted(result.yearly_states) == [2025, 2026]
        assert result.manifest.seeds == {"master": 42}
        assert result.manifest.policy["rate_schedule"] == {"2025": 50.0}
        assert run_scenario(config, adapter=MockAdapter(), seed=7).manifest.seeds == {"master": 7}

    @pytest.mark.parametrize(
        ("change", "field"),
        [
            ({"start_year": None}, "start_year"),
            ({"start_year": "2025"}, "start_year"),
            ({"end_year": True}, "end_year"),
            ({"seed": "not-an-int"}, "seed"),
            ({"template_name": " "}, "template_name"),
            ({"policy": "a tax"}, "policy"),
            ({"years": 3}, "config"),
        ],
    )
    def test_a_field_that_cannot_be_read_is_named(self, change: dict[str, Any], field: str) -> None:
        with pytest.raises(ConfigurationError) as error:
            run_scenario({**SCENARIO, **change}, adapter=MockAdapter())
        assert error.value.field_path == field
        assert "expected" in error.value.message.lower()

    def test_a_file_that_cannot_be_read_is_refused(self, tmp_path: Path) -> None:
        broken = tmp_path / "broken.yaml"
        broken.write_text("a: [", encoding="utf-8")
        for path in (tmp_path / "missing.yaml", broken):
            with pytest.raises(ConfigurationError, match="YAML"):
                run_scenario(path, adapter=MockAdapter())

    @pytest.mark.parametrize(
        ("change", "field", "words"),
        [
            ({"start_year": 2030}, "scenario.end_year", ">= 2030"),
            ({"start_year": 1800}, "scenario.start_year", "1900"),
            ({"end_year": 2300}, "scenario.end_year", "2200"),
            ({"population_path": "/nonexistent/population.csv"}, "scenario.population_path", "file"),
        ],
    )
    def test_years_and_files_that_cannot_be_used_are_refused(
        self, change: dict[str, Any], field: str, words: str
    ) -> None:
        with pytest.raises(ValidationErrors) as error:
            run_scenario({**SCENARIO, **change}, adapter=MockAdapter())
        assert [issue.field_path for issue in error.value.issues] == [field]
        assert words in error.value.message

    def test_every_mistake_is_reported_at_once(self, tmp_path: Path) -> None:
        config = ScenarioConfig("test", {}, 1800, 1700, population_path=tmp_path / "missing.csv")
        with pytest.raises(ValidationErrors) as error:
            run_scenario(config, adapter=MockAdapter())
        assert {issue.field_path for issue in error.value.issues} == {
            "scenario.start_year",
            "scenario.end_year",
            "scenario.population_path",
        }

    @pytest.mark.parametrize("typed", [True, False])
    def test_a_run_that_stops_says_where_and_keeps_the_years_done(self, typed: bool) -> None:
        class FailOnSecondYear(MockAdapter):
            def compute(self, population: PopulationData, policy: PolicyConfig, period: int) -> Any:
                if period == 2026:
                    raise ValueError("invalid payload shape")
                return super().compute(population, policy, period)

        config: Any = SCENARIO
        if typed:
            config = BaselineScenario(
                name="test", year_schedule=YearSchedule(2025, 2026), policy=CarbonTaxParameters({2025: 50.0})
            )
        with pytest.raises(SimulationError) as error:
            run_scenario(
                config, adapter=FailOnSecondYear(), population=PopulationData.from_table(pa.table({"a": [1]}))
            )

        message = error.value.message
        assert "year 2026" in message and "step 'computation'" in message
        assert "completed years: [2025]" in message
        assert "ValueError" not in message
        assert set(error.value.partial_states) == {2025}
        assert str(error.value.cause) == "invalid payload shape"
        assert error.value.status_code == 500

    def test_a_mistake_in_the_inputs_says_how_to_correct_it(self) -> None:
        class MappingFailure(MockAdapter):
            def compute(self, population: PopulationData, policy: PolicyConfig, period: int) -> Any:
                raise ApiMappingError(
                    summary="Mapping validation failed",
                    reason="Variable 'incme_tax' not found in OpenFisca",
                    fix="Did you mean 'income_tax'? Check variable name spelling",
                    invalid_names=("incme_tax",),
                    valid_names=("income_tax",),
                    suggestions={"incme_tax": ["income_tax"]},
                )

        with pytest.raises(SimulationError) as error:
            run_scenario(SCENARIO, adapter=MappingFailure())

        message = error.value.message
        assert "Mapping validation failed" in message and "incme_tax" in message
        assert "Did you mean 'income_tax'?" in message
        assert "ApiMappingError" not in message
        assert error.value.status_code == 422

    def test_the_manifest_warns_about_the_scenario_and_long_runs(self) -> None:
        short = run_scenario(SCENARIO, adapter=MockAdapter()).manifest.warnings
        assert len(short) == 1
        assert "test-scenario" in short[0] and "not marked as validated" in short[0]

        longer = run_scenario({**SCENARIO, "end_year": 2045}, adapter=MockAdapter()).manifest.warnings
        assert longer[0] == short[0]
        assert "21 years exceeds tested range" in longer[1]
        assert len(run_scenario({**SCENARIO, "end_year": 2044}, adapter=MockAdapter()).manifest.warnings) == 1

    def test_the_manifest_describes_the_file_as_it_was_before_the_run(self, tmp_path: Path) -> None:
        path = tmp_path / "population.csv"
        path.write_text("household_id,income\n1,20000\n", encoding="utf-8")
        before = hash_file(path)

        class EditsTheFile(MockAdapter):
            def compute(self, population: PopulationData, policy: PolicyConfig, period: int) -> Any:
                path.write_text("household_id,income\n1,99999\n", encoding="utf-8")
                return super().compute(population, policy, period)

        result = run_scenario({**SCENARIO, "population_path": str(path)}, adapter=EditsTheFile())

        assert result.manifest.data_hashes == {"population": before}

    def test_a_typed_scenario_needs_its_households(self) -> None:
        scenario = BaselineScenario(
            name="test", year_schedule=YearSchedule(2025, 2025), policy=CarbonTaxParameters({2025: 50.0})
        )
        with pytest.raises(ConfigurationError, match="population"):
            run_scenario(scenario, adapter=MockAdapter())

    @pytest.mark.parametrize("steps", [[], ("not a step",)])
    def test_steps_that_cannot_run_are_refused(self, steps: Any) -> None:
        with pytest.raises(ConfigurationError, match="steps"):
            run_scenario(SCENARIO, adapter=MockAdapter(), steps=steps)


class TestSimpleCarbonTaxAdapter:
    """The engine of the notebooks taxes tonnes at a rate in EUR per tonne."""

    @staticmethod
    def _compute(policy: object, rows: int = 3) -> pa.Table:
        from reformlab import SimpleCarbonTaxAdapter
        from reformlab.computation.types import PolicyConfig, PopulationData

        households = pa.table(
            {
                "household_id": pa.array([0, 1, 2]),
                "income": pa.array([20000.0, 40000.0, 60000.0]),
                "carbon_emissions": pa.array([4.0, 8.0, 12.0]),
            }
        ).slice(0, rows)
        return SimpleCarbonTaxAdapter().compute(
            population=PopulationData(tables={"default": households}, metadata={}),
            policy=PolicyConfig(name="carbon-tax", policy=policy),
            period=2025,
        ).output_fields

    def test_the_tax_is_emissions_times_the_rate(self) -> None:
        from reformlab.templates.schema import CarbonTaxParameters

        output = self._compute(CarbonTaxParameters(rate_schedule={2025: 44.0}))
        assert output.column("carbon_tax").to_pylist() == pytest.approx([176.0, 352.0, 528.0])
        assert output.column("disposable_income").to_pylist() == pytest.approx([19824.0, 39648.0, 59472.0])

    def test_rates_read_from_a_file_give_the_same_tax(self) -> None:
        output = self._compute({"rate_schedule": {"2025": 44.0}})
        assert output.column("carbon_tax").to_pylist() == pytest.approx([176.0, 352.0, 528.0])

    def test_a_year_without_a_rate_is_refused(self) -> None:
        from reformlab.interfaces.errors import ConfigurationError

        with pytest.raises(ConfigurationError, match="no rate for 2025, only for 2030"):
            self._compute({"rate_schedule": {2030: 44.0}})
        without = self._compute({"rate_schedule": {2025: 0.0}})
        assert without.column("carbon_tax").to_pylist() == [0.0, 0.0, 0.0]

    def test_it_refuses_to_compute_without_rates_or_households(self) -> None:
        from reformlab.interfaces.errors import ConfigurationError

        with pytest.raises(ConfigurationError, match="rate_schedule"):
            self._compute({"carbon_tax_rate": 44.0})
        with pytest.raises(ConfigurationError, match="rate_schedule"):
            self._compute({"rate_schedule": {}})
        with pytest.raises(ConfigurationError, match="household"):
            self._compute({"rate_schedule": {2025: 44.0}}, rows=0)

    def test_it_refuses_a_dividend_that_it_would_ignore(self) -> None:
        from reformlab.interfaces.errors import ConfigurationError
        from reformlab.templates.schema import CarbonTaxParameters

        with pytest.raises(ConfigurationError, match="redistribution_type"):
            self._compute(CarbonTaxParameters(rate_schedule={2025: 44.0}, redistribution_type="lump_sum"))


def test_without_openfisca_a_run_is_refused_not_replaced_by_the_demo(monkeypatch: pytest.MonkeyPatch) -> None:
    """The demo engine ignores dividends, so it cannot stand in silently."""
    import sys

    from reformlab.interfaces.api import _create_live_adapter
    from reformlab.interfaces.errors import ConfigurationError

    monkeypatch.setitem(sys.modules, "reformlab.computation.openfisca_api_adapter", None)
    with pytest.raises(ConfigurationError, match="Install OpenFisca"):
        _create_live_adapter()


class TestPublicAPIImports:
    """What the package offers from its root."""

    def test_the_example_of_the_package_runs(self) -> None:
        """What ``help(reformlab)`` shows can be pasted as it is."""
        import doctest

        import reformlab

        failed, tried = doctest.testmod(reformlab, optionflags=doctest.ELLIPSIS)

        assert tried > 0
        assert failed == 0

    def test_all_exports_defined(self) -> None:
        """Package __all__ includes all public API symbols."""
        import reformlab

        expected_exports = {
            "run_scenario",
            "load_population",
            "check_memory_requirements",
            "SimpleCarbonTaxAdapter",
            "SimulationResult",
            "ScenarioConfig",
            "MemoryCheckResult",
            "ConfigurationError",
            "MemoryWarning",
            "SimulationError",
            "ValidationErrors",
            "ValidationIssue",
            "show",
            "create_figure",
            "style_axes",
            "__version__",
        }

        assert set(reformlab.__all__) == expected_exports


class TestErrorHandling:
    """Test error handling and user-friendly messages."""

    def test_configuration_error_structure(self) -> None:
        """ConfigurationError has expected structure and message."""
        from reformlab import ConfigurationError

        error = ConfigurationError(
            field_path="scenario.start_year",
            expected="int >= 1900",
            actual=1800,
        )

        assert error.field_path == "scenario.start_year"
        assert error.expected == "int >= 1900"
        assert error.actual == 1800
        assert "scenario.start_year" in error.message
        assert "expected" in error.message.lower()

    def test_simulation_error_structure(self) -> None:
        """SimulationError has expected structure and message."""
        from reformlab import SimulationError

        cause = ValueError("Test error")
        error = SimulationError("Simulation failed", cause=cause)

        assert error.message == "Simulation failed"
        assert error.cause is cause
        assert error.status_code == 500
        assert "Simulation failed" in str(error)


def test_steps_and_initial_state_are_part_of_the_run() -> None:
    """A step of the caller runs each year, from the state the caller gives."""
    class OneMore:
        name = "one_more"
        depends_on: tuple[str, ...] = ()

        def execute(self, year: int, state: YearState) -> YearState:
            return replace(state, data={**state.data, "count": state.data["count"] + 1})

    result = run_scenario(SCENARIO, adapter=MockAdapter(), steps=(OneMore(),), initial_state={"count": 10})

    assert result.success
    assert [result.yearly_states[year].data["count"] for year in (2025, 2026)] == [11, 12]


def test_the_manifest_says_which_population_and_which_mode() -> None:
    config = {**SCENARIO, "population_id": "fr-synthetic-2024", "population_source": "bundled"}

    live = run_scenario(config, adapter=MockAdapter()).manifest
    replay = run_scenario(config, adapter=MockAdapter(), runtime_mode="replay").manifest

    assert (live.population_id, live.population_source) == ("fr-synthetic-2024", "bundled")
    assert (live.runtime_mode, replay.runtime_mode) == ("live", "replay")
