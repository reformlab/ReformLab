# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Errors of a run: each one says what is wrong, why, and how to fix it."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from reformlab.data.weights import ROW_STANDS_FOR, Unit
from reformlab.text import Refusal, Text, Written, in_both, listed, number

if TYPE_CHECKING:
    from reformlab.governance.memory import MemoryEstimate


class ConfigurationError(Refusal):
    """An argument of the Python API that cannot be used.

    In English only: the screen checks these values before it sends them.
    """

    def __init__(self, *, field_path: str, expected: str, actual: Any, fix: str | None = None) -> None:
        super().__init__(
            Text.same(f"Configuration error at '{field_path}'"),
            Text.same(f"Expected {expected}, got {actual!r}"),
            Text.same(fix or f"Provide a valid {expected}"),
        )
        self.field_path = field_path
        self.expected = expected
        self.actual = actual


@dataclass(frozen=True)
class ValidationIssue:
    """One of the mistakes of a ``ValidationErrors``."""

    field_path: str
    expected: str
    actual: Any
    fix: str

    def __str__(self) -> str:
        return f"'{self.field_path}': expected {self.expected}, got {self.actual!r}. {self.fix}"


class ValidationErrors(Refusal):
    """Every mistake found in the arguments of a run, in English only as ``ConfigurationError``."""

    def __init__(self, issues: Sequence[ValidationIssue]) -> None:
        super().__init__(
            Text.same("The run cannot start"),
            Text.same("; ".join(map(str, issues))),
            Text.same("Correct these values"),
        )
        self.issues = issues


class SimulationError(Refusal):
    """A run that failed, or results that cannot give what is asked."""


class GroupingRefused(Refusal):
    """The results cannot be grouped as asked. Raised before the run starts."""


RUN_AGAIN = Text("Run the simulation again", "Relancez la simulation")


class HouseholdsNotKept(SimulationError):
    """What is asked needs every household, or tax household, and the run only kept its results by group."""

    def __init__(self, need: Text, columns: Sequence[Written], unit: Unit) -> None:
        one, several = ROW_STANDS_FOR[unit]
        names = [Text("year", "année"), Text(f"tenth of {several.en}", f"dixième de {several.fr}")]
        for name in map(in_both, columns):
            names.append(Text(name.en[:1].lower() + name.en[1:], name.fr[:1].lower() + name.fr[1:]))
        kept = listed(names)
        super().__init__(
            Text(f"{need.en} needs every {one.en}", f"{need.fr} demande le détail de chaque {one.fr}"),
            Text(
                f"This run only kept its results by group: {kept.en}",
                f"Cette simulation n'a conservé que ses résultats par groupe : {kept.fr}",
            ),
            Text(
                f"Run the simulation again and keep every {one.en}",
                f"Relancez la simulation en conservant chaque {one.fr}",
            ),
            status_code=409,
        )


class MemoryWarning(UserWarning):
    """A run may need more memory than the computer has. ``text`` says it in both languages."""

    def __init__(self, estimate: MemoryEstimate) -> None:
        rows, years = number(estimate.population_size), estimate.projection_years
        needed = number(estimate.estimated_gb, ".1f")
        possible = number(min(estimate.available_gb, estimate.threshold_gb), ".1f")
        choices = Text(", with what households choose,", ", avec ce que les ménages choisissent,")
        if not estimate.households_choose:
            choices = Text("", "")
        self.estimate = estimate
        self.text = Text(
            f"{rows.en} rows over {years} years{choices.en} need about {needed.en} GB of memory, more than "
            f"the {possible.en} GB that a run can take on this computer",
            f"{rows.fr} lignes sur {years} ans{choices.fr} demandent environ {needed.fr} Go de mémoire, plus "
            f"que les {possible.fr} Go qu'une simulation peut occuper sur cette machine",
        )
        # The estimate, not the text: Python rebuilds an exception from these arguments when it
        # passes from one process to another.
        super().__init__(estimate)

    def __str__(self) -> str:
        return (
            f"{self.text}. Take fewer rows or fewer years, or go on anyway with skip_memory_check=True "
            "or REFORMLAB_SKIP_MEMORY_WARNING=true"
        )
