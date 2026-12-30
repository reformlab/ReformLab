# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Errors about policies: each one says what is wrong, why, and how to fix it."""

from __future__ import annotations


class TemplateError(Exception):
    """A type of policy that is unknown, or registered twice."""


class PolicyError(Exception):
    """A policy, a policy set or a file of either that cannot be used as it is."""

    def __init__(self, *, summary: str, reason: str, fix: str, invalid_fields: tuple[str, ...] = ()) -> None:
        self.summary = summary
        self.reason = reason
        self.fix = fix
        self.invalid_fields = invalid_fields
        super().__init__(f"{summary}: {reason}. {fix}")


class PolicySetNotFoundError(PolicyError):
    """No policy set is saved under this name."""
