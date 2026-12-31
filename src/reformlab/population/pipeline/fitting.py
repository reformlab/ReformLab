# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The arithmetic behind ``pipeline.py``: from the shares of published tables to whole households.

1. ``rake`` finds the shares that give every table at once. It is iterative proportional fitting.
2. ``even_places`` gives each household a place between 0 and 1, and ``linked_places`` makes this place
   rise or fall with another characteristic. ``pick`` turns the place into one of the cases.
3. ``Curve`` turns a place into an amount, from published limits such as deciles.

Nothing is drawn at random: the same inputs give the same households. A *kind* is a group of households
that the tables do not tell apart. Kinds are numbered from 0, and each one has a household.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np

# Its multiples, without their whole part, are spread evenly between 0 and 1 wherever one starts or stops
_GOLDEN = (5**0.5 - 1) / 2
# No household is richer than one in a million, or poorer: beyond, a curve gives amounts without limit
_RAREST = 1e-6
# Where else in its kind each household is put, to know how many the tables expect under each amount
PLACES_TRIED = 16

Shape = Literal["even", "logistic"]


def number_alike(columns: Sequence[np.ndarray], size: int) -> np.ndarray:
    """Give the same number to the rows alike in every column. Without a column, all are alike."""
    numbers = np.zeros(size, dtype=np.int64)
    for column in columns:
        values, value = np.unique(column, return_inverse=True)
        _, numbers = np.unique(numbers * len(values) + value, return_inverse=True)
    return numbers


# --- 1. Shares that give every table ----------------------------------------------------------------


@dataclass(frozen=True)
class Target:
    """Totals to reach.

    Attributes:
        cell: For each number, the cell whose total it is part of.
        wanted: The total of each cell. NaN: any total will do.
        counts: What each number counts for in the total.
    """

    cell: np.ndarray
    wanted: np.ndarray
    counts: np.ndarray | float = 1.0

    def totals(self, numbers: np.ndarray) -> np.ndarray:
        """Return the total of each cell."""
        return np.bincount(self.cell.ravel(), (self.counts * numbers).ravel(), len(self.wanted))

    def misplaced(self, numbers: np.ndarray) -> float:
        """Return the part of the total that is in the wrong cell, from 0 to 1."""
        bound = ~np.isnan(self.wanted)
        gaps = np.abs(self.totals(numbers) - self.wanted)[bound]
        return float(gaps.sum() / 2 / max(self.wanted[bound].sum(), 1e-300))


def rake(
    numbers: np.ndarray, targets: Sequence[Target], *, precision: float = 1e-5, rounds: int = 2000
) -> np.ndarray:
    """Multiply the numbers, target after target, until every cell has its total.

    The result is the closest to the first numbers, in relative entropy. A number that starts at 0 stays
    at 0. When targets contradict each other, the last one is reached and the others are missed a little:
    ``Target.misplaced`` says by how much.
    """
    for _ in range(rounds):
        before = numbers
        for target in targets:
            totals = target.totals(numbers)
            moved = (totals > 0) & ~np.isnan(target.wanted)
            factors = np.divide(target.wanted, totals, out=np.ones_like(totals), where=moved)
            numbers = numbers * factors[target.cell]
        if np.abs(numbers - before).max() <= precision * np.abs(numbers).max():
            break
    return numbers


# --- 2. From shares to whole households --------------------------------------------------------------


def even_places(kind: np.ndarray, others: Sequence[np.ndarray]) -> np.ndarray:
    """Place each household between 0 and 1, evenly in its kind and among those alike in the ``others``.

    So a case chosen by the place has the same share everywhere in a kind: it depends on nothing else.
    """
    order = np.lexsort([*reversed(others), kind])
    places = np.empty(len(kind))
    places[order] = _evenly(len(kind))
    return places


def linked_places(
    kind: np.ndarray, even: np.ndarray, links: Sequence[tuple[np.ndarray, float]], counts: np.ndarray
) -> np.ndarray:
    """Place the households of each kind so that their place rises with other characteristics.

    Each link is a characteristic and its strength. With a strength of 1, the households are in the order of
    the characteristic. With 0, in the order of ``even``, and with -1 in the opposite order. The shares of
    each kind do not change: a household takes as much room as it counts for in the tables. If a table counts
    persons, a tenth of a kind is a tenth of its persons, even when a link puts the large households at the
    bottom.
    """
    mixed = (1 - sum(abs(strength) for _, strength in links)) * even
    for other, strength in links:
        mixed = mixed + strength * _rank_in_kind(kind, other, even)
    # In a small kind, the first household is not always at the same place, or a rare case would be lost
    return _rank_in_kind(kind, mixed, even, _evenly(kind.max() + 1)[kind], counts)


def pick(shares: np.ndarray, kind: np.ndarray, places: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return the case of each household, and how far it is inside this case, from 0 to 1.

    ``shares`` has one line per kind and one column per case. The cases follow each other from 0 to 1.
    """
    upper = np.cumsum(shares, axis=1)
    upper[:, -1] = 1
    kinds, cases = shares.shape
    # One long line for all kinds: the first from 0 to 1, the second from 1 to 2, and so on
    line = (upper + np.arange(kinds)[:, None]).ravel()
    case = np.minimum(np.searchsorted(line, kind + places) - kind * cases, cases - 1)
    share = shares[kind, case]
    inside = (places - (upper[kind, case] - share)) / np.maximum(share, 1e-15)
    return case, np.clip(inside, 0, 1)


def without_lumps(amounts: np.ndarray, tried: np.ndarray, group: np.ndarray) -> np.ndarray:
    """Give the households of each group, in the same order, the amounts that the tables expect at their rank.

    ``tried`` has ``PLACES_TRIED`` columns: the amount of each household at other places of its kind. Each of
    the hundreds of kinds holds whole households, so by chance a few too many can be just above a threshold.
    All the places tried together have no such lumps.
    """
    every, ranked = tried.ravel(), np.empty(len(amounts))
    order = np.lexsort([every, np.repeat(group, PLACES_TRIED)])
    ranked[np.lexsort([amounts, group])] = every[order][PLACES_TRIED // 2 :: PLACES_TRIED]
    return ranked


def _evenly(count: int) -> np.ndarray:
    return np.clip((0.5 + _GOLDEN * np.arange(count)) % 1, 1e-12, 1 - 1e-12)


def _rank_in_kind(
    kind: np.ndarray,
    values: np.ndarray,
    ties: np.ndarray,
    first: np.ndarray | float = 0.5,
    counts: np.ndarray | None = None,
) -> np.ndarray:
    """Return the rank of each household in its kind by rising value, between 0 and 1.

    A household takes the room of its ``counts``, and ``first`` says where it is inside.
    """
    counts = np.ones(len(kind)) if counts is None else counts
    order = np.lexsort([ties, values, kind])
    totals = np.bincount(kind, counts)
    before = np.empty(len(kind))
    before[order] = np.cumsum(counts[order]) - counts[order]
    before -= (np.cumsum(totals) - totals)[kind]
    return np.asarray((before + first * counts) / totals[kind])


# --- 3. Amounts between published limits --------------------------------------------------------------


@dataclass(frozen=True)
class Curve:
    """The share of households under each amount, known at published limits.

    Between two limits, ``even`` spreads the households evenly. ``logistic`` draws straight lines between
    the logarithm of the amount and the logit of the share, as for a log-logistic distribution: it has no
    lowest and no highest amount, so it also goes under the first limit and above the last one.
    """

    amounts: np.ndarray
    shares: np.ndarray
    shape: Shape = "even"

    def share_under(self, amounts: np.ndarray) -> np.ndarray:
        """Return the share of the households under each amount."""
        if self.shape == "even":
            return np.clip(_follow(amounts, self.amounts, self.shares), 0, 1)
        inside = np.clip(amounts, 1e-9, 1e300)  # 0 and no limit have no logarithm
        logits = _follow(np.log(inside), np.log(self.amounts), _logit(self.shares))
        shares = 1 / (1 + np.exp(np.clip(-logits, -700, 700)))
        return np.asarray(np.where(amounts <= 0, 0.0, np.where(np.isinf(amounts), 1.0, shares)))

    def amount_at(self, shares: np.ndarray) -> np.ndarray:
        """Return the amount that this share of the households is under."""
        if self.shape == "even":
            return _follow(shares, self.shares, self.amounts)
        kept = np.clip(shares, _RAREST, 1 - _RAREST)
        return np.asarray(np.exp(_follow(_logit(kept), _logit(self.shares), np.log(self.amounts))))


def tail_with_mean(start: float, mean: float, above: np.ndarray, counts: np.ndarray) -> float:
    """Return the slope of the Pareto curve above ``start`` that gives this mean. ``above`` is from 0 to 1."""
    low, high = 1.0, 1e3
    for _ in range(60):
        slope = (low + high) / 2
        reached = np.average(pareto(start, slope, above), weights=counts)
        low, high = (slope, high) if reached > mean else (low, slope)
    return high


def pareto(start: float, slope: float, above: np.ndarray) -> np.ndarray:
    """Return the amount that this share of the households above ``start`` is under."""
    return np.asarray(start * np.maximum(1 - above, _RAREST) ** (-1 / slope))


def _logit(shares: np.ndarray) -> np.ndarray:
    return np.asarray(np.log(shares / (1 - shares)))


def _follow(at: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Read a line through these points. Its two ends go straight on."""
    piece = np.clip(np.searchsorted(x, at) - 1, 0, len(x) - 2)
    slope = np.divide(np.diff(y), np.diff(x), out=np.zeros(len(x) - 1), where=np.diff(x) > 0)
    return np.asarray(y[piece] + (at - x[piece]) * slope[piece])
