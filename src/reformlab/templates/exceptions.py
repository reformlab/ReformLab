# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Errors about policies: each one says what is wrong, why, and how to fix it."""

from __future__ import annotations

from reformlab.text import Refusal, Text


class TemplateError(Exception):
    """A type of policy that is unknown, or registered twice."""


class PolicyError(Refusal):
    """A policy, a policy set or a file of either that cannot be used as it is."""

    def __init__(self, what: Text, why: Text, fix: Text, invalid_fields: tuple[str, ...] = ()) -> None:
        super().__init__(what, why, fix)
        self.invalid_fields = invalid_fields


class PolicySetNotFoundError(PolicyError):
    """No policy set is saved under this name."""

    def __init__(self, name: str) -> None:
        super().__init__(
            Text(
                f"Policy set '{name}' not found",
                f"Il n'y a pas de politiques enregistrées sous le nom « {name} »",
            ),
            Text(
                "It was deleted, or never saved", "Elles ont été supprimées, ou n'ont jamais été enregistrées"
            ),
            Text("Choose a policy set of the list", "Choisissez un nom de la liste"),
        )
        self.status_code = 404
