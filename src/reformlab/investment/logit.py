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
