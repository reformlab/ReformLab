# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Replication package: a ZIP file with the results of a run and its manifest.

Another person can read it, check that nothing was changed, run the same simulation again
and compare. The file of the population is not inside, because its licence may forbid to
share it: the manifest has its SHA-256, and another file is refused.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from reformlab.governance.errors import (
    ManifestIntegrityError,
    ManifestValidationError,
    ReplicationPackageError,
)
from reformlab.governance.hashing import hash_bytes, hash_file
from reformlab.governance.manifest import RunManifest
from reformlab.text import Text, read_written

if TYPE_CHECKING:
    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.interfaces.result import SimulationResult
    from reformlab.investment import InvestmentRun
    from reformlab.orchestrator.runner import Step
    from reformlab.templates.portfolios.portfolio import PolicyPortfolio
    from reformlab.templates.schema import PolicyParameters

_MANIFEST = "manifest.json"
_PANEL = "panel.parquet"


@dataclass(frozen=True)
class ReplicationPackage:
    """A package whose content matches the hashes written with it."""

    manifest: RunManifest
    panel: pa.Table


@dataclass(frozen=True)
class ReproductionResult:
    """What differs between the results of a package and those computed again."""

    differences: tuple[str, ...]
    result: SimulationResult | None  # None when the run failed

    @property
    def passed(self) -> bool:
        return not self.differences


def export_replication_package(result: SimulationResult, folder: Path) -> Path:
    """Write the package of a run in this folder, and return the path of the ZIP file."""
    if not result.success or result.kept is None:
        raise ReplicationPackageError("Only a run that succeeded, with its results, can be exported")
    if not folder.is_dir():
        raise ReplicationPackageError(f"{folder} is not a folder")
    households = result.households(Text("A replication package", "Un paquet de réplication"))
    buffer = io.BytesIO()
    pq.write_table(households.table, buffer)
    manifest = replace(result.manifest, output_hashes={_PANEL: hash_bytes(buffer.getvalue())})
    path = folder / f"{manifest.manifest_id}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr(_MANIFEST, manifest.with_integrity_hash().to_json())
        package.writestr(_PANEL, buffer.getvalue())
    return path


def import_replication_package(path: Path) -> ReplicationPackage:
    """Read a package, and refuse one that was changed or damaged."""
    try:
        with zipfile.ZipFile(path) as package:
            manifest = RunManifest.from_json(package.read(_MANIFEST).decode())
            panel = package.read(_PANEL)
        manifest.verify_integrity()
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
        raise ReplicationPackageError(f"{path} is not a replication package: {exc}") from exc
    except (ManifestValidationError, ManifestIntegrityError) as exc:
        raise ReplicationPackageError(
            f"{path} cannot be used: somebody changed the record of the run, or an older version of "
            f"ReformLab wrote it. Simulate the run again and export it with this version ({exc})"
        ) from exc
    if hash_bytes(panel) != manifest.output_hashes.get(_PANEL):
        raise ReplicationPackageError(f"The results in {path} were changed after the export")
    return ReplicationPackage(manifest, pq.read_table(io.BytesIO(panel)))


def reproduce_from_package(
    package: ReplicationPackage,
    adapter: ComputationAdapter,
    *,
    tolerance: float = 0.0,
    population_path: Path | None = None,
    steps: tuple[Step, ...] | None = None,
) -> ReproductionResult:
    """Run the simulation of a package again, and compare the results.

    Args:
        package: What ``import_replication_package`` returned.
        adapter: Engine that computes the policy.
        tolerance: Largest gap accepted between two amounts.
        population_path: File of the households used by the original run.
        steps: Steps that the original run added after the computation.
    """
    if tolerance < 0:
        raise ReplicationPackageError(f"The tolerance is {tolerance}: give 0 or more")
    expected = package.manifest.data_hashes.get("population")
    if population_path and expected and hash_file(population_path) != expected:
        raise ReplicationPackageError(f"{population_path} is not the population file of the original run")
    try:
        result = _run_again(package, adapter, population_path, steps)
    except Exception as exc:  # any failure of the run is an answer, not a fault of the caller
        return ReproductionResult((f"the run failed: {exc}",), None)
    panel = result.panel_output.table if result.panel_output else pa.table({})
    return ReproductionResult(tuple(_differences(package.panel, panel, tolerance)), result)


def _run_again(
    package: ReplicationPackage,
    adapter: ComputationAdapter,
    population_path: Path | None,
    steps: tuple[Step, ...] | None,
) -> SimulationResult:
    from reformlab.interfaces.api import (
        ScenarioConfig,
        compare_with_current_law,
        run_policy_set,
        run_scenario,
        run_with_decisions,
    )
    from reformlab.investment import recorded_investment
    from reformlab.templates.current_law import recorded_law

    manifest, policy = package.manifest, package.manifest.policy
    years = sorted(set(package.panel["year"].to_pylist()))
    seed = manifest.seeds.get("master")
    laws = recorded_law(manifest.assumptions)

    def simulate(adapter: ComputationAdapter) -> SimulationResult:
        if "policies" in policy:
            return run_policy_set(
                _recorded_policy_set(policy),
                adapter,
                start_year=years[0],
                end_year=years[-1],
                step_years=manifest.step_years,
                seed=seed,
                population_path=population_path,
                skip_memory_check=True,
            )
        scenario = ScenarioConfig(
            template_name="reproduction",
            policy=policy,
            policy_type=policy.get("policy_type"),
            start_year=years[0],
            end_year=years[-1],
            step_years=manifest.step_years,
            seed=seed,
            population_path=population_path,
        )
        return run_scenario(scenario, adapter, steps=steps, skip_memory_check=True)

    if decisions := recorded_investment(manifest.assumptions):
        investment = _recorded_purchases(decisions, policy, population_path, years, laws)
        return run_with_decisions(simulate, investment, adapter, population_path=population_path, seed=seed)
    result = simulate(adapter)
    if not laws:
        return result
    return compare_with_current_law(
        result, adapter, population_path=population_path, seed=seed, laws=laws
    )


def _recorded_policy_set(recorded: dict[str, Any]) -> PolicyPortfolio:
    """Rebuild the policy set that ``run_policy_set`` recorded in the manifest."""
    from reformlab.templates.policy_format import policy_from_dict
    from reformlab.templates.portfolios.portfolio import PolicyPortfolio
    from reformlab.templates.schema import PolicyConfig

    return PolicyPortfolio(
        name=read_written(recorded["name"]),
        policies=tuple(
            PolicyConfig(
                name=read_written(item["name"]), policy=policy_from_dict(item["policy"], item["policy_type"])
            )
            for item in recorded["policies"]
        ),
    )


def _recorded_purchases(
    decisions: dict[str, Any],
    policy: dict[str, Any],
    population_path: Path | None,
    years: Sequence[int],
    laws: Sequence[PolicyParameters],
) -> InvestmentRun:
    """Rebuild what households bought during the run, from the values in its manifest."""
    from reformlab.interfaces.api import load_population
    from reformlab.investment import recorded_run
    from reformlab.templates.policy_format import policy_from_dict

    if population_path is None:
        raise ValueError("this run has investment decisions: give the population file it used")
    entries = policy.get("policies") or [{"policy": policy, "policy_type": policy.get("policy_type")}]
    policies = [policy_from_dict(entry["policy"], entry["policy_type"]) for entry in entries]
    households = load_population(population_path).tables["default"]
    return recorded_run(decisions, households, policies, years, laws)


def _differences(original: pa.Table, again: pa.Table, tolerance: float) -> list[str]:
    """Compare two panels, one line for each column that differs."""
    if set(original.column_names) != set(again.column_names):
        return [f"the columns are {sorted(again.column_names)} instead of {sorted(original.column_names)}"]
    if original.num_rows != again.num_rows:
        return [f"there are {again.num_rows} rows instead of {original.num_rows}"]
    keys = [key for key in ("household_id", "year") if key in original.column_names]
    if keys:
        order = [(key, "ascending") for key in keys]
        original, again = original.sort_by(order), again.sort_by(order)
    found = []
    for name in original.column_names:
        before, after = original[name], again[name]
        if before.equals(after):
            continue
        if pa.types.is_floating(before.type) and pa.types.is_floating(after.type):
            first, second = before.to_numpy(), after.to_numpy()
            both_missing = np.isnan(first) & np.isnan(second)
            different = ~(both_missing | (np.abs(first - second) <= tolerance))
        else:
            different = np.array(
                [one != other for one, other in zip(before.to_pylist(), after.to_pylist(), strict=True)]
            )
        if different.any():
            row = int(np.argmax(different))
            where = ", ".join(f"{key} {original[key][row]}" for key in keys)
            found.append(
                f"{name} differs in {int(different.sum())} rows, first {where or f'row {row}'}: "
                f"{after[row]} instead of {before[row]}"
            )
    return found
