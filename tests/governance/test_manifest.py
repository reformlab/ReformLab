# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The manifest cannot be changed without notice, and it is the same text everywhere."""

from __future__ import annotations

import hashlib
import json
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from typing import Any

import pytest

from reformlab.governance.errors import ManifestIntegrityError, ManifestValidationError
from reformlab.governance.hashing import hash_bytes, hash_file
from reformlab.governance.manifest import RunManifest

REQUIRED = {
    "manifest_id": "run-1",
    "created_at": "2026-02-27T10:00:00+00:00",
    "engine_version": "0.1.0",
    "adapter_version": "44.2.2",
}
FULL = RunManifest(
    **REQUIRED,
    policy={"rate_schedule": {"2026": 100.0}},
    assumptions=[{"key": "share", "value": [0.1, None], "source": "computation", "is_default": True}],
    warnings=["long run"],
    step_pipeline=["computation"],
    seeds={"master": 42},
    population_id="fr-deciles-2017",
    data_hashes={"population": "a" * 64},
)


def test_a_manifest_read_back_is_the_same() -> None:
    signed = FULL.with_integrity_hash()

    assert RunManifest.from_json(signed.to_json()) == signed
    signed.verify_integrity()


def test_the_text_does_not_depend_on_the_order_of_the_values() -> None:
    other = replace(FULL, policy={}, seeds={"b": 1, "a": 2})

    assert other.to_json() == replace(other, seeds={"a": 2, "b": 1}).to_json()
    assert list(json.loads(other.to_json())) == sorted(json.loads(other.to_json()))


@pytest.mark.parametrize(
    "change",
    [{"policy": {"rate_schedule": {"2026": 101.0}}}, {"warnings": []}, {"engine_version": "0.2.0"}],
)
def test_any_change_is_noticed(change: dict[str, Any]) -> None:
    with pytest.raises(ManifestIntegrityError, match="run-1"):
        replace(FULL.with_integrity_hash(), **change).verify_integrity()


def test_a_manifest_without_hash_proves_nothing() -> None:
    with pytest.raises(ManifestIntegrityError):
        FULL.verify_integrity()


def test_nobody_can_change_it_from_outside() -> None:
    policy = {"rate_schedule": {"2026": 100.0}}
    manifest = RunManifest(**REQUIRED, policy=policy)
    policy["rate_schedule"]["2026"] = 999.0

    assert manifest.policy == {"rate_schedule": {"2026": 100.0}}
    with pytest.raises(FrozenInstanceError):
        manifest.manifest_id = "other"  # type: ignore[misc]


@pytest.mark.parametrize("name", REQUIRED)
def test_the_identity_of_the_run_is_required(name: str) -> None:
    with pytest.raises(ManifestValidationError, match=name):
        RunManifest(**{**REQUIRED, name: ""})


@pytest.mark.parametrize("value", [float("nan"), Path("file"), {1, 2}])
def test_values_that_json_cannot_write_are_refused(value: Any) -> None:
    with pytest.raises(ManifestValidationError, match="JSON"):
        RunManifest(**REQUIRED, policy={"value": value})


@pytest.mark.parametrize("text", ["not json", "[]", '{"manifest_id": "run-1"}'])
def test_another_text_is_not_a_manifest(text: str) -> None:
    with pytest.raises(ManifestValidationError):
        RunManifest.from_json(text)


def test_a_manifest_of_an_older_version_can_be_read() -> None:
    old = json.dumps({**REQUIRED, "scenario_version": "1.0", "runtime_mode": "live"})

    assert RunManifest.from_json(old) == RunManifest(**REQUIRED)


def test_files_are_known_by_their_sha256(tmp_path: Path) -> None:
    content = bytes(range(256)) * 1000
    (tmp_path / "data").write_bytes(content)

    assert hash_file(tmp_path / "data") == hash_bytes(content) == hashlib.sha256(content).hexdigest()
