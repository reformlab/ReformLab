# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Governance subsystem for reproducibility and auditability.

This module provides immutable run manifests for documenting all parameters,
data sources, and assumptions used in simulation runs. Manifests support
integrity verification, deterministic serialization, and tamper detection.

Public API:
    RunManifest: Immutable manifest schema with integrity hashing
    ManifestIntegrityError: Raised on tampering detection
    ManifestValidationError: Raised on schema validation failures
    ReplicationPackageError: Raised on replication package export/import failures
    capture_assumptions: Capture structured assumption entries
    capture_mappings: Capture mapping configuration
    capture_policy: Capture policy snapshot
    capture_warnings: Capture warnings for manifest
    hash_file: Compute SHA-256 hash of a file
    hash_input_artifacts: Hash input data files
    hash_output_artifacts: Hash output artifacts
    verify_artifact_hashes: Verify stored hashes against current files
    ArtifactVerificationResult: Hash verification result
    MemoryEstimate: Memory usage estimate for simulation runs
    estimate_memory_usage: Estimate memory usage for a simulation
    get_available_memory: Get available system memory
    PackageArtifact: Single artifact entry in a replication package index
    PackageIndex: Manifest index for a replication package
    ReplicationPackageMetadata: Metadata returned after package export
    ImportedPackage: Loaded replication package with all typed artifacts
    ReproductionResult: Result of reproduce_from_package() with diagnostics
    export_replication_package: Export a simulation run as a replication package
    import_replication_package: Import a replication package from disk
    reproduce_from_package: Re-execute simulation from an imported package
"""

from reformlab.governance.capture import (
    TESTED_MAX_HORIZON_YEARS,
    TESTED_MAX_POPULATION_SIZE,
    capture_assumptions,
    capture_mappings,
    capture_policy,
    capture_unsupported_config_warning,
    capture_unvalidated_mapping_warning,
    capture_unvalidated_template_warning,
    capture_warnings,
)
from reformlab.governance.errors import (
    ManifestIntegrityError,
    ManifestValidationError,
    ReplicationPackageError,
)
from reformlab.governance.hashing import (
    ArtifactVerificationResult,
    hash_file,
    hash_input_artifacts,
    hash_output_artifacts,
    verify_artifact_hashes,
)
from reformlab.governance.manifest import RunManifest
from reformlab.governance.memory import (
    MemoryEstimate,
    estimate_memory_usage,
    get_available_memory,
)
from reformlab.governance.replication import (
    ImportedPackage,
    PackageArtifact,
    PackageIndex,
    ReplicationPackageMetadata,
    ReproductionResult,
    export_replication_package,
    import_replication_package,
    reproduce_from_package,
)

__all__ = [
    "RunManifest",
    "ManifestIntegrityError",
    "ManifestValidationError",
    "TESTED_MAX_HORIZON_YEARS",
    "TESTED_MAX_POPULATION_SIZE",
    "capture_assumptions",
    "capture_mappings",
    "capture_policy",
    "capture_unsupported_config_warning",
    "capture_unvalidated_mapping_warning",
    "capture_unvalidated_template_warning",
    "capture_warnings",
    "hash_file",
    "hash_input_artifacts",
    "hash_output_artifacts",
    "verify_artifact_hashes",
    "ArtifactVerificationResult",
    "MemoryEstimate",
    "estimate_memory_usage",
    "get_available_memory",
    "PackageArtifact",
    "PackageIndex",
    "ReplicationPackageMetadata",
    "ReplicationPackageError",
    "ImportedPackage",
    "ReproductionResult",
    "export_replication_package",
    "import_replication_package",
    "reproduce_from_package",
]
