# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The public Python API: what a run accepts, refuses, records and gives back."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest
import yaml

from reformlab import (
    ConfigurationError,
    PopulationError,
    ScenarioConfig,
    SimpleCarbonTaxAdapter,
    SimulationError,
    SimulationResult,
    ValidationErrors,
    load_population,
    run_scenario,
)
from reformlab.computation.exceptions import ApiMappingError
from reformlab.computation.mock_adapter import MockAdapter
from reformlab.computation.types import PopulationData
from reformlab.governance.hashing import hash_file
from reformlab.governance.manifest import RunManifest
from reformlab.indicators import effects
from reformlab.interfaces.api import compare_with_current_law
from reformlab.interfaces.errors import GroupingRefused
from reformlab.orchestrator.panel import PanelOutput
from reformlab.orchestrator.runner import YearState
from reformlab.templates.schema import CarbonTaxParameters, PolicyConfig, Scenario, YearSchedule
from reformlab.text import Text
from tests.populations import HOUSEHOLDS, make_population


def _result(tax: float = 150.0, *, success: bool = True) -> SimulationResult:
    """The result of a run of two years with ten households, or of one that failed."""
    incomes = [20_000.0 + 2_000.0 * i for i in range(10)]
    panel = pa.table(
        {
            "household_id": [*range(10)] * 2,
            "year": [2025] * 10 + [2026] * 10,
            "income": incomes * 2,
            "disposable_income": [income - tax for income in incomes] * 2,
            "carbon_tax": [tax] * 20,
        }
    )
    return SimulationResult(
        success=success,
        scenario_id="carbon-tax",
        yearly_states={year: YearState(year, {}, 42) for year in (2025, 2026)} if success else {},
        panel_output=PanelOutput(panel) if success else None,
        manifest=RunManifest("manifest-1", "2026-01-01T00:00:00+00:00", "1.0", "2.0"),
    )


class TestSimulationResult:
    def test_it_says_what_it_holds(self) -> None:
        for text in ("SUCCESS", "scenario='carbon-tax'", "years=2025-2026", "rows=20", "'manifest-1'"):
            assert text in repr(_result())
        for text in ("FAILED", "years=none", "rows=0"):
            assert text in repr(_result(success=False))

    def test_it_computes_the_three_indicators(self) -> None:
        by_tenth = _result().indicators("distributional").table
        assert set(by_tenth["decile"].to_pylist()) == set(range(1, 11))
        budget = _result().indicators("fiscal").table.to_pylist()
        assert [row["value"] for row in budget if row["metric"] == "revenue"] == [1_500.0, 1_500.0]
        changes = _result().indicators("welfare", reform_result=_result(300.0)).table.to_pylist()
        assert sum(row["value"] for row in changes if row["metric"] == "net_change") == -3_000.0

    @pytest.mark.parametrize(("name", "text"), [("unknown", "called 'unknown'"), ("welfare", "two runs")])
    def test_an_indicator_that_cannot_be_computed_is_explained(self, name: str, text: str) -> None:
        with pytest.raises(SimulationError, match=text):
            _result().indicators(name)

    def test_its_files_hold_every_row(self, tmp_path: Path) -> None:
        result = _result()
        assert result.panel_output is not None
        table = result.panel_output.table

        csv = pa_csv.read_csv(result.export_csv(tmp_path / "rows.csv"))
        assert csv["carbon_tax"].to_pylist() == [150] * 20
        saved = pq.read_table(result.export_parquet(tmp_path / "rows.parquet"))
        assert saved.replace_schema_metadata(None).equals(table)
        assert saved.schema.metadata[b"reformlab_manifest_id"] == b"manifest-1"
        assert saved.schema.metadata[b"reformlab_adapter_version"] == b"2.0"

    def test_its_manifest_is_a_file_people_can_read(self, tmp_path: Path) -> None:
        path = _result().export_manifest(tmp_path / "new" / "folder" / "manifest.json")

        assert RunManifest.from_json(path.read_text(encoding="utf-8")) == _result().manifest
        assert path.read_text(encoding="utf-8").startswith('{\n  "')

    def test_a_run_that_failed_has_no_figures(self, tmp_path: Path) -> None:
        failed = _result(success=False)
        for action in (
            lambda: failed.indicators("distributional"),
            lambda: _result().indicators("welfare", reform_result=failed),
            lambda: failed.export_csv(tmp_path / "rows.csv"),
            lambda: failed.export_parquet(tmp_path / "rows.parquet"),
        ):
            with pytest.raises(SimulationError, match="This run has no results"):
                action()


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
        assert "Expected" in str(error.value)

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
            ({"step_years": 0}, "scenario.step_years", ">= 1"),
            ({"population_path": "/nonexistent/population.csv"}, "scenario.population_path", "file"),
        ],
    )
    def test_years_and_files_that_cannot_be_used_are_refused(
        self, change: dict[str, Any], field: str, words: str
    ) -> None:
        with pytest.raises(ValidationErrors) as error:
            run_scenario({**SCENARIO, **change}, adapter=MockAdapter())
        assert [issue.field_path for issue in error.value.issues] == [field]
        assert words in str(error.value)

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
    def test_a_run_that_stops_says_where(self, typed: bool) -> None:
        class FailOnSecondYear(MockAdapter):
            def compute(self, population: PopulationData, policy: PolicyConfig, period: int) -> Any:
                if period == 2026:
                    raise ValueError("invalid payload shape")
                return super().compute(population, policy, period)

        config: Any = SCENARIO
        if typed:
            config = Scenario(
                name="test", year_schedule=YearSchedule(2025, 2026), policy=CarbonTaxParameters({2025: 50.0})
            )
        with pytest.raises(SimulationError) as error:
            run_scenario(
                config, adapter=FailOnSecondYear(), population=PopulationData.from_table(pa.table({"a": [1]}))
            )

        message = str(error.value)
        assert "year 2026" in message and "step 'computation'" in message
        assert "completed years: 2025" in message
        assert "invalid payload shape" in message
        assert error.value.status_code == 500

    def test_a_mistake_in_the_inputs_says_how_to_correct_it(self) -> None:
        class MappingFailure(MockAdapter):
            def compute(self, population: PopulationData, policy: PolicyConfig, period: int) -> Any:
                raise ApiMappingError(
                    what=Text.same("Mapping validation failed"),
                    why=Text.same("Variable 'incme_tax' not found in OpenFisca"),
                    fix=Text.same("Did you mean 'income_tax'? Check variable name spelling"),
                )

        with pytest.raises(SimulationError) as error:
            run_scenario(SCENARIO, adapter=MappingFailure())

        message = str(error.value)
        assert "Mapping validation failed" in message and "incme_tax" in message
        assert "Did you mean 'income_tax'?" in message
        assert "ApiMappingError" not in message and "step" not in message
        assert error.value.status_code == 422

    def test_the_manifest_warns_about_long_runs(self) -> None:
        def warnings(end_year: int) -> list[dict[str, str]]:
            return run_scenario({**SCENARIO, "end_year": end_year}, adapter=MockAdapter()).manifest.warnings

        assert warnings(2025) == warnings(2044) == []
        (warning,) = warnings(2045)
        assert "covers 21 years" in warning["en"]

    def test_a_run_can_keep_one_year_in_five_and_the_last_one(self) -> None:
        """Every year is simulated: a total since the first year, and what a step carries, count them all."""

        def count(year: int, state: YearState) -> YearState:
            return replace(state, data={**state.data, "years": state.data.get("years", 0) + 1})

        household = {"household_id": 1, "income": 20_000.0, "carbon_emissions": 4.0}
        table = pa.Table.from_pylist([household | {"household_weight": 1000.0}])
        rates = {year: float(year - 2024) for year in range(2025, 2038)}
        config = SCENARIO | {"policy": {"rate_schedule": rates}, "end_year": 2037}
        every, some = (
            run_scenario(
                config | {"step_years": step},
                SimpleCarbonTaxAdapter(),
                population=PopulationData(tables={"default": table}, metadata={}),
                steps=(count,),
            )
            for step in (1, 5)
        )
        assert [*some.yearly_states] == [2025, 2030, 2035, 2037]
        assert some.yearly_states[2037].data["years"] == 13
        assert some.manifest.step_years == 5 and every.manifest.step_years == 1
        (warning,) = some.manifest.warnings
        assert "Les ménages décident chaque année ; les résultats sont gardés tous les 5 ans" in warning["fr"]
        ours, theirs = (
            {
                (row["year"], row["metric"]): row["value"]
                for row in result.indicators("fiscal").table.to_pylist()
            }
            for result in (some, every)
        )
        assert {year for year, _ in ours} == {2025, 2030, 2035, 2037}
        assert ours == {key: pytest.approx(theirs[key]) for key in ours}
        # 4 tonnes for each of 1,000 households, at 1 EUR in 2025, 2 in 2026, up to 13 in 2037
        assert ours[2037, "cumulative_revenue"] == pytest.approx(4000 * sum(range(1, 14)))

    def test_the_manifest_describes_the_file_as_it_was_before_the_run(self, tmp_path: Path) -> None:
        path = tmp_path / "population.csv"
        path.write_text(HOUSEHOLDS, encoding="utf-8")
        before = hash_file(path)

        class EditsTheFile(MockAdapter):
            def compute(self, population: PopulationData, policy: PolicyConfig, period: int) -> Any:
                path.write_text(HOUSEHOLDS.replace("20000", "99999"), encoding="utf-8")
                return super().compute(population, policy, period)

        result = run_scenario({**SCENARIO, "population_path": str(path)}, adapter=EditsTheFile())

        assert result.manifest.data_hashes == {"population": before}

    def test_the_manifest_repeats_how_the_population_was_made(self, tmp_path: Path) -> None:
        share = {"name": "gas_share", "label": "Homes with gas", "value": 0.4, "range": "0.3 to 0.5"}
        data = make_population(tmp_path / "mine", assumptions=[share], warnings=["Averages only."])

        manifest = run_scenario({**SCENARIO, "population_path": data}, adapter=MockAdapter()).manifest

        assert manifest.data_hashes == {
            "population": hash_file(data),
            "recipe": hash_file(data.parent / "recipe.json"),
        }
        assert manifest.warnings == ["Averages only."]
        (entry,) = [entry for entry in manifest.assumptions if entry["source"] == "population"]
        assert (entry["key"], entry["value"]) == ("population.gas_share", share)

    def test_a_recipe_about_other_households_is_not_recorded(self, tmp_path: Path) -> None:
        data = make_population(tmp_path / "mine")
        data.write_text(HOUSEHOLDS.replace("20000", "20001"), encoding="utf-8")

        with pytest.raises(PopulationError, match="changed after recipe.json was written"):
            run_scenario({**SCENARIO, "population_path": data}, adapter=MockAdapter())

    def test_what_looks_wrong_in_a_table_is_in_the_manifest(self, tmp_path: Path) -> None:
        path = tmp_path / "mine.csv"
        path.write_text(HOUSEHOLDS.replace("0000,", "00,"), encoding="utf-8")  # 200 and 400 EUR

        from_file = run_scenario({**SCENARIO, "population_path": path}, adapter=MockAdapter())
        loaded = run_scenario(SCENARIO, adapter=MockAdapter(), population=load_population(path))

        assert "looks like a monthly income" in from_file.manifest.warnings[0]["en"]
        assert loaded.manifest.warnings == from_file.manifest.warnings

    def test_a_typed_scenario_needs_its_households(self) -> None:
        scenario = Scenario(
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
        from reformlab.computation.types import PopulationData
        from reformlab.templates.schema import PolicyConfig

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

    from reformlab.interfaces.api import create_adapter
    from reformlab.interfaces.errors import ConfigurationError

    monkeypatch.setitem(sys.modules, "reformlab.computation.openfisca_api_adapter", None)
    with pytest.raises(ConfigurationError, match="Install OpenFisca"):
        create_adapter()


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
            "PopulationError",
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
        assert "'scenario.start_year'" in str(error) and "Expected int >= 1900" in str(error)

    def test_simulation_error_structure(self) -> None:
        """SimulationError has expected structure and message."""
        from reformlab import SimulationError

        words = (Text("It failed", "Échec"), Text("No rate", "Pas de taux"), Text("Give one", "Donnez-en un"))
        error = SimulationError(*words)

        assert (error.what, error.why, error.fix) == words
        assert str(error) == "It failed — No rate — Give one"


def test_steps_and_initial_state_are_part_of_the_run() -> None:
    """A step of the caller runs each year, from the state the caller gives."""
    class OneMore:
        name = "one_more"

        def __call__(self, year: int, state: YearState) -> YearState:
            return replace(state, data={**state.data, "count": state.data["count"] + 1})

    result = run_scenario(SCENARIO, adapter=MockAdapter(), steps=(OneMore(),), initial_state={"count": 10})

    assert result.success
    assert [result.yearly_states[year].data["count"] for year in (2025, 2026)] == [11, 12]


def _tenants_and_owners() -> tuple[Scenario, PopulationData]:
    households = pa.table(
        {
            "household_id": [1, 2, 3, 4],
            "income": [10_000.0, 20_000.0, 30_000.0, 40_000.0],
            "carbon_emissions": [1.0, 2.0, 3.0, 4.0],
            "tenure": ["tenant", "tenant", "owner", "owner"],
        }
    )
    policy = CarbonTaxParameters(rate_schedule={2026: 50.0})
    scenario = Scenario(name="tax", policy=policy, year_schedule=YearSchedule(2026, 2026))
    return scenario, PopulationData(tables={"default": households}, metadata={})


def test_a_run_can_keep_its_groups_only(tmp_path: Path) -> None:
    scenario, population = _tenants_and_owners()
    options: dict[str, Any] = {"population": population, "adapter": SimpleCarbonTaxAdapter()}
    full = run_scenario(scenario, **options, group_by=["tenure"])
    result = run_scenario(scenario, **options, keep="groups", group_by=["tenure"])

    assert result.panel_output is None and full.panel_output is not None
    assert result.groups is not None and result.groups.equals(full.groups)
    assert "rows=4" in repr(result)
    assert effects(result.by_group("tenure"), "tenure")["mean_effect"].to_pylist() == [-175.0, -75.0]
    assert result.indicators("fiscal").table.equals(full.indicators("fiscal").table)
    for needs_households in (
        lambda: result.indicators("distributional"),
        lambda: result.indicators("welfare", reform_result=full),
        lambda: full.indicators("welfare", reform_result=result),
        lambda: result.by_group("cars"),
        lambda: result.export_csv(tmp_path / "rows.csv"),
        lambda: result.export_parquet(tmp_path / "rows.parquet"),
        lambda: result.export_replication_package(tmp_path),
        lambda: result.plot_yearly("carbon_tax"),
        lambda: compare_with_current_law(result, SimpleCarbonTaxAdapter(), population_path=None),
    ):
        with pytest.raises(SimulationError, match="needs every household.*keep every household"):
            needs_households()
    assert not list(tmp_path.iterdir())


def test_a_run_on_tax_households_that_kept_its_groups_only_never_speaks_of_households(tmp_path: Path) -> None:
    scenario, population = _tenants_and_owners()
    result = run_scenario(scenario, population=population, adapter=SimpleCarbonTaxAdapter(), keep="groups")
    assert result.groups is not None
    declarations = result.groups.append_column("tax_parts", pa.array([1.0] * result.groups.num_rows))

    with pytest.raises(SimulationError) as refused:
        replace(result, groups=declarations).export_csv(tmp_path / "rows.csv")

    in_french = f"{refused.value.what.fr} {refused.value.why.fr} {refused.value.fix.fr}"
    assert "chaque foyer fiscal" in in_french and "dixième de foyers fiscaux" in in_french
    assert "ménage" not in in_french and "every household" not in str(refused.value)


def test_columns_that_make_no_groups_stop_the_run_before_it_starts() -> None:
    scenario, population = _tenants_and_owners()
    adapter = MockAdapter()
    for keep in ("households", "groups"):
        with pytest.raises(GroupingRefused, match="no such column.*Choose among tenure"):
            run_scenario(scenario, population=population, adapter=adapter, keep=keep, group_by=["cars"])
    assert adapter.call_log == []


def test_the_manifest_says_which_population() -> None:
    config = {**SCENARIO, "population_id": "fr-deciles-2017", "population_source": "bundled"}
    manifest = run_scenario(config, adapter=MockAdapter()).manifest

    assert (manifest.population_id, manifest.population_source) == ("fr-deciles-2017", "bundled")
