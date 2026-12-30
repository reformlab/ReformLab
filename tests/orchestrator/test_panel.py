# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What the population says of its households, in the results of a run."""

from __future__ import annotations

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from reformlab.orchestrator.panel import (
    PanelOutput,
    describe_households,
    is_kind,
    kinds_of_household,
    values_of,
)

_IDS = list(range(100))
_POPULATION = pa.table(
    {
        "household_id": _IDS,
        "income": [float(i % 7) for i in _IDS],
        "household_weight": [2.0] * 100,
        "consumption_units": [1.0, 1.5] * 50,
        "tenure": ["owner", "tenant"] * 50,
        "floor": [float("nan"), 1.0, 2.0, 3.0] * 25,
        "fifty": [i % 50 for i in _IDS],
        "fifty_one": [i % 51 for i in _IDS],
        "revenue": [i % 3 for i in _IDS],
        "visits": [[1, 2]] * 100,
    }
)
_PANEL = pa.table({"household_id": _IDS * 2, "year": [2026] * 100 + [2027] * 100, "income": [1.0] * 200})


def test_columns_with_few_values_are_kept_and_named_apart_from_the_amounts() -> None:
    assert kinds_of_household(_POPULATION) == {
        "tenure": "tenure",
        "floor": "floor",
        "fifty": "fifty",
        "population_revenue": "revenue",
    }
    panel, renamed = describe_households(_PANEL, _POPULATION)
    assert panel.column_names == [
        "household_id", "year", "income", "household_weight", "consumption_units",
        "tenure", "floor", "fifty", "population_revenue",
    ]  # fmt: skip
    assert len(renamed) == 1 and "'population_revenue'" in renamed[0].en
    assert panel["income"].to_pylist() == [1.0] * 200
    assert panel["tenure"].to_pylist() == ["owner", "tenant"] * 100
    assert values_of(_POPULATION["floor"]) == [1.0, 2.0, 3.0, None]


def test_a_name_already_taken_is_not_taken_twice() -> None:
    population = _POPULATION.append_column("population_revenue", pa.array(["a", "b"] * 50))
    assert kinds_of_household(population) == {
        "tenure": "tenure",
        "floor": "floor",
        "fifty": "fifty",
        "population_population_revenue": "revenue",
        "population_revenue": "population_revenue",
    }
    panel, renamed = describe_households(_PANEL.append_column("tenure", pa.array([1.0] * 200)), _POPULATION)
    assert panel["tenure"].to_pylist() == [1.0] * 200
    assert panel["population_tenure"].to_pylist()[:2] == ["owner", "tenant"]
    assert len(renamed) == 2


def test_an_engine_that_returns_what_it_received_changes_nothing() -> None:
    received = _PANEL.append_column("tenure", pa.array(["owner", "tenant"] * 100))
    panel, renamed = describe_households(received, _POPULATION)
    assert panel.column_names.count("tenure") == 1 and "population_tenure" not in panel.column_names
    assert len(renamed) == 1


def test_results_of_other_households_are_left_as_they_are() -> None:
    other = _PANEL.set_column(0, "household_id", pa.array([-i for i in _IDS] * 2))
    for panel, population in ((other, _POPULATION), (_PANEL, _POPULATION.drop_columns(["household_id"]))):
        assert describe_households(panel, population) == (panel, [])


def test_columns_of_the_population_take_no_memory_for_the_next_years() -> None:
    one, two = (describe_households(table, _POPULATION)[0] for table in (_PANEL[:100], _PANEL))
    first, second = (table["tenure"].chunks[-1].buffers()[1] for table in (two[:100], two))
    assert first.address == second.address
    assert pa.types.is_dictionary(one["tenure"].type)


@pytest.mark.parametrize("name", ["tenure", "fifty"])
def test_a_file_remembers_what_describes_households(name: str, tmp_path: Path) -> None:
    panel = describe_households(_PANEL, _POPULATION)[0]
    schema = pq.read_schema(PanelOutput(panel).to_parquet(tmp_path / "panel.parquet"))
    assert is_kind(schema.field(name)) and not is_kind(schema.field("income"))
