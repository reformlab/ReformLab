# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Run the same steps every year. Each year starts from what the previous one left."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class YearState:
    """What the steps know during a year: ``data`` goes from step to step, then to the next year."""

    year: int
    data: dict[str, Any] = field(default_factory=dict)
    seed: int | None = None  # for random draws: another one each year, always the same in a new run


# A step receives the year and the state, and returns the new state.
Step = Callable[[int, YearState], YearState]


class StepError(Exception):
    """A step failed: ``__cause__`` is the reason, ``completed`` the years before."""

    def __init__(self, year: int, step: str, completed: dict[int, YearState]) -> None:
        self.year = year
        self.step = step
        self.completed = completed
        super().__init__(f"step '{step}' failed in {year}")


def step_name(step: Step) -> str:
    """Return the name of a function, or the one an object gives itself."""
    return getattr(step, "name", None) or getattr(step, "__name__", None) or type(step).__name__


def years_kept(first: int, last: int, step: int = 1) -> tuple[int, ...]:
    """Return the years of the results: one in so many from the first one, and always the last one."""
    return (*range(first, last, step), last)


def run_years(
    years: range,
    steps: Sequence[Step],
    *,
    seed: int | None = None,
    initial_data: dict[str, Any] | None = None,
    record: Callable[[YearState], YearState | None] = lambda state: state,
) -> dict[int, YearState]:
    """Return the state at the end of each year.

    ``record`` returns what to keep of a state, None for nothing. The next year starts from all of it.

    Raises:
        StepError: When a step fails. The years after are not run.
    """
    states: dict[int, YearState] = {}
    data = dict(initial_data or {})
    for year in years:
        state = YearState(year, data, None if seed is None else seed ^ year)
        for step in steps:
            try:
                state = step(year, state)
                if not isinstance(state, YearState):
                    raise TypeError(f"the step returned {type(state).__name__} instead of YearState")
            except Exception as exc:
                logger.exception("event=step_failed year=%d step=%s", year, step_name(step))
                raise StepError(year, step_name(step), states) from exc
        logger.info("event=year_complete year=%d steps=%d seed=%s", year, len(steps), state.seed)
        if (kept := record(state)) is not None:
            states[year] = kept
        data = state.data
    return states
