# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a step of the yearly run must provide. Steps run in the order they are given."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from reformlab.orchestrator.types import YearState


@runtime_checkable
class OrchestratorStep(Protocol):
    """A step has a name and changes the state of one year."""

    @property
    def name(self) -> str: ...

    def execute(self, year: int, state: YearState) -> YearState: ...
