# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The manifest of a run: what was simulated, with which data, program and assumptions."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field, fields, replace
from typing import Any, TypedDict

from reformlab.governance.errors import ManifestIntegrityError, ManifestValidationError
from reformlab.text import Written


class AssumptionEntry(TypedDict):
    """A value the calculation needed and that the user did not give, or a choice they made."""

    key: str
    value: Any
    source: Written  # where it was set, such as "computation"
    is_default: bool


@dataclass(frozen=True)
class RunManifest:
    """Everything needed to run the same simulation again. It holds only what JSON can write."""

    manifest_id: str
    created_at: str  # ISO 8601, UTC
    engine_version: str  # ReformLab
    adapter_version: str  # OpenFisca and the law of the country, or the engine given instead
    policy: dict[str, Any] = field(default_factory=dict)
    assumptions: list[AssumptionEntry] = field(default_factory=list)
    warnings: list[Any] = field(default_factory=list)  # texts, as ``{"en": ..., "fr": ...}`` once created
    step_pipeline: list[str] = field(default_factory=list)  # what was done each year, in order
    step_years: int = 1  # the results keep one year in so many, and the last one
    seeds: dict[str, int] = field(default_factory=dict)
    population_id: str = ""  # empty when the file was given directly
    population_source: str = ""  # "bundled" or "uploaded"
    data_hashes: dict[str, str] = field(default_factory=dict)  # SHA-256 of the files read
    output_hashes: dict[str, str] = field(default_factory=dict)  # and of those written with it
    integrity_hash: str = ""  # SHA-256 of all the rest

    def __post_init__(self) -> None:
        """Copy the content as JSON gives it back, so that nobody can change it from outside."""
        for name in ("manifest_id", "created_at", "engine_version", "adapter_version"):
            if not getattr(self, name):
                raise ManifestValidationError(f"The manifest needs a value for '{name}'")
        try:
            content = json.loads(json.dumps(asdict(self), allow_nan=False))
        except (TypeError, ValueError) as exc:
            raise ManifestValidationError(f"The manifest has a value that JSON cannot write: {exc}") from exc
        for name, value in content.items():
            object.__setattr__(self, name, value)

    def to_json(self) -> str:
        """Return the same text for the same content, on every machine."""
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_json(cls, text: str) -> RunManifest:
        """Read a manifest. Fields that this version does not know are left out."""
        try:
            data = json.loads(text)
            return cls(**{item.name: data[item.name] for item in fields(cls) if item.name in data})
        except (TypeError, ValueError) as exc:
            raise ManifestValidationError(f"This is not a manifest: {exc}") from exc

    def compute_integrity_hash(self) -> str:
        """Return the SHA-256 of all fields but the hash itself."""
        return hashlib.sha256(replace(self, integrity_hash="").to_json().encode()).hexdigest()

    def with_integrity_hash(self) -> RunManifest:
        """Return this manifest with its hash, before it is saved."""
        return replace(self, integrity_hash=self.compute_integrity_hash())

    def verify_integrity(self) -> None:
        """Raise ManifestIntegrityError if something changed since the hash was computed."""
        if self.integrity_hash != self.compute_integrity_hash():
            raise ManifestIntegrityError(
                f"The manifest {self.manifest_id} was changed after the run, or it has no integrity hash"
            )
