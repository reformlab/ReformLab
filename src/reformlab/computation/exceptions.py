# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Errors of the computation engines."""

from __future__ import annotations

from reformlab.text import Refusal


class EngineNotInstalledError(Exception):
    """A package of OpenFisca is missing."""

    def __init__(self, package: str) -> None:
        super().__init__(f"{package} is not installed. Install it with: uv sync --extra openfisca")


class ApiMappingError(Refusal):
    """The engine cannot compute this policy on this population; the user can correct it."""
