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


def step_between(years: Sequence[int]) -> int:
    """Return how many years apart the results of a run are, 1 when it has a single one."""
    return years[1] - years[0] if len(years) > 1 else 1


def run_years(
    years: range,
    steps: Sequence[Step],
    *,
    seed: int | None = None,
    initial_data: dict[str, Any] | None = None,
) -> dict[int, YearState]:
    """Return the state at the end of each year.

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
        states[year] = state
        data = state.data
    return states
