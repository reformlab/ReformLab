# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What the policies change in the aid that households receive, and in what they take with it.

Everything is the difference between two paths of the same households, under the law and with the policies:

- an aid goes to those who take an option in the year on each path, not to those who would under the law;
- some of the aid added goes to households that would take the same option the same year anyway. Each takes it
  with one chance under the law, and another with the policies: both happen together with the lower one at
  most, so this figure is the most that it can be;
- what a policy only brings forward is one more in its year, and one less in the year when it would have come.
  So what is taken, and what each one more costs, are also counted since the first year.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import inf, isfinite
from typing import TYPE_CHECKING, Any

import numpy as np

from reformlab.investment.decision import PAYERS, STATE, Decision
from reformlab.investment.model import Path, Taken

if TYPE_CHECKING:
    from reformlab.governance.manifest import AssumptionEntry

INVESTMENT_DECISIONS = "investment_decisions"  # key of the manifest entry


@dataclass(frozen=True)
class TwoPaths:
    """What households take under the law, then with the policies.

    ``weight`` is the number of households behind each one. ``decision`` keeps one of them, None all.
    """

    law: Path
    policies: Path
    weight: np.ndarray

    def taken(self, year: int, decision: str | None = None) -> list[tuple[Taken, Taken]]:
        """Pair what is taken in each market in a year: under the law, then with the policies."""
        markets = zip(self.law.taken[year], self.policies.taken[year], strict=True)
        return [pair for pair in markets if decision in (None, pair[0].decision.id)]

    def cost(self, year: int, payer: str = STATE, decision: str | None = None) -> float:
        """Return what the policies add to the aid that one pays in a year, in EUR."""
        given = [
            (law.aid.get(payer, 0.0), policies.aid.get(payer, 0.0))
            for law, policies in self.taken(year, decision)
        ]
        return sum(after - before for before, after in given)

    def windfall(self, year: int, payer: str = STATE, decision: str | None = None) -> float:
        """Return at most how much more goes to those who would take the same in the same year, in EUR."""
        total = 0.0
        for law, policies in self.taken(year, decision):
            for (paid_by, i), added in policies.added.items():
                if paid_by == payer:
                    before, after = law.number[i], policies.number[i]
                    anyway = np.divide(before, after, out=np.zeros(len(after)), where=after > 0)
                    total += float(self.weight @ (added * np.minimum(anyway, 1)))
        return total

    def more(self, year: int, decision: str | None = None) -> float:
        """Return how many more take the options whose aid the policies change. 0 when they change none."""
        return sum(
            float(self.weight @ (policies.number[i] - law.number[i]))
            for law, policies in self.taken(year, decision)
            for i in {i for _, i in policies.added}
        )


def aid_by_year(
    paths: Sequence[TwoPaths], decisions: Sequence[Decision], years: Sequence[int]
) -> list[dict[str, Any]]:
    """Return the figures of each year, for all decisions together (``decision`` is None) then for each one.

    One row for each payer. A figure is [result, lowest, highest]: the result comes from the first of
    ``paths``, and the range from all of them.

    - ``cost``: what the policies add to the aid, in EUR. ``windfall``: how much of it, at most, goes to
      households that would take the same option the same year anyway.
    - ``more``: how many more take the options whose aid a policy changes, for one decision.
      ``more_so_far``: the same since the first year.
    - ``cost_per_more``: the cost since the first year for each of these. None when nothing more is taken for
      this money, and None as the highest when it is so in a part of the range.
    """

    def over_time(read: Callable[..., float], **about: Any) -> np.ndarray:
        return np.array([[read(both, year, **about) for year in years] for both in paths])

    def figure(of_each_path: np.ndarray) -> list[float | None] | None:
        ends = (of_each_path[0], of_each_path.min(), of_each_path.max())
        return [float(end) if isfinite(end) else None for end in ends] if isfinite(ends[0]) else None

    rows: list[dict[str, Any]] = []
    for name, some in [(None, decisions), *((one.id, [one]) for one in decisions)]:
        paying = {payer for one in some for option in one.options for payer in option.aid}
        changed = any(policies.added for year in years for _, policies in paths[0].taken(year, name))
        more = over_time(TwoPaths.more, decision=name)
        so_far = more.cumsum(axis=1)
        for payer in (one for one in PAYERS if one in paying or (one == STATE and name is None)):
            cost = over_time(TwoPaths.cost, payer=payer, decision=name)
            windfall = over_time(TwoPaths.windfall, payer=payer, decision=name)
            spent = cost.cumsum(axis=1)
            each = np.divide(spent, so_far, out=np.full(spent.shape, inf), where=spent * so_far > 0)
            for i, year in enumerate(years):
                row = {"year": year, "decision": name, "paid_by": payer}
                figures = {"cost": cost, "windfall": windfall}
                if name and changed:
                    figures |= {"more": more, "more_so_far": so_far, "cost_per_more": each}
                rows.append(row | {key: figure(values[:, i]) for key, values in figures.items()})
    return sorted(rows, key=lambda row: row["year"])


def recorded_investment(assumptions: Sequence[AssumptionEntry]) -> dict[str, Any] | None:
    """Read back the decisions of a run from its manifest, None if it had none."""
    for entry in assumptions:
        if entry["key"] == INVESTMENT_DECISIONS:
            return dict(entry["value"])
    return None


def recorded_aid(assumptions: Sequence[AssumptionEntry]) -> dict[str, dict[int, dict[str, Any]]]:
    """Return what the policies of a run add to the aid, for all decisions together: by payer, then by year.

    A row is one of ``aid_by_year``. Nothing for a run without decisions.
    """
    found: dict[str, dict[int, dict[str, Any]]] = {}
    for row in (recorded_investment(assumptions) or {}).get("aid", ()):
        if row["decision"] is None:
            found.setdefault(row["paid_by"], {})[row["year"]] = row
    return found
