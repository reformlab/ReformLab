# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Exception types for the public API layer.

Provides user-friendly exception types with structured error information.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from reformlab.governance.memory import MemoryEstimate


class ConfigurationError(Exception):
    """Raised when a configuration is invalid before execution begins.

    Follows the canonical error format: "[What failed] — [Why] — [How to fix]".

    Attributes:
        field_path: Dot-separated path to the invalid field (e.g., "scenario.start_year").
        expected: Description of expected type/value.
        actual: The actual invalid value provided.
        fix: Actionable guidance on how to resolve the error.
        message: Full error message combining all context.
    """

    def __init__(
        self,
        *,
        field_path: str,
        expected: str,
        actual: Any,
        message: str | None = None,
        fix: str | None = None,
    ) -> None:
        self.field_path = field_path
        self.expected = expected
        self.actual = actual
        self.fix = fix

        if message is None:
            # Follow canonical format: [What failed] — [Why] — [How to fix]
            what = f"Configuration error at '{field_path}'"
            why = f"Expected {expected}, got {actual!r}"

            if fix is None:
                # Generate default fix guidance
                fix = f"Provide a valid {expected}"

            self.fix = fix
            message = f"{what} — {why} — {fix}"

        self.message = message
        super().__init__(message)


class SimulationError(Exception):
    """Raised when a simulation fails during execution.

    Follows the canonical error format: "[What failed] — [Why] — [How to fix]".

    Attributes:
        message: Description of the execution failure.
        cause: Optional underlying exception that caused the failure.
        fix: Optional actionable guidance on how to resolve the error.
        status_code: HTTP-style status associated with the error.
    """

    def __init__(
        self,
        message: str,
        *,
        cause: Exception | None = None,
        fix: str | None = None,
        status_code: int = 500,
    ) -> None:
        self.message = message
        self.cause = cause
        self.fix = fix
        self.status_code = status_code
        super().__init__(message)


class GroupingRefused(ConfigurationError):
    """The results cannot be grouped as asked. Raised before the run starts."""

    status_code = 422

    def __init__(self, what: str, why: str, fix: str) -> None:
        super().__init__(
            field_path="group_by", expected=fix, actual=why, message=f"{what} — {why} — {fix}", fix=fix
        )
        self.what, self.why = what, why


class HouseholdsNotKept(SimulationError):
    """What is asked needs every household, and the run only kept its results by group."""

    status_code = 409

    def __init__(self, need: str, columns: Sequence[str]) -> None:
        self.what = f"{need} needs every household"
        kept = ", ".join(["tenth of households", *columns])
        self.why = f"This run only kept its results by group: year, {kept}"
        fix = "Run the simulation again and keep every household"
        super().__init__(f"{self.what} — {self.why} — {fix}", fix=fix, status_code=self.status_code)


@dataclass(frozen=True)
class ValidationIssue:
    """A single validation issue with structured context.

    Attributes:
        field_path: Dot-separated path to the invalid field.
        expected: Description of expected type/value.
        actual: The actual invalid value provided.
        fix: Actionable guidance on how to resolve the issue.
        message: Full formatted message for this issue.
    """

    field_path: str
    expected: str
    actual: Any
    fix: str
    message: str


class ValidationErrors(Exception):
    """Raised when multiple configuration validation issues are found.

    Aggregates all validation issues and reports them together instead of
    failing fast on the first error. Follows the canonical format for each issue.

    Attributes:
        issues: List of all validation issues found.
        message: Combined message listing all issues.
    """

    def __init__(self, issues: list[ValidationIssue]) -> None:
        self.issues = issues

        if len(issues) == 1:
            message = f"Configuration validation failed — {issues[0].message}"
        else:
            message_lines = [
                f"Configuration validation failed — {len(issues)} issues found — Fix the following errors:"
            ]
            for issue in issues:
                message_lines.append(f"  • {issue.message}")

            message = "\n".join(message_lines)

        self.message = message
        super().__init__(message)


class MemoryWarning(UserWarning):
    """Warning emitted when simulation may exceed available memory.

    Follows canonical format: "[What] — [Why] — [How to fix]".

    Attributes:
        estimate: MemoryEstimate with usage details.
        message: Formatted warning message.
    """

    def __init__(self, estimate: MemoryEstimate) -> None:
        """Initialize memory warning with estimate.

        Args:
            estimate: MemoryEstimate instance with memory usage details.
        """
        self.estimate = estimate
        self.message = (
            f"Memory warning — Population of {estimate.population_size:,} households "
            f"over {estimate.projection_years} years requires ~{estimate.estimated_gb:.1f}GB, "
            f"but only {estimate.available_gb:.1f}GB available "
            f"(threshold: {estimate.threshold_gb:.1f}GB for safe operation on 16GB machine) — "
            "Reduce population size, reduce projection horizon, increase available memory, "
            "or intentionally bypass with skip_memory_check=True / "
            "REFORMLAB_SKIP_MEMORY_WARNING=true"
        )
        # The estimate, not the text: Python rebuilds an exception from these
        # arguments when it passes from one process to another.
        super().__init__(estimate)

    def __str__(self) -> str:
        return self.message
