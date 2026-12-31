# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A targeted aid or levy: any rule that its format can say, on amounts counted by hand."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from reformlab.data.weights import household_weights, numbers
from reformlab.indicators import effects, payments, state_budget
from reformlab.interfaces.api import (
    ScenarioConfig,
    SimulationResult,
    compare_with_current_law,
    load_population,
    run_scenario,
)
from reformlab.templates.household_policies import POLICIES
from reformlab.templates.policy_format import policy_from_dict

_TYPES_2019 = Path(__file__).resolve().parents[2] / "data/populations/fr-types-2019/data.parquet"

# Five rows that stand for 200 households each: what they receive or pay is easy to count
_HOMES = """household_id,household_weight,income,consumption_units,tenure,persons,\
energy_heating_fuel,energy_natural_gas
1,200,8000,1,tenant,1,0,1000
2,200,16500,1.5,owner,2,1000,0
3,200,25800,2,tenant,4,2000,500
4,200,26000,2,owner,4,0,2000
5,200,60000,1.5,owner,2,0,0
"""


@pytest.fixture()
def homes(tmp_path: Path) -> Path:
    path = tmp_path / "homes.csv"
    path.write_text(_HOMES, encoding="utf-8")
    return path


def simulated(population: Path, policy: dict[str, Any], *years: int) -> SimulationResult:
    first, last = (years[0], years[-1]) if years else (2026, 2026)
    scenario = ScenarioConfig("rules", policy, first, last, population, policy_type="transfer")
    return compare_with_current_law(run_scenario(scenario), population_path=population)


def amounts(result: SimulationResult, column: str = "transfer") -> list[float]:
    assert result.panel_output is not None
    return list(numbers(result.panel_output.table, column).round(9).tolist())


# The proofs that the format is general, written before the code

_UNDER = [{"per_unit": {"below": ceiling}} for ceiling in (5700, 6800, 7850, 11000)]
_BANDS = [f"band {i}" for i in range(1, 5)]
_VOUCHER_OF_2025: dict[str, Any] = {
    "values": [{"name": "per_unit", "column": "tax_income", "of": {"column": "tax_units"}}],
    "classes": {
        "band": [
            *({"name": band, "who": who} for band, who in zip(_BANDS, _UNDER, strict=True)),
            {"name": "above"},
        ],
        "size": [
            {"name": "1 unit", "who": {"tax_units": {"at_most": 1}}},
            {"name": "between 1 and 2", "who": {"tax_units": {"below": 2}}},
            {"name": "2 or more"},
        ],
    },
    "amount": {
        "by": "size",
        "value": {
            size: {"by": "band", "value": {**dict(zip(_BANDS, line, strict=True)), "above": 0}}
            for size, line in {
                "1 unit": (194, 146, 98, 48),
                "between 1 and 2": (240, 176, 113, 63),
                "2 or more": (277, 202, 126, 76),
            }.items()
        },
    },
}


def test_the_energy_voucher_of_2025_can_be_written_as_rules() -> None:
    """The same amount for each of 200,000 households, so the same households and the same cost."""
    households = load_population(_TYPES_2019).tables["default"]
    voucher = policy_from_dict({"rate_schedule": {2026: 1}}, "energy_voucher")
    rules = policy_from_dict(_VOUCHER_OF_2025, "transfer")
    of_law, _ = POLICIES["energy_voucher"].formula(households, voucher, 2026)  # type: ignore[misc]
    of_rules, _ = POLICIES["transfer"].formula(households, rules, 2026)  # type: ignore[misc]

    for ours, theirs in {
        "transfer": "energy_voucher",
        "transfer_concerned": "energy_voucher_households",
        "disposable_income": "disposable_income",
    }.items():
        assert np.array_equal(numbers(of_rules, ours), numbers(of_law, theirs))
    # All its lines are used: twelve amounts, and nothing for the others
    assert len(np.unique(numbers(of_rules, "transfer"))) == 13
    assert numbers(of_rules, "transfer") @ household_weights(households) > 5e8


def test_an_aid_falls_as_income_rises_and_stops_at_a_ceiling(homes: Path) -> None:
    """300 EUR up to 10,000 EUR by unit, then 10% less of what is above, and nothing from 12,950 EUR."""
    result = simulated(
        homes,
        {
            "values": [{"name": "per_unit", "column": "income", "of": {"column": "consumption_units"}}],
            "who": {"per_unit": {"below": 12950}},
            "amount": {
                "value": 300,
                "minus": {"value": 0.1, "times": {"value": "per_unit", "minus": 10000}},
                "at_most": 300,
                "at_least": 0,
            },
        },
    )
    # By unit: 8,000, 11,000, 12,900, 13,000 and 40,000
    assert amounts(result) == [300, 200, 10, 0, 0]
    assert amounts(result, "transfer_concerned") == [1, 1, 1, 0, 0]
    assert state_budget(result.by_group()).to_pylist() == [
        {"year": 2026, "received": 0, "paid_transfer": -102_000, "change": -102_000}
    ]


def test_an_aid_is_a_share_of_the_bill_with_a_maximum_that_some_do_not_claim(homes: Path) -> None:
    """25% of the bill, 400 EUR at most. Bills: 900, 1,100, 2,650, 1,800 and 0 EUR."""
    result = simulated(
        homes,
        {
            "values": [
                {
                    "name": "bill",
                    "column": "energy_heating_fuel",
                    "times": 1.1,
                    "plus": {"column": "energy_natural_gas", "times": 0.9},
                },
            ],
            "amount": {"value": 0.25, "times": "bill", "at_most": 400},
            "take_up": {"by": "tenure", "value": {"owner": 0.6, "tenant": 0.8}},
        },
    )
    # 225, 275, 400, 400 and 0 for those who claim it: each household counts with what it can expect
    assert amounts(result) == [180, 165, 320, 240, 0]
    assert amounts(result, "transfer_concerned") == [1, 1, 1, 1, 0]
    assert amounts(result, "transfer_receivers") == [0.8, 0.6, 0.8, 0.6, 0]
    everyone = effects(result.by_group()).to_pylist()[0]
    # 160 + 120 + 160 + 120 of 800 households entitled, and 181,000 EUR for the 560 of them
    assert (everyone["winners"], everyone["losers"]) == (560, 0)
    assert everyone["mean_gain"] == pytest.approx(181_000 / 560)
    assert payments(result.by_group()).to_pylist() == [{"year": 2026, "transfer": 181_000}]


def test_a_levy_is_paid_by_households_and_changes_with_the_year(homes: Path) -> None:
    """On those above 12,950 EUR by unit: 50 EUR for each person in 2026, then 1% of the income."""
    result = simulated(
        homes,
        {
            "paid_by": "households",
            "values": [{"name": "per_unit", "column": "income", "of": {"column": "consumption_units"}}],
            "who": {"per_unit": {"above": 12950}},
            "amount": {
                "by": "year",
                "value": {
                    "2026": {"column": "persons", "times": 50},
                    "2027": {"column": "income", "times": 0.01},
                },
            },
        },
        2026,
        2027,
    )
    assert amounts(result, "transfer_levy") == [0, 0, 0, 200, 100, 0, 0, 0, 260, 600]
    assert amounts(result, "disposable_income")[3:5] == [25_800, 59_900]
    budget = state_budget(result.by_group())
    assert budget["received"].to_pylist() == budget["change"].to_pylist() == [60_000, 172_000]
    everyone = [row for row in effects(result.by_group()).to_pylist() if row["decile"] == 0]
    assert [(row["winners"], row["losers"]) for row in everyone] == [(0, 400), (0, 400)]
