# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Cars and heating systems bought over the years, on the values of ``fr-deciles-2017``."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pytest

from reformlab.interfaces.api import load_population
from reformlab.investment import (
    Calibration,
    InvestmentRun,
    load_calibration,
    recorded_investment,
    recorded_run,
)
from reformlab.investment.calibration import ROLES
from reformlab.investment.logit import log_odds, move_share
from reformlab.investment.purchases import Shares, all_households, equipment
from reformlab.templates.carbon_tax.current_law import current_law

_FOLDER = Path(__file__).parents[2] / "data" / "populations" / "fr-deciles-2017"
_YEARS = range(2026, 2036)


@pytest.fixture(scope="module")
def calibration() -> Calibration:
    return load_calibration(_FOLDER / "investment.json")


@pytest.fixture(scope="module")
def population() -> pa.Table:
    return load_population(_FOLDER / "data.csv").tables["default"]


def _with_values(calibration: Calibration, **values: Any) -> Calibration:
    return calibration.with_variant({"set": values})


def _run(calibration: Calibration, population: pa.Table, rate: float, years: range = _YEARS) -> InvestmentRun:
    return InvestmentRun(calibration, population, (current_law(years, rate),), years)


def _electric(calibration: Calibration, shares: Shares) -> float:
    return 100 * all_households(calibration, shares)["electric_cars"]


def test_the_constant_is_read_on_the_observed_share_and_the_sensitivity_is_not() -> None:
    """The two formulas of ``logit`` against the textbook one: share = exp(value) / sum of exp(values)."""
    share, cost_today, more = 0.2079, 5.0, 1.0
    after = []
    for sensitivity in (-0.05, -0.5):
        constant = log_odds(share) + sensitivity * cost_today
        electric, other = np.exp(constant), np.exp(sensitivity * cost_today)
        assert electric / (electric + other) == pytest.approx(share)  # whatever the sensitivity
        other = np.exp(sensitivity * (cost_today + more))
        after.append(electric / (electric + other))
        assert move_share(np.array([share]), -sensitivity * more) == pytest.approx(after[-1])
    assert after == pytest.approx([0.2163, 0.3020], abs=5e-5)


def test_every_value_says_what_it_is_and_where_it_comes_from(calibration: Calibration) -> None:
    for entry in calibration.parameters:
        assert entry["label"].strip() and entry["unit"].strip()
        assert entry["role"] in ROLES
        assert "http" in entry["source"] or entry["name"] in {
            "diesel_per_100_km",
            "fuel_cost_weight",
            "car_interest_rate",
            "car_years",
            "heating_years",
            "vat",
        }
    for name in ("car_sensitivity", "heating_sensitivity", "new_electric_share_2035", "gas_homes_change"):
        low, high = calibration.tested_range(name) or (0, 0)
        value = next(entry["value"] for entry in calibration.parameters if entry["name"] == name)
        assert low <= np.min(value) and np.max(value) <= high and low < high
    assert calibration.tested_range("vat") is None


def test_the_choices_of_2023_foretell_the_electric_cars_of_2026(calibration: Calibration) -> None:
    """Published in 2026: 2.758 % of cars, 2.87 % once put on the basis of the tenths."""
    known = _with_values(
        calibration,
        new_electric_share={"2022": 18.30, "2023": 22.23},
        used_electric_share={"2022": 1.21, "2023": 1.48},
        new_electric_share_2035=22.23,
    )
    assert _electric(known, equipment(known, 2026)[2026]) == pytest.approx(2.87, abs=0.1)


def test_the_response_agrees_with_the_study_of_the_2022_bonus(calibration: Calibration) -> None:
    """IPP, June 2026, table 4.1: without the bonus, 75.7 thousand electric cars instead of 93.4.

    The bonus cost 502 million euros, so 5,375 euros for each electric car.
    """
    new = calibration.by_tenth("new_cars_2022")
    electric = calibration.by_tenth("new_electric_cars_2022")
    bonus = 502e6 / 93.4e3
    without = move_share(electric / new, calibration.by_tenth("car_sensitivity") * bonus / 1000)
    assert (new * without).sum() / electric.sum() == pytest.approx(75.7 / 93.4, abs=0.02)


def test_the_choices_follow_the_tax(calibration: Calibration, population: pa.Table) -> None:
    electric, gas = [], []
    for rate in (0.0, 44.6, 100.0, 250.0, 1e7):
        policies, _ = _run(calibration, population, rate).equipment()
        last = all_households(calibration, policies[2035])
        electric.append(last["electric_cars"])
        gas.append(last["gas_homes"])
        for shares in policies.values():
            for values in (shares.electric_cars, shares.gas_homes, shares.oil_homes):
                assert np.isfinite(values).all() and (values >= 0).all() and (values <= 1).all()
    assert electric == sorted(electric) and len(set(electric)) == 5
    assert gas == sorted(gas, reverse=True) and len(set(gas)) == 5


def test_a_tax_changes_nothing_before_it_starts(calibration: Calibration, population: pa.Table) -> None:
    policies, law = _run(calibration, population, 200.0).equipment()
    for year in range(2023, 2027):
        np.testing.assert_array_equal(policies[year].electric_cars, law[year].electric_cars)
        np.testing.assert_array_equal(policies[year].gas_homes, law[year].gas_homes)
    assert (policies[2027].electric_cars > law[2027].electric_cars).all()


def test_the_response_of_one_tenth_by_hand(calibration: Calibration, population: pa.Table) -> None:
    """First tenth, 100 EUR/t from 2026: the electric cars it buys that year, on the road in 2027."""
    policies, law = _run(calibration, population, 100.0).equipment()

    tonnes = 97.14 * (5.47 * 2.32 + 0.62 * 2.62) / 1000
    annuity = (1 - 1.06**-15) / 0.06
    shift = 0.045 * (100 - 44.6) * tonnes * 1.2 * annuity * 0.91 / 1000

    def odds(share: float) -> float:
        return share / (1 - share)

    without = odds(2818 / 18081) * odds(0.2079) / odds(0.1830)
    bought = [o / (1 + o) for o in (without, without * np.exp(shift))]
    expected = (bought[1] - bought[0]) * 18081 / 1736710
    assert policies[2027].electric_cars[0] - law[2027].electric_cars[0] == pytest.approx(expected, rel=1e-6)


def test_households_of_a_tenth_share_its_equipment(calibration: Calibration, population: pa.Table) -> None:
    """Splitting each average household in two changes neither the purchases nor the tax."""
    halves = pa.concat_tables([population, population])
    weight = halves.schema.get_field_index("household_weight")
    half = pa.array(np.asarray(halves.column("household_weight"), dtype=float) / 2)
    halves = halves.set_column(weight, "household_weight", half)
    halves = halves.set_column(0, "household_id", pa.array(range(20)))

    one, two = (_run(calibration, table, 100.0) for table in (population, halves))
    np.testing.assert_allclose(one.equipment()[0][2035].gas_homes, two.equipment()[0][2035].gas_homes)
    law = [current_law(_YEARS)]
    revenues = [run.sensitivity((), law)[2035][0].revenue for run in (one, two)]
    assert revenues[0] == pytest.approx(revenues[1])


def test_a_run_is_rebuilt_from_its_manifest(calibration: Calibration, population: pa.Table) -> None:
    run = _run(calibration, population, 100.0)
    recorded = recorded_investment([run.entry()])
    assert recorded is not None
    again = recorded_run(recorded, population, run.policies, run.years)
    assert again.entry() == run.entry()
    assert recorded_investment([]) is None


def _no_source(data: dict[str, Any]) -> None:
    data["parameters"][0]["source"] = " "


def _unknown(data: dict[str, Any]) -> None:
    data["variants"][0]["set"] = {"car_colour": 1}


def _no_role(data: dict[str, Any]) -> None:
    data["parameters"][0]["role"] = "other"


def _missing(data: dict[str, Any]) -> None:
    del data["first_year"]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (_no_source, "no source"),
        (_unknown, "car_colour"),
        (_no_role, "unknown role"),
        (_missing, "first_year"),
    ],
)
def test_a_file_that_misses_something_is_refused(
    calibration: Calibration, change: Callable[[dict[str, Any]], None], reason: str
) -> None:
    data = calibration.to_dict()
    change(data)
    with pytest.raises(ValueError, match=reason):
        Calibration.from_dict(data)


def test_what_the_data_do_not_cover_is_refused(calibration: Calibration, population: pa.Table) -> None:
    with pytest.raises(ValueError, match="2023"):
        _run(calibration, population, 100.0, range(2022, 2027))
    with pytest.raises(ValueError, match="energy_natural_gas"):
        _run(calibration, population.drop_columns(["energy_natural_gas"]), 100.0)
    with pytest.raises(ValueError, match="no household in some tenths"):
        _run(calibration, population.slice(0, 1), 100.0).equipment()


def test_a_file_that_is_not_json_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "investment.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="cannot be read"):
        load_calibration(path)
