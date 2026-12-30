# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A run that needs too much memory warns before it starts."""

from __future__ import annotations

import pickle
import warnings
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from reformlab.computation.mock_adapter import MockAdapter
from reformlab.governance.memory import estimate_memory_usage
from reformlab.interfaces.api import ScenarioConfig, check_memory_requirements, run_scenario
from reformlab.interfaces.errors import MemoryWarning
from reformlab.text import Text

_GB = 1024**3


def _config(tmp_path: Path, households: int, end_year: int) -> ScenarioConfig:
    path = tmp_path / "population.parquet"
    amounts = {"household_weight": 1.0, "income": 30_000.0, "carbon_emissions": 2.0}
    columns = {name: [amount] * households for name, amount in amounts.items()}
    pq.write_table(pa.table({"household_id": range(households), **columns}), path)
    return ScenarioConfig(
        template_name="test", policy={}, start_year=2025, end_year=end_year, population_path=path
    )


@pytest.fixture
def small(tmp_path: Path) -> ScenarioConfig:
    return _config(tmp_path, 1_000, 2030)


@pytest.fixture
def large(tmp_path: Path) -> ScenarioConfig:
    return _config(tmp_path, 600_000, 2035)


@pytest.fixture(autouse=True)
def computer_with_2_gb(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("reformlab.governance.memory.get_available_memory", lambda: 2 * _GB)


def _memory_warnings(config: ScenarioConfig, **options: bool) -> list[str]:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        assert run_scenario(config, adapter=MockAdapter(), **options).success
    return [str(w.message) for w in caught if issubclass(w.category, MemoryWarning)]


def test_a_small_population_does_not_warn(small: ScenarioConfig) -> None:
    result = check_memory_requirements(small)
    assert (result.should_warn, result.message) == (False, "")
    assert (result.estimate.population_size, result.estimate.projection_years) == (1_000, 6)
    assert _memory_warnings(small) == []


def test_a_large_one_warns_and_says_what_to_do(large: ScenarioConfig) -> None:
    result = check_memory_requirements(large)
    assert result.should_warn
    assert isinstance(result.message, Text)
    assert result.message.en.startswith("600,000 households over 11 years need about ")
    assert "more than the 2.0 GB" in result.message.en and "plus que les 2,0 Go" in result.message.fr
    (warning,) = _memory_warnings(large)
    assert warning.startswith(result.message.en)
    assert "skip_memory_check=True" in warning and "REFORMLAB_SKIP_MEMORY_WARNING" in warning


def test_the_same_run_fits_on_a_usual_computer(
    large: ScenarioConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("reformlab.governance.memory.get_available_memory", lambda: 8 * _GB)
    assert not check_memory_requirements(large).should_warn


@pytest.mark.filterwarnings("ignore::reformlab.interfaces.errors.MemoryWarning")
def test_the_warning_is_in_the_manifest(large: ScenarioConfig) -> None:
    manifest = run_scenario(large, adapter=MockAdapter()).manifest
    assert any("600,000 households" in w["en"] for w in manifest.warnings)


def test_it_can_be_turned_off_for_a_run(large: ScenarioConfig) -> None:
    assert _memory_warnings(large, skip_memory_check=True) == []


@pytest.mark.parametrize("value", ["true", "True", "1", "YES"])
def test_it_can_be_turned_off_for_a_computer(
    large: ScenarioConfig, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("REFORMLAB_SKIP_MEMORY_WARNING", value)
    assert not check_memory_requirements(large).should_warn


def test_without_a_file_100_000_households_are_assumed() -> None:
    config = ScenarioConfig(template_name="test", policy={}, start_year=2025, end_year=2030)
    assert check_memory_requirements(config).estimate.population_size == 100_000


def test_the_warning_survives_a_change_of_process() -> None:
    warning = MemoryWarning(estimate_memory_usage(population_size=600_000, projection_years=11))
    copy = pickle.loads(pickle.dumps(warning))
    assert (copy.estimate, str(copy)) == (warning.estimate, str(warning))
