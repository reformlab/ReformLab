# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The run year by year, several policies together, and the table of results."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest

from reformlab.computation.mock_adapter import MockAdapter
from reformlab.computation.result_normalizer import NormalizationError
from reformlab.computation.types import ComputationResult, PopulationData
from reformlab.orchestrator.panel import PanelOutput
from reformlab.orchestrator.runner import StepError, YearState, run_years, step_name
from reformlab.orchestrator.steps import COMPUTATION_RESULT_KEY, add_up, policy_set_step, policy_step
from reformlab.templates.portfolios.portfolio import PolicyConfig as PolicyOfASet
from reformlab.templates.portfolios.portfolio import PolicyPortfolio
from reformlab.templates.schema import CarbonTaxParameters, PolicyConfig

HOUSEHOLDS = PopulationData.from_table(pa.table({"household_id": [1, 2]}))


def count(year: int, state: YearState) -> YearState:
    return replace(state, data={**state.data, "count": state.data.get("count", 0) + 1})


class TestYears:
    def test_each_year_starts_from_what_the_previous_one_left(self) -> None:
        start = {"count": 10}
        states = run_years(range(2025, 2028), [count, count], initial_data=start)

        assert {year: state.data["count"] for year, state in states.items()} == {2025: 12, 2026: 14, 2027: 16}
        assert start == {"count": 10}

    def test_steps_run_in_the_order_given(self) -> None:
        def note(name: str) -> Any:
            return lambda year, state: replace(state, data={"seen": (*state.data.get("seen", ()), name)})

        assert run_years(range(2025, 2026), [note("a"), note("b")])[2025].data["seen"] == ("a", "b")

    def test_each_year_has_its_own_seed_always_the_same(self) -> None:
        def seeds(seed: int | None) -> list[int | None]:
            return [state.seed for state in run_years(range(2025, 2030), [], seed=seed).values()]

        assert len(set(seeds(42))) == 5
        assert seeds(42) == seeds(42) != seeds(43)
        assert seeds(None) == [None] * 5

    def test_a_failure_says_the_year_the_step_and_the_years_done(self) -> None:
        def stops_in_2027(year: int, state: YearState) -> YearState:
            if year == 2027:
                raise ValueError("no data")
            return state

        with pytest.raises(StepError, match="'stops_in_2027' failed in 2027") as error:
            run_years(range(2025, 2030), [count, stops_in_2027])

        assert (error.value.year, error.value.step) == (2027, "stops_in_2027")
        assert sorted(error.value.completed) == [2025, 2026]
        assert str(error.value.__cause__) == "no data"

    def test_a_step_that_returns_no_state_is_refused(self) -> None:
        with pytest.raises(StepError) as error:
            run_years(range(2025, 2026), [lambda year, state: None])  # type: ignore[arg-type,return-value]
        assert "instead of YearState" in str(error.value.__cause__)

    def test_a_step_can_be_an_object_with_a_name(self) -> None:
        class Named:
            name = "purchases"

            def __call__(self, year: int, state: YearState) -> YearState:
                return state

        assert (step_name(Named()), step_name(count)) == ("purchases", "count")


class TestPolicies:
    def test_a_policy_is_computed_each_year(self) -> None:
        engine = MockAdapter()
        policy = PolicyConfig(CarbonTaxParameters({2025: 50.0}), "tax")
        states = run_years(range(2025, 2027), [policy_step(engine, HOUSEHOLDS, policy)])

        assert [(call["policy_name"], call["period"]) for call in engine.call_log] == [
            ("tax", 2025),
            ("tax", 2026),
        ]
        assert states[2026].data[COMPUTATION_RESULT_KEY].period == 2026

    def test_every_policy_of_a_set_is_computed_and_its_assumptions_kept(self) -> None:
        class Engine(MockAdapter):
            def compute(
                self, population: PopulationData, policy: PolicyConfig, period: int
            ) -> ComputationResult:
                result = super().compute(population, policy, period)
                return replace(result, metadata={"assumptions": {policy.name: period}})

        policies = tuple(
            PolicyOfASet(policy=CarbonTaxParameters({2025: rate}), name=name)
            for name, rate in (("a", 1.0), ("b", 2.0))
        )
        step = policy_set_step(Engine(), HOUSEHOLDS, PolicyPortfolio(name="set", policies=policies))
        result = run_years(range(2025, 2026), [step])[2025].data[COMPUTATION_RESULT_KEY]

        assert result.metadata["assumptions"] == {"a": 2025, "b": 2025}
        # the engine takes 5,000 of an income of 50,000 for each policy
        assert result.output_fields["disposable_income"].to_pylist() == [40_000.0]


class TestAddUp:
    TAX = pa.table(
        {
            "household_id": [1, 2],
            "income": [10_000.0, 20_000.0],
            "household_weight": [2.0, 3.0],
            "carbon_tax": [100.0, 300.0],
            "disposable_income": [9_900.0, 19_700.0],
        }
    )
    AID = TAX.drop_columns(["carbon_tax", "disposable_income"]).append_column(
        "disposable_income", pa.array([10_050.0, 20_000.0])
    )

    def test_the_effects_on_income_add_up(self) -> None:
        together = add_up([self.TAX, self.AID], ["carbon_tax", "subsidy"])

        assert together.to_pydict() == {
            "household_id": [1, 2],
            "income": [10_000.0, 20_000.0],
            "household_weight": [2.0, 3.0],
            "carbon_tax": [100.0, 300.0],
            "carbon_tax_disposable_income": [9_900.0, 19_700.0],
            "subsidy_disposable_income": [10_050.0, 20_000.0],
            "disposable_income": [9_950.0, 19_700.0],
        }

    def test_two_policies_of_a_type_are_numbered(self) -> None:
        together = add_up([self.TAX, self.TAX], ["carbon_tax", "carbon_tax"])

        assert {"carbon_tax_0_carbon_tax", "carbon_tax_1_carbon_tax"} < set(together.column_names)
        assert together["disposable_income"].to_pylist() == [9_800.0, 19_400.0]

    def test_a_single_policy_is_left_as_it_is(self) -> None:
        assert add_up([self.TAX], ["carbon_tax"]).equals(self.TAX)

    @pytest.mark.parametrize("column", ["household_id", "income", "household_weight"])
    def test_other_households_are_refused(self, column: str) -> None:
        other = self.AID.set_column(self.AID.schema.get_field_index(column), column, pa.array([1.0, 9.0]))
        with pytest.raises(ValueError, match=column):
            add_up([self.TAX, other], ["carbon_tax", "subsidy"])


class TestPanel:
    @staticmethod
    def _panel(*tables: pa.Table) -> PanelOutput:
        return PanelOutput.from_years(
            {
                2025 + i: YearState(
                    2025 + i, {COMPUTATION_RESULT_KEY: ComputationResult(table, "1", 2025 + i)}
                )
                for i, table in enumerate(tables)
            }
        )

    def test_the_years_are_one_under_the_other(self) -> None:
        table = pa.table({"household_id": [1, 2], "income": [1.0, 2.0], "year": [0, 0]})
        panel = self._panel(table, table)

        assert panel.shape == (4, 3)
        assert panel.table["year"].to_pylist() == [2025, 2025, 2026, 2026]

    def test_columns_and_types_can_change_from_year_to_year(self) -> None:
        panel = self._panel(
            pa.table({"household_id": [1], "income": [1]}),
            pa.table({"household_id": [1], "income": [1.5], "carbon_tax": [7.0]}),
        )
        assert panel.table["income"].to_pylist() == [1.0, 1.5]
        assert panel.table["carbon_tax"].to_pylist() == [None, 7.0]

    def test_openfisca_names_are_translated_and_rows_numbered(self) -> None:
        panel = self._panel(pa.table({"revenu_disponible": [5.0, 6.0]}))

        assert panel.table["disposable_income"].to_pylist() == [5.0, 6.0]
        assert panel.table["household_id"].to_pylist() == [0, 1]

    def test_results_that_the_indicators_cannot_read_are_refused(self) -> None:
        with pytest.raises(NormalizationError, match="unknown"):
            self._panel(pa.table({"household_id": [1], "unknown": [1.0]}))

    def test_files_have_the_same_rows(self, tmp_path: Path) -> None:
        panel = self._panel(pa.table({"household_id": [1, 2], "income": [0.1, 1e6], "region": ["11", "é"]}))

        written = pq.read_table(panel.to_parquet(tmp_path / "panel.parquet", {"run": "42"}))
        assert written.equals(panel.table)
        assert written.schema.metadata[b"run"] == b"42"
        text = pa_csv.ConvertOptions(column_types={"region": pa.string()})
        assert pa_csv.read_csv(panel.to_csv(tmp_path / "panel.csv"), convert_options=text).equals(panel.table)
