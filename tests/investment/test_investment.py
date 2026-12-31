# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Cars and heating systems bought over the years, on the values of ``fr-deciles-2017``."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pytest

from reformlab.interfaces.api import load_population
from reformlab.investment import (
    ROLES,
    Decision,
    InvestmentRun,
    load_decisions,
    read_decision,
    recorded_investment,
    recorded_run,
    values_of,
    with_variant,
)
from reformlab.investment.model import calibrate, shares
from reformlab.templates.current_law import current_law
from reformlab.templates.schema import CarbonTaxParameters
from reformlab.text import Refusal

_FOLDER = Path(__file__).parents[2] / "data" / "populations" / "fr-deciles-2017"
_YEARS = range(2026, 2036)


@pytest.fixture(scope="module")
def decisions() -> tuple[Decision, ...]:
    return load_decisions(_FOLDER)


@pytest.fixture(scope="module")
def population() -> pa.Table:
    return load_population(_FOLDER / "data.csv").tables["default"]


def _run(
    decisions: tuple[Decision, ...], population: pa.Table, rate: float, years: range = _YEARS
) -> InvestmentRun:
    return InvestmentRun(decisions, population, (current_law(years, rate),), years)


def _by_tenth(run: InvestmentRun, year: int, name: str) -> tuple[np.ndarray, np.ndarray]:
    """Return a share under the policies, then under the law."""
    shown = run.equipment()[str(year)][name]
    return np.array(shown["policies_by_tenth"]), np.array(shown["current_law_by_tenth"])


def _figures(value: Any, where: str = "") -> Iterator[tuple[str, float]]:
    if isinstance(value, float):
        yield where, value
        return
    for key, inside in value.items() if isinstance(value, dict) else enumerate(value):
        yield from _figures(inside, f"{where}/{key}")


def _replaced_as_before(heating: Decision) -> Decision:
    """Take the 4.07 % of systems replaced in a year on the homes still on gas at the end of the year.

    So did the first version. It is now taken on the homes on gas when the year starts.
    """
    central = {entry["name"]: entry["value"] for entry in heating.values}

    def at_the_start(changed: dict[str, float]) -> float:
        replaced, kept = ({**central, **changed}[name] / 100 for name in ("gas_replaced", "gas_kept"))
        return 100 * replaced / (1 + replaced * (1 - kept))

    variants = [
        {**variant, "set": {**variant["set"], "gas_replaced": at_the_start(variant["set"])}}
        for variant in heating.variants
    ]
    changed = with_variant(heating, {"set": {"gas_replaced": at_the_start({})}})
    return read_decision({**changed.written, "variants": variants})


def test_the_results_are_those_of_the_first_version(
    decisions: tuple[Decision, ...], population: pa.Table
) -> None:
    """``before.json`` was written by the code that knew these two decisions only, before it went away.

    It holds each share by year and tenth, and the effect of each documented variant in the last year.
    """
    car, heating = decisions
    decisions = (car, _replaced_as_before(heating))
    before = json.loads((Path(__file__).parent / "before.json").read_text(encoding="utf-8"))
    years = range(2023, 2032)
    rising = {year: 30.0 * (year - 2022) for year in years}
    two_taxes = (
        CarbonTaxParameters(rate_schedule=rising, covered_categories=("transport_fuel",)),
        CarbonTaxParameters(dict.fromkeys(years, 80.0), covered_categories=("natural_gas",)),
    )
    runs = {
        "flat_100_from_2026": _run(decisions, population, 100.0),
        "two_taxes_from_2023": InvestmentRun(decisions, population, two_taxes, years),
    }
    for name, run in runs.items():
        effects = replace(run, reference=(current_law(run.years),)).sensitivity(())[run.years[-1]]
        now = {
            "equipment": run.equipment(),
            "range": {
                effect.variant.name: [
                    effect.revenue,
                    effect.budget,
                    effect.mean_effect,
                    *effect.mean_effect_by_decile,
                ]
                for effect in effects
            },
        }
        expected, found = dict(_figures(before[name])), dict(_figures(now))
        same = {key: found[key] for key in expected}  # the range of the effect came later
        assert same == pytest.approx(expected, rel=1e-9, abs=1e-9)


def test_every_value_says_what_it_is_and_where_it_comes_from(decisions: tuple[Decision, ...]) -> None:
    values = {entry["name"]: (entry, tested) for entry, tested in values_of(decisions)}
    assert len(values) == 28
    for name, (entry, _) in values.items():
        assert entry["role"] in ROLES
        assert "http" in entry["source"].en or name in {
            "diesel_per_100_km",
            "fuel_cost_weight",
            "car_interest_rate",
            "car_years",
            "heating_years",
            "vat",
        }
    for name in ("car_sensitivity", "heating_sensitivity", "new_electric_share_2035", "gas_homes_change"):
        entry, tested = values[name]
        low, high = tested or (0, 0)
        assert low <= np.min(entry["value"]) and np.max(entry["value"]) <= high and low < high
    assert values["vat"][1] is None


def test_the_choices_of_2023_foretell_the_electric_cars_of_2026(
    decisions: tuple[Decision, ...], population: pa.Table
) -> None:
    """Published in 2026: 2.758 % of cars, 2.87 % once put on the basis of the tenths."""
    known = {
        "new_electric_share": {"2022": 18.30, "2023": 22.23},
        "used_electric_share": {"2022": 1.21, "2023": 1.48},
        "new_electric_share_2035": 22.23,
    }
    car, heating = decisions
    run = _run((with_variant(car, {"set": known}), heating), population, 44.6, range(2026, 2027))
    assert run.equipment()["2026"]["electric_cars"]["policies"] == pytest.approx(0.0287, abs=0.001)


def test_the_response_agrees_with_the_study_of_the_2022_bonus(decisions: tuple[Decision, ...]) -> None:
    """IPP, June 2026, table 4.1: without the bonus, 75.7 thousand electric cars instead of 93.4.

    The bonus cost 502 million euros, so 5,375 euros for each electric car.
    """
    values = {
        entry["name"]: np.array(entry["value"]) for entry in decisions[0].values if entry["role"] != "later"
    }
    new, electric = values["new_cars_2022"], values["new_electric_cars_2022"]
    bonus = 502e6 / 93.4e3
    without = 0.0
    for cars, share, sensitivity in zip(new, electric / new, values["car_sensitivity"], strict=True):
        constants = calibrate(np.zeros((1, 2)), np.ones(1), np.array([share, 1 - share]))
        without += cars * shares(constants + [[sensitivity * bonus / 1000, 0]])[0, 0]
    assert without / electric.sum() == pytest.approx(75.7 / 93.4, abs=0.02)


def test_the_choices_follow_the_tax(decisions: tuple[Decision, ...], population: pa.Table) -> None:
    electric, gas = [], []
    for rate in (0.0, 44.6, 100.0, 250.0, 1e7):
        owned = _run(decisions, population, rate).equipment()
        electric.append(owned["2035"]["electric_cars"]["policies"])
        gas.append(owned["2035"]["gas_homes"]["policies"])
        assert all(0 <= share <= 1 for name, share in _figures(owned) if "effect" not in str(name))
    assert electric == sorted(electric) and len(set(electric)) == 5
    assert gas == sorted(gas, reverse=True) and len(set(gas)) == 5


def test_a_tax_changes_nothing_before_it_starts(
    decisions: tuple[Decision, ...], population: pa.Table
) -> None:
    run = _run(decisions, population, 200.0)
    for name in ("electric_cars", "gas_homes"):
        np.testing.assert_array_equal(*_by_tenth(run, 2026, name))
    policies, law = _by_tenth(run, 2027, "electric_cars")
    assert (policies > law).all()


def test_the_response_of_one_tenth_by_hand(decisions: tuple[Decision, ...], population: pa.Table) -> None:
    """First tenth, 100 EUR/t from 2026: the electric cars it buys that year, on the road in 2027."""
    policies, law = _by_tenth(_run(decisions, population, 100.0), 2027, "electric_cars")

    tonnes = 97.14 * (5.47 * 2.32 + 0.62 * 2.62) / 1000
    annuity = (1 - 1.06**-15) / 0.06
    shift = 0.045 * (100 - 44.6) * tonnes * 1.2 * annuity * 0.91 / 1000

    def odds(share: float) -> float:
        return share / (1 - share)

    without = odds(2818 / 18081) * odds(0.2079) / odds(0.1830)
    bought = [o / (1 + o) for o in (without, without * np.exp(shift))]
    expected = (bought[1] - bought[0]) * 18081 / 1736710
    assert policies[0] - law[0] == pytest.approx(expected, rel=1e-6)


def test_the_homes_that_leave_gas_by_hand(decisions: tuple[Decision, ...], population: pa.Table) -> None:
    """First tenth, 100 EUR/t from 2026: 4.07 % of the homes on gas replace their system, 68.6 % keep gas."""
    policies, law = _by_tenth(_run(decisions, population, 100.0), 2027, "gas_homes")

    tonnes = 271.453 / 0.3571 * 2.086 / 1000  # only homes on gas burn it
    annuity = (1 - 1.19**-17) / 0.19
    odds = 0.686 / 0.314 * np.exp(-0.0964 * (100 - 44.6) * tonnes * 1.2 * annuity / 1000)
    kept = odds / (1 + odds)
    assert policies[0] / law[0] == pytest.approx((1 - 0.0407 * (1 - kept)) / (1 - 0.0407 * 0.314), rel=1e-6)


def test_households_of_a_tenth_share_its_equipment(
    decisions: tuple[Decision, ...], population: pa.Table
) -> None:
    """Splitting each average household in two changes neither the purchases nor the tax."""
    halves = pa.concat_tables([population, population])
    weight = halves.schema.get_field_index("household_weight")
    half = pa.array(np.asarray(halves.column("household_weight"), dtype=float) / 2)
    halves = halves.set_column(weight, "household_weight", half)
    halves = halves.set_column(0, "household_id", pa.array(range(20)))

    one, two = (_run(decisions, table, 100.0) for table in (population, halves))
    np.testing.assert_allclose(_by_tenth(one, 2035, "gas_homes"), _by_tenth(two, 2035, "gas_homes"))
    revenues = [run.sensitivity(())[2035][0].revenue for run in (one, two)]
    assert revenues[0] == pytest.approx(revenues[1])


def test_a_run_is_rebuilt_from_its_manifest(decisions: tuple[Decision, ...], population: pa.Table) -> None:
    run = _run(decisions, population, 100.0)
    recorded = recorded_investment([run.entry])
    assert recorded is not None
    again = recorded_run(recorded, population, run.policies, run.years, run.reference)
    assert again.entry == run.entry
    assert recorded_investment([]) is None


def _no_source(data: dict[str, Any]) -> None:
    data["values"][0]["source"] = {"en": " ", "fr": " "}


def _unknown_value(data: dict[str, Any]) -> None:
    data["variants"][0]["set"] = {"car_colour": 1}


def _unknown_word(data: dict[str, Any]) -> None:
    data["ways"][0]["colour"] = "red"


def _no_role(data: dict[str, Any]) -> None:
    data["values"][0]["role"] = "other"


def _missing(data: dict[str, Any]) -> None:
    del data["ways"][0]["options"]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (_no_source, "source is not given in both languages"),
        (_unknown_value, "car_colour"),
        (_unknown_word, "colour"),
        (_no_role, "'role' is 'other'"),
        (_missing, "options"),
    ],
)
def test_a_decision_that_misses_something_is_refused(
    change: Callable[[dict[str, Any]], None], reason: str
) -> None:
    data = json.loads((_FOLDER / "decisions" / "car.json").read_text(encoding="utf-8"))
    change(data)
    with pytest.raises(Refusal) as refused:
        read_decision(data)
    assert reason in refused.value.why.en and refused.value.fix.fr


def test_what_the_data_do_not_cover_is_refused(decisions: tuple[Decision, ...], population: pa.Table) -> None:
    with pytest.raises(Refusal, match="'Car' cannot be used — It is known from 2023"):
        _run(decisions, population, 100.0, range(2022, 2027))
    with pytest.raises(Refusal, match="has no energy_natural_gas"):
        _run(decisions, population.drop_columns(["energy_natural_gas"]), 100.0)
    with pytest.raises(Refusal, match="no household in some tenths"):
        _run(decisions, population.slice(0, 1), 100.0).equipment()


def test_the_order_of_the_decisions_is_in_the_data(tmp_path: Path, population: pa.Table) -> None:
    shutil.copytree(_FOLDER / "decisions", tmp_path / "decisions")
    order = tmp_path / "decisions" / "order.json"
    order.write_text('["heating", "car"]', encoding="utf-8")
    heating, car = load_decisions(tmp_path)
    assert (heating.id, car.id) == ("heating", "car")
    recorded = recorded_investment([_run((heating, car), population, 100.0).entry])
    assert recorded is not None and [name.en for name in recorded["order"]] == ["Heating system", "Car"]

    order.write_text('["car"]', encoding="utf-8")
    with pytest.raises(Refusal, match="the list of car and heating, in the order"):
        load_decisions(tmp_path)
    order.write_text("[", encoding="utf-8")
    with pytest.raises(Refusal, match="not a JSON file"):
        load_decisions(tmp_path)


def test_a_decision_cannot_read_what_a_later_one_fills(
    decisions: tuple[Decision, ...], population: pa.Table
) -> None:
    car, heating = decisions
    with_a_car = read_decision({**heating.written, "who": {"heating": ["gas"], "car": ["fuel"]}})
    assert _run((car, with_a_car), population, 100.0).equipment()
    with pytest.raises(Refusal, match="It reads car, which 'Car' fills after it — Put 'Car' before it"):
        _run((with_a_car, car), population, 100.0)
