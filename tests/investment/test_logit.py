# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The logit for each buyer and several options, on made-up buyers."""

from __future__ import annotations

import numpy as np
import pytest

from reformlab.investment.logit import calibrate, draw, log_odds, move_share, shares

_NEVER = -np.inf


@pytest.fixture(scope="module")
def values() -> np.ndarray:
    """Value of keeping, petrol, electric and heat pump for 500 buyers with their own costs."""
    return -0.12 * np.random.default_rng(1).uniform(0, 20, (500, 4))


def test_shares_are_those_of_the_formula() -> None:
    result = shares(np.array([[0.0, np.log(2), np.log(5)], [1000.0, 1000.0, _NEVER]]))
    np.testing.assert_allclose(result, [[1 / 8, 2 / 8, 5 / 8], [1 / 2, 1 / 2, 0]])


def test_with_two_options_it_is_the_model_of_the_runs() -> None:
    share, change = 0.2079, -0.4
    result = shares(np.array([[0.0, log_odds(share) + change]]))[0, 1]
    assert result == pytest.approx(move_share(np.array([share]), np.array([change]))[0], abs=1e-12)


def test_the_constants_give_back_the_observed_shares(values: np.ndarray) -> None:
    observed, weights = np.array([0.60, 0.15, 0.05, 0.20]), np.linspace(1, 3, len(values))
    constants = calibrate(values, weights, observed)
    chosen = np.average(shares(values + constants), axis=0, weights=weights)
    np.testing.assert_allclose(chosen, observed, atol=1e-9)
    assert constants[0] == 0


def test_shares_that_buyers_cannot_reach_are_refused(values: np.ndarray) -> None:
    observed, weights = np.array([0.25, 0.25, 0.25, 0.25]), np.ones(len(values))
    for able in (0, 50):  # no one, then one buyer in ten, can take the last option
        limited = values.copy()
        limited[able:, 3] = _NEVER
        with pytest.raises(ValueError, match="can enough buyers take each option"):
            calibrate(limited, weights, observed)
    with pytest.raises(ValueError, match="add up to 1"):
        calibrate(values, weights, observed / 2)


def test_draws_follow_the_probabilities_and_their_seed() -> None:
    probabilities = np.tile([0.60, 0.15, 0.0, 0.25], (100_000, 1))
    drawn = draw(probabilities, seed=7)
    np.testing.assert_allclose(np.bincount(drawn, minlength=4) / len(drawn), probabilities[0], atol=0.006)
    assert not (drawn == 2).any()
    assert (drawn == draw(probabilities, seed=7)).all()
    assert (drawn != draw(probabilities, seed=8)).any()
