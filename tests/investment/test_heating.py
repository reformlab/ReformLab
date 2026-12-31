# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Houses on gas choose between four heating systems, with prices, aid and barriers."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pytest

from reformlab.interfaces.api import load_population
from reformlab.investment import Decision, InvestmentRun, load_decisions, read_decision, with_variant
from reformlab.investment.model import Model, Year
from reformlab.investment.reader import with_policy
from reformlab.investment.run import households_read
from reformlab.templates.current_law import current_law
from reformlab.text import Refusal

_REPO = Path(__file__).parents[2]
_OBSERVED = np.array([0.7314, 0.1868, 0.0623, 0.0195])  # gas again, heat pump, wood, electric
_TAX = (100 - 44.6) * 2.086 / 1000 * 1.2  # EUR per m³ of gas


@pytest.fixture(scope="module")
def heating() -> Decision:
    (decision,) = load_decisions(_REPO / "examples" / "populations" / "fr-households-2019")
    return decision


@pytest.fixture(scope="module")
def homes() -> pa.Table:
    folder = _REPO / "tests" / "fixtures" / "populations" / "made-up-homes"
    return load_population(folder / "data.csv").tables["default"]


def _chances(
    decision: Decision, homes: pa.Table, tax: float = 0.0, now: Decision | None = None
) -> np.ndarray:
    """Return the chance of each option for each house on gas, with a tax or with ``now`` for the costs."""
    model = Model((decision,), households_read(homes, [decision]))
    rows = model.start.where(decision.who.met(model.start))
    added = {"energy_natural_gas": np.full(homes.num_rows, tax)}
    asked = now or decision
    return model.chances(asked, asked.ways[0], rows, Year(2023, model.start, prices=added))


def _houses(homes: pa.Table) -> list[dict[str, Any]]:
    return [row for row in homes.to_pylist() if row["dwelling"] == "house" and row["heating"] == "gas"]


def _mean(chances: np.ndarray, homes: pa.Table) -> np.ndarray:
    return np.average(chances, axis=0, weights=[house["household_weight"] for house in _houses(homes)])


def _without(decision: Decision, *barriers: str) -> Decision:
    return with_variant(decision, {"set": dict.fromkeys(barriers, 0)})


def test_houses_together_choose_as_observed_whatever_the_barriers(heating: Decision, homes: pa.Table) -> None:
    nobody = _without(heating, "landlords", "aid_unknown")
    for decision in (heating, _without(heating, "aid_unknown"), nobody):
        for tax in (0.0, _TAX):
            chances = _chances(decision, homes, tax)
            assert chances.min() > 0
            np.testing.assert_allclose(chances.sum(axis=1), 1)
        np.testing.assert_allclose(_mean(_chances(decision, homes), homes), _OBSERVED, atol=1e-9)


@pytest.mark.parametrize("tenure", ["owner", "private tenant"])
@pytest.mark.parametrize("tax", [0.0, _TAX])
def test_the_choice_of_one_house_by_hand(heating: Decision, homes: pa.Table, tenure: str, tax: float) -> None:
    """Tenth 1, 2 persons in the North: very modest incomes, interest of 19 % over 17 years."""
    houses = _houses(homes)
    found = next(i for i, h in enumerate(houses) if (h["tenure"], h["persons"]) == (tenure, 2))
    house = houses[found]
    assert house["department"] == 59 and house["income"] < 22_320

    gas, heat = house["energy_natural_gas"], house["energy_natural_gas"] * 0.010366 * 0.84
    price_of_gas = 127.62 * 0.010366 + tax
    annuity = (1 - 1.19**-17) / 0.19
    prices = np.array([4792, 14992, 5988, 2242])
    aid = np.array([1400, 9360, 3870, 0])  # all below 90 % of the price
    bills = np.array(
        [gas * 0.84 / 1.06 * price_of_gas, heat / 3 * 236.45, heat / 0.8 * 113, heat * 236.45]
    ) * (tenure == "owner")

    model = Model((heating,), households_read(homes, [heating]))
    constants = model.constants["heating", "heating"]["all"]
    expected = np.zeros(4)
    for part, known in ((0.81, 1), (0.19, 0)):
        odds = np.exp(constants - 0.0964 * (prices - aid * known + annuity * bills) / 1000)
        expected += part * odds / odds.sum()
    np.testing.assert_allclose(_chances(heating, homes, tax)[found], expected, rtol=1e-9)


def test_the_state_pays_what_suppliers_leave_under_the_ceiling(heating: Decision, homes: pa.Table) -> None:
    """The guide: MaPrimeRénov' is cut when all aid goes above 40 % of the price, for higher incomes."""
    more = with_policy(heating, {"heat_pump_aid": {**_value(heating, "heat_pump_aid"), "higher": 5000}})
    rows = households_read(homes, [more])
    pump = more.options[1].aid
    amounts = np.round([pump["state"].read(rows), pump["energy_suppliers"].read(rows)], 1)
    classes, of_row = rows.values("aid_class")
    of_each_class = dict(zip(classes[of_row].tolist(), amounts.T.tolist(), strict=True))
    assert of_each_class == {
        "very modest": [5000, 4360],
        "modest": [4000, 4360],
        "intermediate": [3000, 2730],
        "higher": [round(0.4 * 14_992 - 2730, 1), 2730],
    }


def test_who_does_not_pay_the_bill_does_not_react_to_the_tax(heating: Decision, homes: pa.Table) -> None:
    change = _chances(heating, homes, _TAX) - _chances(heating, homes)
    rented = np.array([house["tenure"] != "owner" for house in _houses(homes)])
    np.testing.assert_allclose(change[rented], 0, atol=1e-12)
    assert (change[~rented, 0] < 0).all() and (change[~rented, 1] > 0).all()
    nobody = _without(heating, "landlords", "aid_unknown")
    alone = _mean(_chances(nobody, homes, _TAX) - _chances(nobody, homes), homes)
    assert alone[0] < _mean(change, homes)[0] < 0


def test_an_aid_that_is_not_known_changes_fewer_choices(heating: Decision, homes: pa.Table) -> None:
    aid = {name: amount + 3000 for name, amount in _value(heating, "heat_pump_aid").items()}
    ceiling = dict.fromkeys(aid, 100)
    gained = []
    for unknown in (0, 19, 54, 100):
        today = with_variant(heating, {"set": {"aid_unknown": unknown}})
        more = with_variant(today, {"set": {"heat_pump_aid": aid, "aid_ceiling": ceiling}})
        gained.append(_mean(_chances(today, homes, now=more) - _chances(today, homes), homes)[1])
    assert gained == sorted(gained, reverse=True)
    assert gained[0] > 0.03 and gained[3] == 0


def _value(decision: Decision, name: str) -> dict[str, float]:
    return dict(next(value["value"] for value in decision.values if value["name"] == name))


def test_a_house_that_took_an_option_burns_what_goes_with_it(heating: Decision, homes: pa.Table) -> None:
    """With 4.07 % of replacements in 2023: the gas of the houses in 2024, then no second gain in 2030."""
    years = range(2023, 2031)
    run = InvestmentRun((heating,), homes, (current_law(years, 100.0),), years)
    burnt = {year: run._choices(run._central, "law", year).energies for year in (2024, 2030)}
    at = [i for i, h in enumerate(homes.to_pylist()) if h["dwelling"] == "house" and h["heating"] == "gas"]
    before, weight = (homes[c].to_numpy()[at] for c in ("energy_natural_gas", "household_weight"))
    in_2024 = np.average(burnt[2024]["energy_natural_gas"][at], weights=weight * before)
    kept = np.average(_chances(heating, homes)[:, 0], weights=weight * before)
    assert in_2024 == pytest.approx(1 - 0.0407 * (1 - kept * 0.84 / 1.06), rel=1e-9)
    last = burnt[2030]["energy_natural_gas"]
    assert last[at].min() > (1 - 0.0407) ** 7
    # The others keep what they burn: once what they burnt, or 0 when they burnt none
    burns = homes["energy_natural_gas"].to_numpy() > 0
    assert (np.delete(last, at) == np.delete(burns, at)).all()


def test_houses_followed_as_one_choose_almost_as_if_alone(
    heating: Decision, homes: pa.Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Their bill is that of houses within 10 % of them, some of which weigh a thousand times more."""
    drawn, years = np.random.default_rng(1), range(2023, 2026)
    many = homes.take(np.tile(np.arange(homes.num_rows), 100))
    of_each = {
        "household_id": np.arange(many.num_rows),
        "household_weight": 10 ** drawn.uniform(0, 3, many.num_rows),
        "energy_natural_gas": many["energy_natural_gas"].to_numpy() * drawn.lognormal(0, 0.5, many.num_rows),
        "income": many["income"].to_numpy() * drawn.lognormal(0, 0.1, many.num_rows),
    }
    for name, amounts in of_each.items():
        many = many.set_column(many.column_names.index(name), name, pa.array(amounts))
    taxed = (current_law(years, 200.0),)

    def results() -> tuple[int, list[np.ndarray]]:
        run = InvestmentRun((replace(heating, variants=()),), many, taxed, years)
        rows = run.choices().filter((pc.field("option") == "gas") & (pc.field("year") == 2025))
        in_all, *by_tenth = rows["after"].to_pylist()
        burnt = run._choices(run._central, "policies", 2025).energies["energy_natural_gas"]
        return int(run._central[2025, 0].kind.max()), [np.array(one) for one in (in_all, by_tenth, burnt)]

    kinds, together = results()
    monkeypatch.setattr("reformlab.investment.run._about", lambda amounts: amounts)
    every_house, alone = results()
    assert kinds < 0.8 * every_house
    for found, exact, gap in zip(together, alone, (1e-5, 1e-4, 2e-3), strict=True):
        np.testing.assert_allclose(found, exact, rtol=gap)


def _free_electricity(data: dict[str, Any]) -> None:
    del data["prices"]["energy_electricity"]


def _no_ceiling_for_five(data: dict[str, Any]) -> None:
    del next(v for v in data["values"] if v["name"] == "very_modest_ceiling")["value"]["5"]


def _other_barrier(data: dict[str, Any]) -> None:
    data["barriers"][0]["ignores"] = "price"


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (_free_electricity, "give the price of each one"),
        (_no_ceiling_for_five, "No number is given for persons = 5"),
        (_other_barrier, "bills and aid"),
    ],
)
def test_what_is_missing_is_refused(
    heating: Decision, homes: pa.Table, change: Callable[[dict[str, Any]], None], why: str
) -> None:
    data = json.loads(json.dumps(heating.written))
    change(data)
    with pytest.raises((Refusal, ValueError), match=why):
        _chances(read_decision(data), homes)
