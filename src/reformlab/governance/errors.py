# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Errors about manifests and replication packages."""

from __future__ import annotations


class ManifestIntegrityError(Exception):
    """The content of a manifest does not match its hash."""


class ManifestValidationError(Exception):
    """A manifest is incomplete, or cannot be read."""


class ReplicationPackageError(Exception):
    """A replication package cannot be written or read."""
