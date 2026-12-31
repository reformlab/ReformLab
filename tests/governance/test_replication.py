# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A run can be checked by someone else. The acceptance tests do it with real figures."""

from __future__ import annotations

import hashlib
import json
import zipfile
from dataclasses import replace
from pathlib import Path

import pyarrow as pa
import pytest

from reformlab.computation.mock_adapter import MockAdapter
from reformlab.computation.types import PopulationData
from reformlab.governance.errors import ReplicationPackageError
from reformlab.governance.replication import (
    export_replication_package,
    import_replication_package,
    reproduce_from_package,
)
from reformlab.interfaces.api import run_policy_set, run_scenario
from reformlab.interfaces.result import SimulationResult
from reformlab.templates.portfolios.portfolio import PolicyConfig as PolicyOfASet
from reformlab.templates.portfolios.portfolio import PolicyPortfolio
from reformlab.templates.schema import CarbonTaxParameters, PolicyConfig

# The region of the second household is not known: the same absence must be found again
HOUSEHOLDS = (
    "household_id,household_weight,income,carbon_emissions,region\n"
    "1,1,20000,2,north\n2,1,30000,2,\n3,1,40000,2,south\n"
)


def engine(error: float = 0.0) -> MockAdapter:
    """Return an engine whose tax depends on the policy and the year, wrong by ``error``."""

    def compute(population: PopulationData, policy: PolicyConfig, year: int) -> pa.Table:
        table = population.primary_table
        rate = policy.policy.rate_schedule[year]
        tax = [rate * household + error for household in table["household_id"].to_pylist()]
        return table.append_column("carbon_tax", pa.array(tax))

    return MockAdapter(compute_fn=compute)


@pytest.fixture
def population(tmp_path: Path) -> Path:
    path = tmp_path / "population.csv"
    path.write_text(HOUSEHOLDS, encoding="utf-8")
    return path


@pytest.fixture
def run(population: Path) -> SimulationResult:
    return run_scenario(
        {
            "template_name": "tax",
            "policy": {"rate_schedule": {2025: 10.0, 2026: 20.0}},
            "policy_type": "carbon_tax",
            "start_year": 2025,
            "end_year": 2026,
            "seed": 7,
            "population_path": str(population),
        },
        adapter=engine(),
    )


def test_the_same_run_gives_the_same_results(run: SimulationResult, population: Path, tmp_path: Path) -> None:
    package = import_replication_package(run.export_replication_package(tmp_path))
    again = reproduce_from_package(package, engine(), population_path=population)

    assert again.passed, again.differences
    assert again.result is not None and again.result.manifest.seeds == {"master": 7}
    assert package.panel["carbon_tax"].to_pylist() == [10.0, 20.0, 30.0, 20.0, 40.0, 60.0]


def test_a_policy_set_is_reproduced_too(population: Path, tmp_path: Path) -> None:
    policies = tuple(
        PolicyOfASet(policy=CarbonTaxParameters({2025: rate}), name=name)
        for name, rate in (("a", 1.0), ("b", 2.0))
    )
    run = run_policy_set(
        PolicyPortfolio(name="set", policies=policies),
        engine(),
        start_year=2025,
        end_year=2025,
        population_path=population,
    )
    package = import_replication_package(export_replication_package(run, tmp_path))

    assert reproduce_from_package(package, engine(), population_path=population).passed


def test_other_results_are_located(run: SimulationResult, population: Path, tmp_path: Path) -> None:
    package = import_replication_package(run.export_replication_package(tmp_path))
    again = reproduce_from_package(package, engine(error=0.5), population_path=population)

    assert again.differences == (
        "carbon_tax differs in 6 rows, first household_id 1, year 2025: 10.5 instead of 10.0",
    )
    assert reproduce_from_package(
        package, engine(error=0.5), population_path=population, tolerance=0.5
    ).passed


def test_a_run_that_fails_is_a_difference(run: SimulationResult, population: Path, tmp_path: Path) -> None:
    package = import_replication_package(run.export_replication_package(tmp_path))
    again = reproduce_from_package(
        package, MockAdapter(compute_fn=lambda *_: 1 / 0), population_path=population
    )  # type: ignore[arg-type,return-value]

    assert not again.passed and again.result is None
    assert "division by zero" in again.differences[0]


def test_another_population_is_refused(run: SimulationResult, population: Path, tmp_path: Path) -> None:
    package = import_replication_package(run.export_replication_package(tmp_path))
    population.write_text(HOUSEHOLDS.replace("40000", "40001"), encoding="utf-8")

    with pytest.raises(ReplicationPackageError, match="not the population file"):
        reproduce_from_package(package, engine(), population_path=population)


@pytest.mark.parametrize("name", ["manifest.json", "panel.parquet"])
def test_a_package_changed_after_the_export_is_refused(
    name: str, run: SimulationResult, tmp_path: Path
) -> None:
    path = run.export_replication_package(tmp_path)
    with zipfile.ZipFile(path) as package:
        content = {item: package.read(item) for item in package.namelist()}
    if name == "manifest.json":
        content[name] = content[name].replace(b"20.0", b"21.0")
    else:
        content[name] = content[name][:-1] + b"?"
    with zipfile.ZipFile(path, "w") as package:
        for item, data in content.items():
            package.writestr(item, data)

    with pytest.raises(ReplicationPackageError, match="changed"):
        import_replication_package(path)


def test_a_package_of_an_older_version_says_to_export_the_run_again(
    run: SimulationResult, tmp_path: Path
) -> None:
    """Its manifest has other fields: it cannot be told apart from one that somebody changed."""
    path = run.export_replication_package(tmp_path)
    with zipfile.ZipFile(path) as package:
        manifest, panel = json.loads(package.read("manifest.json")), package.read("panel.parquet")
    del manifest["step_years"]
    signed = manifest | {"integrity_hash": ""}
    text = json.dumps(signed, sort_keys=True, separators=(",", ":"))
    signed["integrity_hash"] = hashlib.sha256(text.encode()).hexdigest()
    with zipfile.ZipFile(path, "w") as package:
        package.writestr("manifest.json", json.dumps(signed))
        package.writestr("panel.parquet", panel)

    with pytest.raises(ReplicationPackageError, match="older version of ReformLab wrote it. Simulate"):
        import_replication_package(path)


def test_what_is_not_a_package_is_refused(run: SimulationResult, tmp_path: Path) -> None:
    (tmp_path / "text.zip").write_text("no")

    for path in (tmp_path / "text.zip", tmp_path / "missing.zip"):
        with pytest.raises(ReplicationPackageError, match="not a replication package"):
            import_replication_package(path)
    with pytest.raises(ReplicationPackageError, match="not a folder"):
        run.export_replication_package(tmp_path / "missing")
    with pytest.raises(ReplicationPackageError, match="succeeded"):
        export_replication_package(replace(run, success=False), tmp_path)
