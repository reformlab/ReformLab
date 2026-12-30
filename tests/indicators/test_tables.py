# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Statistics by group, budget, winners and losers, and comparison, on figures checked by hand."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest

from reformlab.indicators import budget, side_by_side, statistics_by_group, winners_and_losers


def _panel(**columns: Any) -> pa.Table:
    """Ten households of 10,000 to 100,000 EUR in 2026, or as many as the columns have rows."""
    rows = len(next(iter(columns.values()))) if columns else 10
    incomes = [10_000.0 * (i + 1) for i in range(rows)]
    return pa.table({"household_id": range(rows), "year": [2026] * rows, "income": incomes} | columns)


def _figures(table: pa.Table) -> dict[tuple[Any, ...], float]:
    """Index the values by the other columns, without the name of the column they are about."""
    keys = [name for name in table.column_names if name not in ("field_name", "value")]
    return {tuple(row[key] for key in keys): row["value"] for row in table.to_pylist()}


class TestStatisticsByGroup:
    def test_each_tenth_has_its_statistics(self) -> None:
        table = statistics_by_group(_panel(carbon_tax=[float(i) for i in range(20)])).table

        tax = _figures(table.filter(pa.compute.equal(table["field_name"], "carbon_tax")))
        assert [tax[tenth, "mean"] for tenth in range(1, 11)] == [2 * i + 0.5 for i in range(10)]
        assert [tax[10, metric] for metric in ("count", "median", "sum", "min", "max")] == [
            2, 18.5, 37.0, 18.0, 19.0,
        ]  # fmt: skip
        assert set(table["field_name"].to_pylist()) == {"carbon_tax", "income"}

    def test_a_row_counts_for_the_households_it_stands_for(self) -> None:
        panel = _panel(carbon_tax=[1.0, 4.0], household_weight=[300.0, 100.0], region_code=["11", "11"])

        tax = statistics_by_group(panel, "region_code").table.slice(0, 6)
        assert _figures(tax) == {
            ("11", "count"): 400,
            ("11", "mean"): 1.75,
            ("11", "median"): 1.0,
            ("11", "sum"): 700.0,
            ("11", "min"): 1.0,
            ("11", "max"): 4.0,
        }

    def test_tenths_are_those_of_each_year(self) -> None:
        """Were they those of all years, the first year would fill the first five tenths."""
        first = _panel(tax=[1.0] * 10)
        later = first.set_column(1, "year", pa.array([2027] * 10)).set_column(
            2, "income", pa.array([1e6 + i for i in range(10)])
        )
        panel = pa.concat_tables([later, first])

        by_year = _figures(
            statistics_by_group(panel, by_year=True).table.filter(pa.compute.field("metric") == "count")
        )
        assert set(by_year) == {(t, y, "count") for t in range(1, 11) for y in (2026, 2027)}
        both = _figures(statistics_by_group(panel).table.filter(pa.compute.field("metric") == "count"))
        assert set(both.values()) == {2}

    def test_another_income_can_sort_the_households(self) -> None:
        panel = _panel(wealth=[float(-i) for i in range(10)])
        table = statistics_by_group(panel, income_field="wealth").table

        income = _figures(table.filter(pa.compute.field("field_name") == "income"))
        assert income[1, "mean"] == 100_000.0

    @pytest.mark.parametrize(
        ("group", "column"),
        [
            ("decile", {"income": [None, float("nan"), 3.0, 4.0]}),
            ("region_code", {"region_code": [None, "  ", "11", "24"]}),
            ("size", {"size": [None, float("inf"), 1.0, 2.0]}),
        ],
    )
    def test_households_without_a_group_are_left_out_and_counted(
        self, group: str, column: dict[str, Any]
    ) -> None:
        result = statistics_by_group(_panel(tax=[1.0] * 4, **column), group)

        assert "2 rows have no value" in result.warnings[0]
        table = result.table
        counts = table.filter(
            (pa.compute.field("metric") == "count") & (pa.compute.field("field_name") == "tax")
        )
        assert sum(counts["value"].to_pylist()) == 2

    @pytest.mark.parametrize(
        ("columns", "group", "text"),
        [
            ({}, "region_code", "no column 'region_code'"),
            ({"region_code": ["", ""]}, "region_code", "No household has a value"),
        ],
    )
    def test_a_group_that_cannot_be_made_is_explained(
        self, columns: dict[str, Any], group: str, text: str
    ) -> None:
        with pytest.raises(ValueError, match=text):
            statistics_by_group(_panel(**columns), group)


class TestBudget:
    PANEL = pa.table(
        {
            "household_id": [1, 2, 1, 2],
            "year": [2026, 2026, 2027, 2027],
            "household_weight": [10.0, 1.0, 10.0, 1.0],
            "carbon_tax": [5.0, 7.0, 6.0, None],
            "redistribution": [1.0, 2.0, 1.0, 2.0],
        }
    )

    def test_taxes_minus_what_is_given_back(self) -> None:
        figures = _figures(budget(self.PANEL).table)

        assert [figures[2026, name] for name in ("revenue", "cost", "balance")] == [57.0, 12.0, 45.0]
        assert [figures[2027, name] for name in ("revenue", "cost", "balance")] == [60.0, 12.0, 48.0]
        cumulative = [figures[2027, f"cumulative_{name}"] for name in ("revenue", "cost", "balance")]
        assert cumulative == [117.0, 24.0, 93.0]

    def test_the_columns_can_be_chosen(self) -> None:
        figures = _figures(budget(self.PANEL, revenue_fields=["redistribution"]).table)
        assert (figures[2026, "revenue"], figures[2026, "cost"]) == (12.0, 0.0)

    @pytest.mark.parametrize(
        ("name", "text"), [("missing", r"no column \['missing'\]"), ("names", "does not hold numbers")]
    )
    def test_columns_that_cannot_be_added_up(self, name: str, text: str) -> None:
        with pytest.raises(ValueError, match=text):
            budget(self.PANEL.append_column("names", pa.array(list("abcd"))), [name])


class TestWinnersAndLosers:
    BEFORE = _panel(
        disposable_income=[100.0] * 4, region_code=["11"] * 4, household_weight=[1.0, 2.0, 3.0, 4.0]
    )

    def _after(self, *incomes: float) -> pa.Table:
        """The second run, whose own weights and groups must not count."""
        return _panel(disposable_income=list(incomes), household_weight=[99.0] * 4)

    def test_households_are_counted_and_their_changes_added_up(self) -> None:
        after = self._after(110.0, 104.0, 95.0, 70.0)
        figures = _figures(winners_and_losers(self.BEFORE, after, "region_code", threshold=5.0).table)

        assert {metric: value for (_, metric), value in figures.items()} == {
            "winner_count": 1,  # more than 5 EUR
            "neutral_count": 5,
            "loser_count": 4,
            "mean_gain": pytest.approx(18 / 3),  # every gain, even a small one
            "mean_loss": pytest.approx(135 / 7),
            "median_change": pytest.approx(-5.0),
            "total_gain": 18.0,
            "total_loss": 135.0,
            "net_change": -117.0,
        }

    def test_rows_are_matched_by_household_and_year(self) -> None:
        before = pa.concat_tables([self.BEFORE, self.BEFORE.set_column(1, "year", pa.array([2027] * 4))])
        after = before.take(list(range(7, -1, -1))).slice(1)  # reversed, without the last household of 2027

        result = winners_and_losers(before, after, by_year=True)

        assert result.warnings == ["1 rows are in only one of the two runs: they are left out"]
        assert not [row for row in result.table.to_pylist() if "gain" in row["metric"] and row["value"]]
        assert set(result.table["year"].to_pylist()) == {2026, 2027}

    def test_a_household_without_income_after_is_not_counted(self) -> None:
        figures = _figures(
            winners_and_losers(
                self.BEFORE, self._after(101.0, float("nan"), 98.0, 100.0), "region_code"
            ).table
        )
        counts = [figures["11", f"{name}_count"] for name in ("winner", "loser", "neutral")]
        assert counts == [1, 3, 4]

    def test_a_repeated_household_is_refused(self) -> None:
        twice = self.BEFORE.set_column(0, "household_id", pa.array([0, 0, 1, 1]))
        with pytest.raises(ValueError, match="second run has the same household_id several times"):
            winners_and_losers(self.BEFORE, twice)

    def test_a_missing_column_is_named_with_its_run(self) -> None:
        with pytest.raises(ValueError, match=r"second run has no column \['disposable_income'\]"):
            winners_and_losers(self.BEFORE, _panel())
        with pytest.raises(ValueError, match=r"first run has no column \['size'\]"):
            winners_and_losers(self.BEFORE, self.BEFORE, "size")


class TestSideBySide:
    @staticmethod
    def _table(**values: float) -> pa.Table:
        return pa.table({"metric": list(values), "value": list(values.values())})

    def test_the_others_are_compared_with_the_baseline(self) -> None:
        tables = {"low": self._table(tax=1.0, cost=2.0), "high": self._table(cost=5.0, tax=3.0, new=9.0)}

        assert side_by_side(tables, "low").to_pylist() == [
            {"metric": "tax", "low": 1.0, "high": 3.0, "delta_high": 2.0},
            {"metric": "cost", "low": 2.0, "high": 5.0, "delta_high": 3.0},
            {"metric": "new", "low": None, "high": 9.0, "delta_high": None},
        ]
        assert side_by_side(tables).column_names == ["metric", "low", "high"]

    @pytest.mark.parametrize("name", ["metric", "delta_low"])
    def test_a_run_cannot_have_the_name_of_a_column(self, name: str) -> None:
        with pytest.raises(ValueError, match=name):
            side_by_side({"low": self._table(tax=1.0), name: self._table(tax=1.0)}, "low")


def test_files_have_the_same_figures(tmp_path: Path) -> None:
    result = budget(TestBudget.PANEL)

    assert pq.read_table(result.export_parquet(tmp_path / "budget.parquet")).equals(result.table)
    assert pa_csv.read_csv(result.export_csv(tmp_path / "budget.csv")).to_pylist() == result.table.to_pylist()
