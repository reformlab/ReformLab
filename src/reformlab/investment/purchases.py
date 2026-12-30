# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What households own each year: some replace their car or heating system, and choose a new one.

Each year, each tenth of households replaces a documented part of its cars and of its gas
heating. The logit model says which part of these purchases is electric, or leaves gas. What was
not replaced stays. The taxed energy of a population then follows what still burns fuel.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from reformlab.data.emission_factors import HOUSEHOLD_FUEL_FACTORS
from reformlab.investment.calibration import TENTHS, Calibration
from reformlab.investment.logit import log_odds, move_share
from reformlab.templates.carbon_tax.compute import ENERGY_COLUMN_TO_FACTOR

TARGET_YEAR = 2035
PETROL, DIESEL = "energy_transport_fuel", "energy_transport_diesel"
GAS, OIL = "energy_natural_gas", "energy_heating_fuel"
_TONNES_PER_UNIT = {
    column: next(kg for category, kg, _, _ in HOUSEHOLD_FUEL_FACTORS if category == factor) / 1000
    for column, factor in ENERGY_COLUMN_TO_FACTOR.items()
}

# What each energy column is multiplied by, for each row of a population
Scale = Mapping[str, np.ndarray]


@dataclass(frozen=True)
class Shares:
    """Equipment of each tenth on 1 January of a year, as shares between 0 and 1."""

    electric_cars: np.ndarray
    gas_homes: np.ndarray
    oil_homes: np.ndarray


def equipment(
    calibration: Calibration,
    last_year: int,
    added_rates: Mapping[int, Scale] | None = None,
    gas_per_household: np.ndarray | None = None,
) -> dict[int, Shares]:
    """Return the equipment of each tenth, for each year from ``first_year``.

    Args:
        last_year: Last year returned.
        added_rates: For each year with a tax other than the one in force, what a tonne of
            CO2 costs more, in EUR, by energy column and tenth. None: the law of today.
        gas_per_household: Gas burnt by the average household of each tenth in the base
            year, in m3. Needed with ``added_rates``.
    """
    added = added_rates or {}
    cars = _cars(calibration, last_year, added)
    gas = _gas_homes(calibration, last_year, added, gas_per_household)
    oil = _go_on(calibration.by_year("oil_homes"), calibration.number("oil_homes_change"), last_year)
    return {
        year: Shares(cars[year], gas[year], np.full(TENTHS, oil[year]))
        for year in range(calibration.first_year, last_year + 1)
    }


def _cars(calibration: Calibration, last_year: int, added: Mapping[int, Scale]) -> dict[int, np.ndarray]:
    """Share of electric cars: some cars are replaced each year, by new or used ones.

    The logit model has one constant for each tenth, read on its purchases of 2022, and one for
    each year, the same for every tenth: the change of the national share since 2022. Tenths are
    not made to add up to the national share. They leave out buyers whose standard of living is
    unknown, who buy fewer electric cars (15 % of the used cars bought in 2022).
    """
    owned = calibration.by_tenth("cars_2023")
    new, used = calibration.by_tenth("new_cars_2022"), calibration.by_tenth("used_cars_2022")
    new_2022 = calibration.by_tenth("new_electric_cars_2022") / new
    used_2022 = calibration.by_tenth("used_electric_cars_2022") / used
    new_rate, used_rate = new / owned, used / owned
    new_share = calibration.by_year("new_electric_share")
    used_share = calibration.by_year("used_electric_share")
    observed = max(new_share)
    target = calibration.number("new_electric_share_2035") / 100

    def path(end: int, added: Mapping[int, Scale], used_per_owned: float) -> dict[int, np.ndarray]:
        share = calibration.by_tenth("electric_cars_2023") / owned
        shares = {calibration.first_year: share}
        for year in range(calibration.first_year, end):
            if year <= observed:
                new_now, used_now = new_share[year], used_share[year]
            else:
                done = min(1.0, (year - observed) / (TARGET_YEAR - observed))
                new_now = new_share[observed] + (target - new_share[observed]) * done
                used_now = min(1.0, used_per_owned * float(np.average(share, weights=owned)))
            bought_new = move_share(new_2022, log_odds(new_now) - log_odds(new_share[2022]))
            bought_used = move_share(used_2022, log_odds(used_now) - log_odds(used_share[2022]))
            if year in added:
                bought_new = move_share(bought_new, _car_response(calibration, added[year]))
            share = share * (1 - new_rate - used_rate) + new_rate * bought_new + used_rate * bought_used
            shares[year + 1] = share
        return shares

    # Used cars come from the cars on the road: their electric share follows it.
    fleet = float(np.average(path(observed, {}, 0.0)[observed], weights=owned))
    return path(last_year, added, used_share[observed] / fleet)


def _car_response(calibration: Calibration, added: Scale) -> np.ndarray:
    """Change of the log-odds of buying electric, for the tax a car that burns fuel pays."""
    tonnes_per_100_km = {
        PETROL: calibration.number("petrol_per_100_km") * _TONNES_PER_UNIT[PETROL],
        DIESEL: calibration.number("diesel_per_100_km") * _TONNES_PER_UNIT[DIESEL],
    }
    per_100_km = sum((added[c] * t for c, t in tonnes_per_100_km.items()), start=np.zeros(TENTHS))
    a_year = calibration.by_tenth("km_per_car") / 100 * per_100_km
    years = _present_value(calibration.by_tenth("car_interest_rate"), calibration.number("car_years"))
    cost = a_year * (1 + calibration.number("vat") / 100) * years * calibration.number("fuel_cost_weight")
    return np.asarray(-calibration.by_tenth("car_sensitivity") * cost / 1000)


def _gas_homes(
    calibration: Calibration, last_year: int, added: Mapping[int, Scale], gas_per_household: np.ndarray | None
) -> dict[int, np.ndarray]:
    """Share of homes heated with gas: some owners replace their system, and may leave gas."""
    observed = calibration.by_year("gas_homes")
    today = _go_on(observed, calibration.number("gas_homes_change"), last_year)
    kept_today = calibration.number("gas_kept") / 100
    replaced = calibration.number("gas_replaced") / 100
    still = np.ones(TENTHS)
    shares = {}
    for year in range(calibration.first_year, last_year + 1):
        shares[year] = today[year] * still
        if year in added:
            if gas_per_household is None:
                raise ValueError("the gas burnt by each tenth is needed to simulate its choices")
            # Only homes heated with gas burn it, about the same share of each tenth
            tonnes = gas_per_household / observed[calibration.base_year] * _TONNES_PER_UNIT[GAS]
            interest = calibration.by_tenth("heating_interest_rate")
            years = _present_value(interest, calibration.number("heating_years"))
            cost = added[year][GAS] * tonnes * (1 + calibration.number("vat") / 100) * years
            response = calibration.by_tenth("heating_sensitivity") * cost / 1000
            kept = move_share(np.full(TENTHS, kept_today), response)
            still = still * (1 - replaced * (kept_today - kept))
    return shares


def scale(calibration: Calibration, shares: Shares, tenths: np.ndarray) -> Scale:
    """Return what the energy of each row is multiplied by, for the equipment of its tenth."""
    electric_then = calibration.number("electric_cars_2017") / 100
    cars = ((1 - shares.electric_cars) / (1 - electric_then))[tenths - 1]
    gas = (shares.gas_homes / calibration.by_year("gas_homes")[calibration.base_year])[tenths - 1]
    oil = (shares.oil_homes / calibration.by_year("oil_homes")[calibration.base_year])[tenths - 1]
    return {PETROL: cars, DIESEL: cars, GAS: gas, OIL: oil}


def all_households(calibration: Calibration, shares: Shares) -> dict[str, float]:
    """Return the shares for all households together. Tenths have as many homes each."""
    return {
        "electric_cars": float(np.average(shares.electric_cars, weights=calibration.by_tenth("cars_2023"))),
        "gas_homes": float(shares.gas_homes.mean()),
        "oil_homes": float(shares.oil_homes.mean()),
    }


def _present_value(interest: np.ndarray, years: float) -> np.ndarray:
    """Return what one euro a year for some years is worth on the day of the purchase."""
    rate = interest / 100
    return np.asarray((1 - (1 + rate) ** -years) / rate)


def _go_on(observed: Mapping[int, float], change: float, last_year: int) -> dict[int, float]:
    """Continue a yearly series by the same change in % each year."""
    last = max(observed)
    after = {y: observed[last] * (1 + change / 100) ** (y - last) for y in range(last + 1, last_year + 1)}
    return {**observed, **after}
