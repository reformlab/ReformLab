# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What the policies change in the aid that households receive, and in what they take with it.

Everything is the difference between two paths of the same households, under the law and with the policies:

- an aid goes to those who take an option in the year on each path, not to those who would under the law;
- some of the aid added goes to households that would take the same option the same year anyway, and some of
  the aid removed is taken from households that take the same option all the same. The two are never netted.
  Such a household counts among those who take the option under the law, and among those who take it with the
  policies. So the most that this can be, household by household, is the lower of what the new aid adds for
  the first ones and of what it adds for the second ones;
- only an aid that a policy changes is counted there, see ``assumptions_of``;
- what a policy only brings forward is one more in its year, and one less in the year when it would have come.
  So what is taken, and what each one more costs, are also counted since the first year.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from math import inf, isfinite
from typing import TYPE_CHECKING, Any

import numpy as np

from reformlab.investment.decision import Decision
from reformlab.investment.model import ByOption, Path, Taken
from reformlab.templates.purchase_aid import PAYERS, STATE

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

    @cached_property
    def changed_aids(self) -> frozenset[tuple[str, str, str, int]]:
        """Return the aids that the policies change in any year: decision, market, payer, option."""
        return frozenset(
            (one.decision.id, one.way.id, payer, i)
            for in_a_year in self.policies.taken.values()
            for one in in_a_year
            for payer, i in {*one.added, *one.removed}
        )

    def taken(self, year: int, decision: str | None = None) -> list[tuple[Taken, Taken]]:
        """Pair what is taken in each market in a year: under the law, then with the policies."""
        markets = zip(self.law.taken[year], self.policies.taken[year], strict=True)
        return [pair for pair in markets if decision in (None, pair[0].decision.id)]

    def cost(self, year: int, payer: str = STATE, decision: str | None = None) -> float:
        """Return what the policies add to the aid that one pays in a year, in EUR."""
        return sum(
            float(self.weight @ (policies.aid[payer] - law.aid[payer]))
            for law, policies in self.taken(year, decision)
            if payer in law.aid
        )

    def paid_with_policies(self, year: int) -> float:
        """Return the aid that the State pays in a year with the policies, in EUR."""
        taken = (one.aid.get(STATE) for one in self.policies.taken[year])
        return sum(float(self.weight @ aid) for aid in taken if aid is not None)

    def windfall(self, year: int, payer: str = STATE, decision: str | None = None) -> float:
        """Return at most how much more goes to those who would take the same in the same year, in EUR."""
        return sum(
            self._of_the_same(law.added, policies.added, payer)
            for law, policies in self.taken(year, decision)
        )

    def withdrawn(self, year: int, payer: str = STATE, decision: str | None = None) -> float:
        """Return at most how much less goes to those who take the same in the same year, in EUR."""
        return sum(
            self._of_the_same(law.removed, policies.removed, payer)
            for law, policies in self.taken(year, decision)
        )

    def _of_the_same(self, law: ByOption, policies: ByOption, payer: str) -> float:
        """Return at most how much of what an aid changes is for those who take the same on both paths."""
        return sum(
            float(self.weight @ np.minimum(law[one], policies[one]))
            for one in policies
            if one[0] == payer and one in law
        )

    def more(self, year: int, decision: str | None = None) -> float:
        """Return how many more take the options whose aid the policies change in one of the years."""
        return sum(
            float(self.weight @ (policies.number[i] - law.number[i]))
            for law, policies in self.taken(year, decision)
            for i in {i for *market, _, i in self.changed_aids if market == [law.decision.id, law.way.id]}
        )


# For each decision and payer, a row for each of ``_OF_A_PAYER``. Without payer, what is taken more
AidTotals = Mapping[tuple[str | None, str | None], np.ndarray]
_OF_A_PAYER = {"cost": TwoPaths.cost, "windfall": TwoPaths.windfall, "withdrawn": TwoPaths.withdrawn}


def aid_totals(groups: Sequence[TwoPaths], decisions: Sequence[Decision], years: Sequence[int]) -> AidTotals:
    """Return what ``aid_by_year`` needs of the paths of each group of decisions, for each year (columns)."""

    def over_time(read: Callable[..., float], *about: str | None) -> list[float]:
        return [sum(read(both, year, *about) for both in groups) for year in years]

    totals: dict[tuple[str | None, str | None], np.ndarray] = {}
    for name in (None, *(one.id for one in decisions)):
        totals[name, None] = np.array(over_time(TwoPaths.more, name))
        for payer in PAYERS:
            totals[name, payer] = np.array([over_time(read, payer, name) for read in _OF_A_PAYER.values()])
    return totals


def aid_by_year(
    central: Sequence[TwoPaths],
    totals: Sequence[AidTotals],
    decisions: Sequence[Decision],
    years: Sequence[int],
) -> list[dict[str, Any]]:
    """Return the figures of each year, for all decisions together (``decision`` is None) then for each one.

    One row for each payer. A figure is [result, lowest, highest]: the result comes from the first of
    ``totals``, that of the paths of ``central``, and the range from all of them.

    - ``cost``: what the policies change in the aid paid, in EUR. ``windfall``: how much more, at most, goes
      to households that would take the same option the same year anyway. ``withdrawn``: how much less, at
      most, goes to those who take the same option all the same.
    - ``more``: how many more take the options whose aid a policy changes, for one decision.
      ``more_so_far``: the same since the first year.
    - ``cost_per_more``: the cost since the first year for each of these, for a payer whose aid a policy
      changes. Below 0, more is taken and the payer saves money. When less is taken and less is paid, it is
      what the payer saves for each one less. None when more is paid and nothing more is taken, and None as
      the highest when it is so in a part of the range. It grows with the years when households would have
      bought later anyway.
    """

    def figure(of_each_path: np.ndarray) -> list[float | None] | None:
        ends = (of_each_path[0], of_each_path.min(), of_each_path.max())
        return [float(end) if isfinite(end) else None for end in ends] if isfinite(ends[0]) else None

    rows: list[dict[str, Any]] = []
    for name, some in [(None, decisions), *((one.id, [one]) for one in decisions)]:
        paying = {payer for one in some for option in one.options for payer in option.aid}
        changed = {payer for both in central for of, _, payer, _ in both.changed_aids if of == name}
        more = np.array([one[name, None] for one in totals])
        so_far = more.cumsum(axis=1)
        for payer in (one for one in PAYERS if one in paying or (one == STATE and name is None)):
            of_payer = zip(*(one[name, payer] for one in totals), strict=True)
            figures = {key: np.array(of_each) for key, of_each in zip(_OF_A_PAYER, of_payer, strict=True)}
            spent = figures["cost"].cumsum(axis=1)
            for_something = (so_far > 0) | (spent * so_far > 0)
            each = np.divide(spent, so_far, out=np.full(spent.shape, inf), where=for_something)
            if changed:
                figures |= {"more": more, "more_so_far": so_far}
            if payer in changed:
                figures["cost_per_more"] = each
            for i, year in enumerate(years):
                row = {"year": year, "decision": name, "paid_by": payer}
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
