# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The aid to buy an electric car, on the French households of ``fr-types-2019``: who gets it, who pays it."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from reformlab.investment import Decision, InvestmentRun, load_decisions
from reformlab.templates.current_law import current_law
from reformlab.templates.schema import CarbonTaxParameters

_FOLDER = Path(__file__).parents[2] / "data" / "populations" / "fr-types-2019"
_UNDER, _ABOVE = "under_ceiling", "above_ceiling"
_CEILING = 16_880  # EUR by tax part, of the incomes of 2024: order of 5 November 2026
_OLD_CEILING = 16_300  # that of the State bonus from December 2024, read as the same rank of incomes in 2023
# SDES, cars bought by households in 2022, https://www.statistiques.developpement-durable.gouv.fr/media/7186
_NEW_CARS_OF_2022 = 733_859


@pytest.fixture(scope="module")
def car() -> Decision:
    return next(one for one in load_decisions(_FOLDER) if one.id == "car")


@pytest.fixture(scope="module")
def households() -> pa.Table:
    return pq.read_table(_FOLDER / "data.parquet")


def _value(car: Decision, name: str) -> Any:
    return next(value["value"] for value in car.values if value["name"] == name)


def _run(car: Decision, households: pa.Table, changes: Mapping[str, Any]) -> InvestmentRun:
    return InvestmentRun((car,), households, (current_law((2026,)),), (2026,), changes={"car": changes})


def _electric(run: InvestmentRun, by: str | None = None) -> dict[Any, dict[str, Any]]:
    """Return the row of each group: a value of a column, or each tenth and 0 for all households."""
    rows = (run.choices(by) if by else run.choices()).to_pylist()
    return {row["group"]: row for row in rows if (row["way"], row["option"]) == ("new", "electric")}


def test_the_aid_of_today_is_that_of_energy_suppliers(car: Decision) -> None:
    """49.1 MWh cumac, 9 times, at 13 or 8 EUR: the amounts written for the user."""
    given = _value(car, "certificates") * _value(car, "certificate_multiplier")
    prices = _value(car, "certificate_price")
    assert {name: round(given * price) for name, price in prices.items()} == {_UNDER: 5745, _ABOVE: 3535}
    assert _value(car, "aid_ceiling") == _CEILING
    assert set(_value(car, "state_aid").values()) == {0}


def test_households_buy_as_many_new_cars_as_published(car: Decision, households: pa.Table) -> None:
    bought = _electric(_run(car, households, {"aid_ceiling": _CEILING + 1}))[0]
    assert bought["weight"] == pytest.approx(_NEW_CARS_OF_2022, rel=0.05)
    assert bought["before"] == pytest.approx(0.3365, abs=0.002)


def test_a_higher_ceiling_gives_more_electric_cars_to_those_between_the_two(
    car: Decision, households: pa.Table
) -> None:
    """Nothing moves for the others, and nobody buys less."""
    run = _run(car, households, {"aid_ceiling": 19_600})
    electric = _electric(run)
    income = households["tax_income_per_part"].to_numpy() * _value(car, "income_ratio")
    weight, tenth = households["household_weight"].to_numpy(), households["income_decile"].to_numpy()
    between = (income > _CEILING) & (income <= 19_600)
    for group in range(1, 11):
        here = tenth == group
        concerned = weight[here & between].sum() / weight[here].sum()
        effect = electric[group]["effect"]
        if concerned < 0.0005:
            assert effect == pytest.approx(0, abs=1e-4)
        else:
            # 2,210 EUR more: what one household gains is the same in a tenth, up to its dwelling and energy
            assert 0 < effect / concerned < 0.10


def test_a_flat_is_a_barrier_that_a_policy_can_remove(car: Decision, households: pa.Table) -> None:
    electric = _electric(_run(car, households, {"flat_effect": {"flat": 0, "house": 0}}), "dwelling")
    assert electric["house"]["effect"] == pytest.approx(0, abs=1e-9)
    odds = [electric["flat"][when] / (1 - electric["flat"][when]) for when in ("before", "after")]
    assert np.log(odds[1] / odds[0]) == pytest.approx(0.43, abs=0.02)


def test_the_price_shown_is_the_one_paid(car: Decision, households: pa.Table) -> None:
    """What a flat adds to the difficulty weighs on the choice as a cost, but nobody pays it."""
    electric = next(offer for offer in _run(car, households, {}).offers() if offer.option.id == "electric")
    assert electric.today and electric.today.price == pytest.approx(_value(car, "electric_car_price"))


def test_the_income_of_the_population_is_brought_to_the_year_of_the_ceiling(car: Decision) -> None:
    assert _value(car, "income_ratio") == pytest.approx(_CEILING / _OLD_CEILING, abs=0.001)


def _paid(run: InvestmentRun, payer: str) -> dict[str, Any]:
    """Return what one payer adds in 2026, for the car."""
    rows = run.entry["value"]["aid"]
    return next(row for row in rows if (row["decision"], row["paid_by"]) == ("car", payer))


def test_the_state_pays_its_aid_and_energy_suppliers_theirs(car: Decision, households: pa.Table) -> None:
    """3,000 EUR of the State for everyone: it pays that, and suppliers pay for the cars it adds."""
    run = _run(car, households, {"state_aid": {_UNDER: 3000, _ABOVE: 3000}})
    everyone = _electric(run)[0]
    aided = everyone["weight"] * _value(car, "aided_cars") / 100
    state, suppliers = _paid(run, "state"), _paid(run, "energy_suppliers")

    assert state["cost"][0] == pytest.approx(aided * everyone["after"] * 3000, rel=1e-6)
    assert state["windfall"][0] == pytest.approx(aided * everyone["before"] * 3000, rel=1e-6)
    more = aided * everyone["effect"]
    assert more * 3535 < suppliers["cost"][0] < more * 5745
    assert suppliers["windfall"][0] == 0


def test_what_energy_suppliers_pay_is_not_public_money(car: Decision, households: pa.Table) -> None:
    run = _run(car, households, {"certificate_price": {_UNDER: 0, _ABOVE: 0}})
    assert _paid(run, "state")["cost"] == [0, 0, 0]
    lost, _, _ = _paid(run, "energy_suppliers")["cost"]
    assert -1000e6 < lost < -600e6


def test_households_that_burn_about_the_same_are_followed_as_one(
    car: Decision, households: pa.Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Eight times fewer for the whole table, which else fills the memory. The results are the same."""
    years = range(2026, 2031)
    tax = CarbonTaxParameters(dict.fromkeys(years, 200.0), covered_categories=("transport_fuel",))
    some = households.take(np.arange(0, households.num_rows, 40))
    aid = {"car": {"state_aid": {_UNDER: 3000, _ABOVE: 0}}}

    def results() -> tuple[int, list[float], np.ndarray]:
        run = InvestmentRun((replace(car, variants=()),), some, (tax,), years, changes=aid)
        burnt = run._choices(run._central, "policies", 2030).energies["energy_transport_diesel"]
        state = _paid(run, "state")
        kinds = run._central[2030, 0].kind.max() + 1
        return kinds, [state[name][0] for name in ("cost", "windfall", "more")], burnt

    kinds, paid, burnt = results()
    monkeypatch.setattr("reformlab.investment.run._about", lambda amounts: amounts)
    each, exact, burnt_exactly = results()
    assert kinds < each
    assert paid == pytest.approx(exact, rel=1e-4)
    diesel = some["household_weight"].to_numpy() * some["energy_transport_diesel"].to_numpy()
    assert diesel @ burnt == pytest.approx(diesel @ burnt_exactly, rel=1e-6)
    assert burnt == pytest.approx(burnt_exactly, abs=1e-3)
