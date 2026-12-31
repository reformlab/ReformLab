# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Time, memory and disk of a run on more households than the detailed French population has.

The limits are about three times what a computer with 4 cores measured. ``pytest -s`` prints
the measures.
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest

from reformlab.governance.memory import estimate_memory_usage
from reformlab.population.table import read_table

pytestmark = pytest.mark.scale

_HOUSEHOLDS = 485_602
_GROUP_BY = ("tenure", "cars", "dwelling")


@pytest.fixture(scope="module")
def population(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Random households with the columns of the detailed population. Their values mean nothing."""
    rng = np.random.default_rng(1)

    def one_of(*values: object) -> np.ndarray:
        return np.array(values)[rng.integers(0, len(values), _HOUSEHOLDS)]

    table = pa.table(
        {
            "household_id": np.arange(_HOUSEHOLDS),
            "household_weight": rng.uniform(5, 120, _HOUSEHOLDS),
            "income": rng.lognormal(10.3, 0.5, _HOUSEHOLDS),
            "consumption_units": one_of(1.0, 1.5, 1.8, 2.1),
            "energy_transport_fuel": rng.uniform(0, 900, _HOUSEHOLDS),
            "energy_transport_diesel": rng.uniform(0, 900, _HOUSEHOLDS),
            "energy_heating_fuel": rng.uniform(0, 300, _HOUSEHOLDS),
            "energy_natural_gas": rng.uniform(0, 900, _HOUSEHOLDS),
            "tenure": one_of("owner", "private tenant", "social tenant", "free of charge"),
            "cars": one_of(0, 1, 2, 3),
            "persons": one_of(1, 2, 3, 4, 5, 6),
            "dwelling": one_of("house", "flat"),
            "heating": one_of("gas", "oil", "electricity", "district", "wood or other"),
            "age_band": one_of("under 30", "30 to 39", "40 to 49", "50 to 59", "60 to 74", "75 or more"),
            "energy_label": one_of(*"ABCDEFG"),
            "surface_band": one_of("under 30 m2", "40 to 59 m2", "80 to 99 m2", "120 m2 or more"),
            "main_car_energy": one_of("petrol", "diesel", "electric", "none"),
            "department": one_of(*(f"{i:02d}" for i in range(1, 95))),
        }
    )
    path = tmp_path_factory.mktemp("large") / "data.parquet"
    pq.write_table(table, path)
    return path


def _memory(what: str) -> int:
    """Read the memory of this process: ``VmRSS`` is what it has now, ``VmHWM`` the most it had."""
    found = re.search(rf"{what}:\s+(\d+) kB", Path("/proc/self/status").read_text())
    assert found
    return int(found[1]) * 1024


def _measure(path: Path, years: int, keep: str) -> tuple[float, int, int, dict[int, list[float]]]:
    """Run, compare with current law and save. Return the seconds, the bytes and the effects."""
    from reformlab.indicators import effects
    from reformlab.interfaces.api import (
        ScenarioConfig,
        compare_with_current_law,
        create_adapter,
        keep_groups,
        run_scenario,
    )
    from reformlab.orchestrator.panel import PanelOutput

    adapter = create_adapter()
    last = 2025 + years
    scenario = ScenarioConfig(
        template_name="carbon-tax-flat-lump-sum-dividend",
        policy={"rate_schedule": {year: 100.0 for year in range(2026, last + 1)}},
        start_year=2026,
        end_year=last,
        population_path=path,
    )
    before = _memory("VmRSS")
    start = time.perf_counter()
    result = compare_with_current_law(run_scenario(scenario, adapter), adapter, population_path=path)
    result = keep_groups(result, keep, _GROUP_BY)  # type: ignore[arg-type]
    assert result.groups is not None
    files = [PanelOutput(result.groups).to_parquet(path.parent / "groups.parquet")]
    if result.panel_output:
        files.append(result.panel_output.to_parquet(path.parent / "panel.parquet"))
    seconds = time.perf_counter() - start
    memory = _memory("VmHWM") - before
    by_tenth = effects(result.groups)
    return (
        seconds,
        memory,
        sum(file.stat().st_size for file in files),
        {year: _effects_of(by_tenth, year) for year in (2026, last)},
    )


def _effects_of(by_tenth: pa.Table, year: int) -> list[float]:
    return [row["mean_effect"] for row in by_tenth.to_pylist() if row["year"] == year]


@pytest.mark.parametrize(("years", "seconds"), [(1, 10), (10, 45)])
def test_a_large_run_is_quick_and_fits_in_memory(population: Path, years: int, seconds: int) -> None:
    measures = {}
    for keep in ("households", "groups"):
        # A process of its own: the highest memory of the others does not count
        with ProcessPoolExecutor(1, mp_context=get_context("spawn")) as alone:
            measures[keep] = alone.submit(_measure, population, years, keep).result()
        took, memory, disk, _ = measures[keep]
        print(f"\n{years} years, {keep}: {took:.1f} s, {memory / 1e6:.0f} MB, {disk / 1e6:.2f} MB on disk")
        assert took < seconds
        assert memory < estimate_memory_usage(_HOUSEHOLDS, years).estimated_bytes

    full, groups = measures["households"], measures["groups"]
    assert groups[3] == full[3]
    assert groups[2] < 1_000_000
    assert groups[2] < full[2] / 20


def test_a_csv_of_this_size_is_checked_in_a_few_seconds(population: Path, tmp_path: Path) -> None:
    path = tmp_path / "large.csv"
    pa_csv.write_csv(pq.read_table(population), path)
    start = time.perf_counter()
    assert read_table(path).households.num_rows == _HOUSEHOLDS
    assert time.perf_counter() - start < 10
