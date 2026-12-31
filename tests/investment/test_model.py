# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The logit model for several options, on made-up households."""

from __future__ import annotations

import numpy as np
import pytest

from reformlab.investment.model import calibrate, present_value, shares

_NEVER = -np.inf


@pytest.fixture(scope="module")
def values() -> np.ndarray:
    """Value of keeping, petrol, electric and heat pump for 500 households with their own costs."""
    return -0.12 * np.random.default_rng(1).uniform(0, 20, (500, 4))


def test_shares_are_those_of_the_formula() -> None:
    result = shares(np.array([[0.0, np.log(2), np.log(5)], [1000.0, 1000.0, _NEVER]]))
    np.testing.assert_allclose(result, [[1 / 8, 2 / 8, 5 / 8], [1 / 2, 1 / 2, 0]])


def test_the_constant_is_read_on_the_observed_share_and_the_sensitivity_is_not() -> None:
    share, cost_today, more = 0.2079, 5.0, 1.0
    after = []
    for sensitivity in (-0.05, -0.5):
        today = np.array([[0.0, sensitivity * cost_today]])  # electric, then petrol
        constants = calibrate(today, np.ones(1), np.array([share, 1 - share]))
        assert shares(today + constants)[0, 0] == pytest.approx(share)  # whatever the sensitivity
        after.append(shares(today + constants + [0, sensitivity * more])[0, 0])
    assert after == pytest.approx([0.2163, 0.3020], abs=5e-5)


def test_the_constants_give_back_the_observed_shares(values: np.ndarray) -> None:
    observed, weights = np.array([0.60, 0.15, 0.0, 0.25]), np.linspace(1, 3, len(values))
    constants = calibrate(values, weights, observed)
    chosen = np.average(shares(values + constants), axis=0, weights=weights)
    np.testing.assert_allclose(chosen, observed, atol=1e-9)
    assert constants[0] == 0


def test_shares_that_households_cannot_reach_are_refused(values: np.ndarray) -> None:
    observed, weights = np.array([0.25, 0.25, 0.25, 0.25]), np.ones(len(values))
    for able in (0, 50):  # no one, then one household in ten, can take the last option
        limited = values.copy()
        limited[able:, 3] = _NEVER
        with pytest.raises(ValueError, match="can enough households take each option"):
            calibrate(limited, weights, observed)
    with pytest.raises(ValueError, match="add up to 100%"):
        calibrate(values, weights, observed / 2)


def test_a_bill_of_every_year_is_worth_less_than_its_sum() -> None:
    worth = present_value(np.array([0.0, 0.06]), np.array([15.0, 15.0]))
    assert worth == pytest.approx([15, sum(1.06**-year for year in range(1, 16))])
