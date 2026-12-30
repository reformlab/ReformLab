# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The logit model of a choice: what share of buyers takes an option, and how a cost moves it.

A buyer gives each option a value: a constant, which stands for all that is not a cost, plus the
cost times a sensitivity (negative: dearer is less chosen). The share of an option among buyers
is then ``exp(value) / sum of exp(values)``.

With two options, this says that ``log(share / (1 - share))``, the log-odds, is the constant plus
the sensitivity times the difference of cost. Two things follow, and the whole model uses them:

- the constant is read on the share observed today, whatever the sensitivity;
- a new cost moves the log-odds by the sensitivity times that cost, starting from this share.

So an observed share calibrates the constant and says nothing on the sensitivity, which has to
come from a study of how buyers react.

``log_odds`` and ``move_share`` are these two operations, for groups of buyers and two options.
``shares``, ``calibrate`` and ``draw`` are the same model for each buyer and any number of
options, for a population of real households. The runs of today do not use them yet.
"""

from __future__ import annotations

import numpy as np


def log_odds(share: float) -> float:
    """Return the constant that gives this share when nothing else changes."""
    share = min(max(share, 1e-12), 1 - 1e-12)
    return float(np.log(share / (1 - share)))


def move_share(shares: np.ndarray, change: float | np.ndarray) -> np.ndarray:
    """Move shares by a change of their log-odds: they stay between 0 and 1."""
    odds = shares * np.exp(np.clip(change, -500, 500))  # beyond, the exponential overflows
    return np.asarray(odds / (1 - shares + odds))


def shares(values: np.ndarray) -> np.ndarray:
    """Return the probability of each option (columns) for each buyer (rows).

    An option that a buyer cannot take has a value of minus infinity.
    """
    odds = np.exp(values - values.max(axis=1, keepdims=True))  # the highest is 1: no overflow
    return np.asarray(odds / odds.sum(axis=1, keepdims=True))


def calibrate(values: np.ndarray, weights: np.ndarray, observed: np.ndarray) -> np.ndarray:
    """Return the constant of each option for which all buyers together choose as observed.

    To calibrate on what buyers owned before, call it for each group of them.

    Args:
        values: Value of each option (columns) for each buyer (rows), without the constants.
        weights: Number of households each buyer stands for.
        observed: Share of each option among all purchases, above 0 and adding up to 1.

    Raises:
        ValueError: If no constants give these shares, for example because too few buyers
            can take an option.
    """
    if (observed <= 0).any() or not np.isclose(observed.sum(), 1):
        raise ValueError("the observed shares must be above 0 and add up to 1")
    constants: np.ndarray = np.zeros(len(observed))
    for _ in range(1_000):
        chosen = np.average(shares(values + constants), axis=0, weights=weights)
        if not chosen.all():
            break
        gap = np.log(observed / chosen)
        if np.abs(gap).max() < 1e-10:
            return np.asarray(constants - constants[0])  # only differences between options count
        constants += gap
    raise ValueError("no constants give the observed shares: can enough buyers take each option?")


def draw(probabilities: np.ndarray, seed: int) -> np.ndarray:
    """Draw one option for each buyer. The same seed gives the same choices."""
    reached = np.cumsum(probabilities, axis=1)
    draws = np.random.default_rng(seed).random((len(probabilities), 1)) * reached[:, -1:]
    return np.asarray((draws < reached).argmax(axis=1))
