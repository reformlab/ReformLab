# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The aid for a heat pump, on the French households of ``fr-types-2019``: what each one gets, who pays it."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from reformlab.investment import Decision, InvestmentRun, load_decisions
from reformlab.investment.reader import with_policy
from reformlab.investment.run import columns_read
from reformlab.investment.situations import Situations
from reformlab.templates.current_law import current_law

_FOLDER = Path(__file__).parents[2] / "data" / "populations" / "fr-types-2019"
_YEAR = 2027
# MaPrimeRénov' for an air to water heat pump until 10 December 2026: Anah, guide of September 2026, page 15
_STATE_OF_SEPTEMBER = {"very modest": 5000, "modest": 4000, "intermediate": 3000, "higher": 0}
_NOBODY = dict.fromkeys(_STATE_OF_SEPTEMBER, 0)


@pytest.fixture(scope="module")
def decisions() -> dict[str, Decision]:
    return {decision.id: decision for decision in load_decisions(_FOLDER)}


@pytest.fixture(scope="module")
def heating(decisions: Mapping[str, Decision]) -> Decision:
    return decisions["heating"]


@pytest.fixture(scope="module")
def households() -> pa.Table:
    return pq.read_table(_FOLDER / "data.parquet")


def _run(heating: Decision, households: pa.Table, changes: Mapping[str, Any]) -> InvestmentRun:
    law = (current_law((_YEAR,)),)
    return InvestmentRun((heating,), households, law, (_YEAR,), changes={"heating": changes})


def _aid(run: InvestmentRun, payer: str) -> dict[str, Any]:
    rows = run.entry["value"]["aid"]
    return next(row for row in rows if (row["decision"], row["paid_by"]) == ("heating", payer))


def _given(heating: Decision, **changes: Any) -> dict[tuple[str, str], tuple[int, int]]:
    """Return what suppliers and the State give an owner for a heat pump, by income class and surface."""
    classes = {"very modest": 10_000, "modest": 20_000, "intermediate": 28_000, "higher": 60_000}
    bands = ("40 to 59 m2", "120 m2 or more")
    homes = [(name, income, band) for name, income in classes.items() for band in bands]
    table = pa.table(
        {
            "household_weight": [1.0] * len(homes),
            "tax_income_of_home": [float(income) for _, income, _ in homes],
            "income": [float(income) for _, income, _ in homes],
            "persons": pa.array([1] * len(homes), pa.int64()),
            "surface_band": [band for *_, band in homes],
            "tenure": ["owner"] * len(homes),
            "dwelling": ["house"] * len(homes),
            "heating": ["gas"] * len(homes),
            "energy_natural_gas": [1000.0] * len(homes),
            "energy_heating_fuel": [0.0] * len(homes),
        }
    )
    changed = with_policy(heating, changes)
    rows = Situations.of(columns_read(table, [changed]), table["household_weight"].to_numpy())
    pump = next(option for option in changed.ways[0].options if option.id == "heat_pump")
    assert list(rows.columns["aid_class"]) == [name for name, *_ in homes]
    suppliers, state = (pump.aid[payer].read(rows) for payer in ("energy_suppliers", "state"))
    return {
        (name, band): (round(float(suppliers[i])), round(float(state[i])))
        for i, (name, _, band) in enumerate(homes)
    }


def test_energy_suppliers_pay_the_aid_of_11_december_2026(heating: Decision) -> None:
    """The amounts of the order of 8 December 2026, computed by hand: 100 MWh cumac, 1.11 for the climate."""
    large = {name: aid for (name, band), aid in _given(heating).items() if band == "120 m2 or more"}
    assert large == {
        "very modest": (10_400, 0),  # 5 x 111 + 358 is above the limit of 800 MWh, at 13 EUR
        "modest": (8_983, 0),  # 3 x 111 + 358, at 13 EUR
        "intermediate": (9_960, 0),  # 5 x 111 + 690, at 8 EUR
        "higher": (4_440, 0),  # 5 x 111, at 8 EUR
    }
    assert _given(heating)["very modest", "40 to 59 m2"] == (round((5 * 55.5 + 358) * 13), 0)


def test_the_state_that_pays_again_only_fills_what_is_left_under_the_ceiling(heating: Decision) -> None:
    """Both payers together: 90, 75 or 60 % of 12,000 EUR. The certificates of today take almost all of it."""
    large = "120 m2 or more"
    both = _given(heating, state_aid=_STATE_OF_SEPTEMBER)
    assert [both[name, large][1] for name in _NOBODY] == [400, 17, 0, 0]

    before = _given(heating, state_aid=_STATE_OF_SEPTEMBER, fixed_certificates=_NOBODY)
    assert before["very modest", large] == (7_215, 3_585)
    assert before["modest", large] == (4_329, 4_000)
    assert before["intermediate", large] == (4_440, 2_760)


def test_a_certificate_has_one_price_for_a_car_and_a_heat_pump(decisions: Mapping[str, Decision]) -> None:
    """Energy poverty, then the others: same price, same source and same range in both decisions."""

    def prices(name: str) -> dict[str, Any]:
        decision = decisions[name]
        value = next(value for value in decision.values if value["name"] == "certificate_price")
        found = {"today": (sorted(set(value["value"].values())), value["source"])}
        for variant in decision.variants:
            if "certificate_price" in variant["set"]:
                given = sorted(set(variant["set"]["certificate_price"].values()))
                found[variant["name"]] = (given, variant["source"])
        return found

    assert prices("car") == prices("heating")
    assert [given for given, _ in prices("car").values()] == [[8, 13], [5.6, 9.1], [8.92, 17.06]]


def test_as_many_boilers_give_way_to_a_heat_pump_as_in_the_survey(
    heating: Decision, households: pa.Table
) -> None:
    """Trelo 2023: 26.6 % of 12.7 million works in four years are heating systems, 13.3 % of them heat pumps
    in place of gas or oil. That is 112,000 a year."""
    central = replace(heating, variants=())
    run = InvestmentRun((central,), households, (current_law((2023,)),), (2023,))
    pumps = next(r for r in run.choices().to_pylist() if (r["option"], r["group"]) == ("heat_pump", 0))
    assert pumps["weight"] * pumps["before"] == pytest.approx(112_000, rel=0.10)


def test_the_state_that_pays_again_costs_more_or_less_with_the_certificates(
    heating: Decision, households: pa.Table
) -> None:
    """The two examples of the list of policies: not verified, no official costing (design/lot-12.md, 6)."""
    kept = _run(heating, households, {"state_aid": _STATE_OF_SEPTEMBER})
    ended = _run(heating, households, {"state_aid": _STATE_OF_SEPTEMBER, "fixed_certificates": _NOBODY})

    # Certificates of today: the ceiling leaves almost nothing for the State to pay
    assert 5e6 < _aid(kept, "state")["cost"][0] < 20e6
    assert 0 < _aid(kept, "state")["more"][0] < 1_000
    # Certificates of before: the State pays less than suppliers save, and fewer heat pumps are bought
    state, suppliers = _aid(ended, "state"), _aid(ended, "energy_suppliers")
    assert 120e6 < state["cost"][0] < 200e6
    assert -suppliers["cost"][0] > 1.5 * state["cost"][0]
    assert -10_000 < state["more"][0] < -2_000
    assert state["more"][2] < 0  # at both ends of the range


def test_most_of_the_aid_of_today_goes_to_owners_who_would_buy_anyway(
    heating: Decision, households: pa.Table
) -> None:
    lost = _aid(_run(heating, households, {"certificate_price": _NOBODY}), "energy_suppliers")
    assert -850e6 < lost["cost"][0] < -550e6
    assert 0.6 < lost["withdrawn"][0] / -lost["cost"][0] < 0.8
    assert lost["more"][1] < lost["more"][0] < lost["more"][2] < 0
