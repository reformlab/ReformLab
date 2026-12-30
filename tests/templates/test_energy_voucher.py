# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The energy voucher on a table of households, against amounts read in the scale by hand."""

from __future__ import annotations

from typing import Any

import pyarrow as pa
import pytest

from reformlab.templates.energy_voucher import AMOUNTS, CEILINGS, ENTITLED, simulate_energy_voucher
from reformlab.templates.policy_format import policy_from_dict
from reformlab.templates.schema import EnergyVoucherParameters
from reformlab.text import Refusal

_LAW = EnergyVoucherParameters(rate_schedule={2026: 1.0})


def _households(*rows: tuple[float, float]) -> pa.Table:
    return pa.table(
        {
            "household_id": range(len(rows)),
            "household_weight": [10.0] * len(rows),
            "income": [20_000.0] * len(rows),
            "tax_income": [float(tax_income) for tax_income, _ in rows],
            "tax_units": [float(units) for _, units in rows],
        }
    )


def _vouchers(table: pa.Table, policy: EnergyVoucherParameters = _LAW) -> list[float]:
    vouchers: list[float] = simulate_energy_voucher(table, policy, 2026)[0]["energy_voucher"].to_pylist()
    return vouchers


@pytest.mark.parametrize(
    ("tax_income", "units", "expected"),
    [
        (5_000, 1, 194),  # one person
        (12_000, 1.8, 176),  # three persons: 6,667 EUR per unit
        (22_000, 2.1, 76),  # a couple with two children: 10,476 EUR per unit
        (23_100, 2.1, 0),  # the same, at exactly 11,000 EUR per unit: not below it
        (0, 1.5, 240),
        (9_000, 2.0, 277),  # 2 units exactly: the last line of the scale
    ],
)
def test_households_computed_by_hand(tax_income: float, units: float, expected: float) -> None:
    result, _ = simulate_energy_voucher(_households((tax_income, units)), _LAW, 2026)

    assert result["energy_voucher"].to_pylist() == [expected]
    assert result["disposable_income"].to_pylist() == [20_000 + expected]
    assert result[ENTITLED].to_pylist() == [float(expected > 0)]


@pytest.mark.parametrize("size", [0, 1, 2])
@pytest.mark.parametrize("band", [0, 1, 2, 3])
def test_one_euro_around_each_ceiling(size: int, band: int) -> None:
    units = (1.0, 1.5, 2.1)[size]
    limit = CEILINGS[band] * units
    after = (*AMOUNTS[size], 0.0)[band + 1]

    assert _vouchers(_households((limit - 1, units), (limit + 1, units))) == [AMOUNTS[size][band], after]


def test_twice_the_amounts_go_to_the_same_households() -> None:
    table = _households((5_000, 1), (12_000, 1.8), (90_000, 1))
    double = EnergyVoucherParameters(rate_schedule={2026: 2.0})

    assert _vouchers(table, double) == [2 * voucher for voucher in _vouchers(table)] == [388, 352, 0]
    assert simulate_energy_voucher(table, double, 2026)[0][ENTITLED].to_pylist() == [1, 1, 0]


def test_no_voucher_means_nobody_is_entitled() -> None:
    result, _ = simulate_energy_voucher(_households((5_000, 1)), EnergyVoucherParameters({2026: 0.0}), 2026)

    assert (result["energy_voucher"].to_pylist(), result[ENTITLED].to_pylist()) == ([0], [0])


def test_other_ceilings_and_amounts() -> None:
    same_for_all = EnergyVoucherParameters(
        {2026: 1.0}, ceilings=(1e3, 2e3, 3e3, 15e3), amounts=((100.0,) * 4,) * 3
    )

    assert _vouchers(_households((14_999, 1), (15_000, 1)), same_for_all) == [100, 0]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"ceilings": [6800, 5700, 7850, 11000]}, "above the one before"),
        ({"ceilings": [5700]}, "4 ceilings"),
        ({"amounts": [[1, 2, 3, 4]]}, "3 lines of 4 amounts"),
        ({"amounts": [[-1, 2, 3, 4]] * 3}, "-1 is out of bounds for an amount"),
        ({"ceilings": [5700, 6800, 7850, 30000]}, "30,000 is out of bounds for a ceiling"),
        ({"rate_schedule": {"2026": 150}}, "150 is out of bounds for a number that multiplies"),
    ],
)
def test_a_scale_that_cannot_be_used_is_refused(change: dict[str, Any], message: str) -> None:
    with pytest.raises(Refusal, match=message) as refusal:
        policy_from_dict({"rate_schedule": {"2026": 1}, **change}, "energy_voucher")

    for text in (refusal.value.what, refusal.value.why, refusal.value.fix):
        assert text.en and text.fr and text.en != text.fr


def test_what_cannot_give_a_right_amount_is_refused() -> None:
    table = _households((5_000, 1))
    with pytest.raises(Refusal, match="tax_income missing — Choose fr-types-2019"):
        simulate_energy_voucher(table.drop_columns("tax_income"), _LAW, 2026)
    with pytest.raises(Refusal, match="rows are tax households"):
        simulate_energy_voucher(table.append_column("tax_parts", pa.array([1.0])), _LAW, 2026)
    with pytest.raises(Refusal, match="a number for 2026, and the simulation goes through 2027"):
        simulate_energy_voucher(table, _LAW, 2027)
    with pytest.raises(Refusal, match="less than 1 in tax_units"):
        simulate_energy_voucher(_households((5_000, 0.5)), _LAW, 2026)
