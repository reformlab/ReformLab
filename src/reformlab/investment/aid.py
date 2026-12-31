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
- a tax on an option is counted in the same way, as one more payer: the buyers, who pay the State;
- what a policy only brings forward is one more in its year, and one less in the year when it would have come.
  So what is taken, and what each one more costs, are also counted since the first year.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from math import inf, isfinite
from typing import TYPE_CHECKING, Any

import numpy as np

from reformlab.investment.decision import Decision
from reformlab.investment.model import ByOption, Taken
from reformlab.templates.purchase_aid import BUYERS, STATE, WHO_PAYS

if TYPE_CHECKING:
    from reformlab.governance.manifest import AssumptionEntry

INVESTMENT_DECISIONS = "investment_decisions"  # key of the manifest entry


@dataclass(frozen=True)
class Added:
    """What the policies change in one market during a year, for the whole country.

    Attributes:
        cost: What they add to what each payer pays, in EUR. ``paid``: all that it pays with the policies.
        windfall: At most how much more goes to those who would take the same in the same year.
        withdrawn: At most how much less goes to those who take the same in the same year.
        more: How many more take each option.
        changed: The payers and the options (by their position) whose aid, or tax, they change.
    """

    cost: Mapping[str, float]
    paid: Mapping[str, float]
    windfall: Mapping[str, float]
    withdrawn: Mapping[str, float]
    more: Sequence[float]
    changed: frozenset[tuple[str, int]]


# By year, decision and way
AddedByYear = Mapping[tuple[int, str, str], Added]


def added(weight: np.ndarray, law: Taken, policies: Taken) -> Added:
    """Compare what households take in one market under the law, then with the policies.

    ``weight`` is the number of households behind each one.
    """
    payers = sorted({*law.aid, *policies.aid})
    before, after = (
        {payer: float(weight @ taken.aid[payer]) if payer in taken.aid else 0.0 for payer in payers}
        for taken in (law, policies)
    )

    def of_the_same(without: ByOption, with_them: ByOption) -> dict[str, float]:
        """Return at most how much of what an aid changes is for those who take the same on both paths."""
        found = dict.fromkeys(payers, 0.0)
        for one in (one for one in with_them if one in without):
            found[one[0]] += float(weight @ np.minimum(without[one], with_them[one]))
        return found

    return Added(
        cost={payer: after[payer] - before[payer] for payer in payers},
        paid=after,
        windfall=of_the_same(law.added, policies.added),
        withdrawn=of_the_same(law.removed, policies.removed),
        more=((policies.number - law.number) @ weight).tolist(),
        changed=frozenset({*policies.added, *policies.removed}),
    )


def aid_by_year(
    outcomes: Sequence[AddedByYear], decisions: Sequence[Decision], years: Sequence[int]
) -> list[dict[str, Any]]:
    """Return the figures of each year, for all decisions together (``decision`` is None) then for each one.

    One row for each payer. A figure is [result, lowest, highest]: the result comes from the first of
    ``outcomes``, and the range from all of them.

    - ``cost``: what the policies change in the aid paid, in EUR, or in the tax that the buyers pay.
      ``windfall``: how much more, at most, goes to households that would take the same option the same year
      anyway. ``withdrawn``: how much less, at most, goes to those who take the same option all the same.
    - ``more``: how many more take the options whose aid a policy changes, for one decision. For the buyers,
      those whose tax it changes. ``more_so_far``: the same since the first year.
    - ``cost_per_more``: the cost since the first year for each of these, for a payer whose aid a policy
      changes. For the State, less the tax that the policies bring it with the same decision. Below 0, more
      is taken and the payer saves money. When less is taken and less is paid, it is what the payer saves for
      each one less. None when more is paid and nothing more is taken, and None as the highest when it is so
      in a part of the range. It grows with the years when households would have bought later anyway.
    """

    def over_time(name: str | None, read: Callable[[Added, set[tuple[str, int]]], float]) -> np.ndarray:
        """Add up what is read of each market of a decision, for each outcome (rows) and year (columns).

        ``read`` also receives the payers and the options of the market whose aid the policies change in one
        of the years.
        """
        found = np.zeros((len(outcomes), len(years)))
        for row, outcome in zip(found, outcomes, strict=True):
            changed = defaultdict[tuple[str, str], set[tuple[str, int]]](set)
            for (_, decision, way), one in outcome.items():
                changed[decision, way] |= one.changed
            for (year, decision, way), one in outcome.items():
                if name in (None, decision):
                    row[years.index(year)] += read(one, changed[decision, way])
        return found

    def of_payer(name: str | None, what: str, payer: str) -> np.ndarray:
        return over_time(name, lambda one, _: getattr(one, what).get(payer, 0.0))

    def of_options(name: str | None, changed_for: Collection[str]) -> np.ndarray:
        """Count how many more take the options whose aid, or tax, changes for one of these payers."""

        def more(one: Added, changed: set[tuple[str, int]]) -> float:
            return sum(one.more[option] for option in {of for payer, of in changed if payer in changed_for})

        return over_time(name, more)

    def figure(of_each_outcome: np.ndarray) -> list[float | None] | None:
        ends = (of_each_outcome[0], of_each_outcome.min(), of_each_outcome.max())
        return [float(end) if isfinite(end) else None for end in ends] if isfinite(ends[0]) else None

    rows: list[dict[str, Any]] = []
    for name in [None, *(decision.id for decision in decisions)]:
        own = [one for (_, decision, _), one in outcomes[0].items() if name in (None, decision)]
        paying = {payer for one in own for payer in one.paid}
        changed = {payer for one in own for payer, _ in one.changed} if name else set()
        for payer in (one for one in WHO_PAYS if one in paying or (one == STATE and name is None)):
            figures = {what: of_payer(name, what, payer) for what in ("cost", "windfall", "withdrawn")}
            alike = {one for one in changed if (one == BUYERS) == (payer == BUYERS)}
            more = of_options(name, alike)
            so_far, spent = more.cumsum(axis=1), figures["cost"].cumsum(axis=1)
            if payer == STATE:
                spent = spent - of_payer(name, "cost", BUYERS).cumsum(axis=1)
            for_something = (so_far > 0) | (spent * so_far > 0)
            each = np.divide(spent, so_far, out=np.full(spent.shape, inf), where=for_something)
            figures |= {"more": more, "more_so_far": so_far} if alike else {}
            figures |= {"cost_per_more": each} if payer in changed - {BUYERS} else {}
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
    """Return what the policies of a run add to what each payer pays: by payer, then by year.

    A row is one of ``aid_by_year``, for all decisions together. Nothing for a run without decisions.
    """
    found: dict[str, dict[int, dict[str, Any]]] = {}
    for row in (recorded_investment(assumptions) or {}).get("aid", ()):
        if row["decision"] is None:
            found.setdefault(row["paid_by"], {})[row["year"]] = row
    return found
