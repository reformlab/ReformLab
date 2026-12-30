# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Errors of the computation engines."""

from __future__ import annotations


class EngineNotInstalledError(Exception):
    """A package of OpenFisca is missing."""

    def __init__(self, package: str) -> None:
        super().__init__(f"{package} is not installed. Install it with: uv sync --extra openfisca")


class ApiMappingError(Exception):
    """The engine cannot compute this policy on this population; the user can correct it."""

    def __init__(self, *, summary: str, reason: str, fix: str) -> None:
        self.summary = summary
        self.reason = reason
        self.fix = fix
        super().__init__(f"{summary} - {reason} - {fix}")
