# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A reform of French family benefits, on families written by hand, with the real law of 2019.

The amounts come from the shares and the ceilings of ``templates/family_benefits.py``, counted here without
OpenFisca: nine months with the monthly base of 413.16 EUR, three with the one of before.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pyarrow as pa
import pytest

from reformlab.computation import openfisca_api_adapter
from reformlab.computation.exceptions import ApiMappingError
from reformlab.computation.openfisca_api_adapter import OpenFiscaApiAdapter
from reformlab.computation.types import PopulationData
from reformlab.data.weights import household_tenths
from reformlab.interfaces.api import create_adapter
from reformlab.templates.current_law import given_by_law
from reformlab.templates.exceptions import PolicyError
from reformlab.templates.family_benefits import BENEFITS, FAMILY_PARAMETERS
from reformlab.templates.portfolios.portfolio import PolicyPortfolio
from reformlab.templates.schema import (
    CarbonTaxParameters,
    FamilyBenefitsParameters,
    PolicyConfig,
    TaxBenefitParameters,
)
from reformlab.text import Refusal
from tests.families import families
from tests.tax_households import tax_households

BASE_BEFORE_APRIL = 411.92
YEAR = 3 * BASE_BEFORE_APRIL + 9 * 413.16  # the monthly bases of the twelve months
OCTOBER = 413.16  # the month of the allocation de rentrée scolaire
# The wages of 2017 of the parents. The law takes 10 % off: 30,000 EUR are 27,000
FAMILIES: dict[str, dict[str, Any]] = {
    "two children": {"born": ("2010-05", "2013-02"), "income_2017": 30_000.0},
    "three children, one parent": {
        "born": ("2003-01", "2008-03", "2010-04"), "income_2017": 28_000.0, "family_type": "one parent",
    },
    "three children, low income": {"born": ("2006-01", "2008-03", "2010-04"), "income_2017": 10_000.0},
    "baby": {"born": ("2018-06",), "income_2017": 28_000.0},
    "baby, two incomes": {"born": ("2018-06",), "income_2017": 43_000.0},
    "over the first ceiling": {"born": ("2008-05", "2012-02"), "income_2017": 80_000.0},
    "over the second ceiling": {"born": ("2008-05", "2012-02"), "income_2017": 120_000.0},
    "20 years in June": {"born": ("1999-06", "2010-05", "2013-02"), "income_2017": 50_000.0},
}  # fmt: skip
ROW = {name: row for row, name in enumerate(FAMILIES)}
_ALLOWANCES, _SUPPLEMENT, _SCHOOL, _BABY = (benefit.column for benefit in BENEFITS)
_REFORM = FamilyBenefitsParameters(changes={"allowance_two_children": 0.35})


@pytest.fixture(scope="module")
def france() -> OpenFiscaApiAdapter:
    return create_adapter()


def _compute(adapter: OpenFiscaApiAdapter, table: pa.Table, policy: Any = _REFORM, year: int = 2019) -> Any:
    return adapter.compute(PopulationData.from_table(table), PolicyConfig(policy=policy, name="reform"), year)


def _of_families(adapter: OpenFiscaApiAdapter, **changes: float) -> pa.Table:
    reform = FamilyBenefitsParameters(changes=changes)
    return _compute(adapter, families(*FAMILIES.values()), reform).output_fields


def test_the_law_of_2019_gives_each_benefit_of_a_family(france: OpenFiscaApiAdapter) -> None:
    result = _of_families(france)

    expected = {
        # From 6 to 10 years, two amounts of the allocation de rentrée scolaire
        "two children": (0.32 * YEAR, 0, 2 * 0.8972 * OCTOBER, 0),
        # One child of 14 or over. 25,200 EUR: under the ceiling of 46,679, over half of it
        "three children, one parent": (
            (0.32 + 0.41 + 0.16) * YEAR, 0.4165 * YEAR, (0.9795 + 0.9467 + 0.8972) * OCTOBER, 0,
        ),
        # 13 years in January: 14 the year after
        "three children, low income": (
            (0.32 + 0.41) * YEAR, 0.6248 * YEAR, (2 * 0.9467 + 0.8972) * OCTOBER, 0,
        ),
        "baby": (0, 0, 0, 0.4165 * YEAR),
        # 38,700 EUR: over 35,020, under 41,840
        "baby, two incomes": (0, 0, 0, 0.4165 * YEAR / 2),
        # 72,000 EUR, then 108,000: the two ceilings are 68,217 and 90,926 with two children
        "over the first ceiling": (0.32 * YEAR / 2, 0, 0, 0),
        "over the second ceiling": (0.32 * YEAR / 4, 0, 0, 0),
        # Three children until May and the older one is over 14, then two and the flat amount for a year.
        # The complément familial counts a child until 21 years. 45,000 EUR: under 46,679
        "20 years in June": (
            (0.32 + 0.41 + 0.16) * (YEAR - 7 * 413.16) + (0.32 + 0.20234) * 7 * 413.16, 0.4165 * YEAR, 0, 0,
        ),
    }  # fmt: skip
    for name, amounts in expected.items():
        obtained = [result[benefit.column][ROW[name]].as_py() for benefit in BENEFITS]
        assert obtained == pytest.approx(amounts, abs=0.1), name
    # Without a change, nobody gains or loses, and the law is the reform
    assert result["disposable_income"] == result["income"]
    assert all(result[one.column] == result[given_by_law(one.column)] for one in BENEFITS)


# Where the month of a birth or of a birthday decides, and children born together
_ONE = {"family_type": "one parent"}
BIRTHS: dict[str, tuple[dict[str, Any], tuple[float, float, float, float]]] = {
    # From the month after the birth: June to December
    "born in May": ({"born": ("2019-05",), "income_2017": 15_000.0} | _ONE, (0, 0, 0, 7 * 0.4165 * 413.16)),
    # Nothing for this child in 2019, and nothing taken from the three others: 22,500 EUR, under 23,340
    "fourth child in December": (
        {"born": ("2008-05", "2011-03", "2014-02", "2019-12"), "income_2017": 25_000.0} | _ONE,
        ((0.32 + 0.41) * YEAR, 0.6248 * YEAR, (0.9467 + 0.8972) * OCTOBER, 0),
    ),
    # One allowance for each, and the allocations familiales, for nine months
    "twins born in March": (
        {"born": ("2019-03", "2019-03"), "income_2017": 25_000.0},
        (9 * 0.32 * 413.16, 0, 0, 2 * 9 * 0.4165 * 413.16),
    ),
    # Until the month before: January to March, at the amount of the children born before April 2018
    "3 years in April": ({"born": ("2016-04",), "income_2017": 28_000.0}, (0, 0, 0, 3 * 185.54)),
    # This amount does not rise in April
    "born in February 2018": ({"born": ("2018-02",), "income_2017": 28_000.0}, (0, 0, 0, 12 * 185.54)),
    # The complément familial takes over in the month of the birthday
    "the last of three is 3 in April": (
        {"born": ("2009-05", "2011-03", "2016-04"), "income_2017": 30_000.0},
        ((0.32 + 0.41) * YEAR, 9 * 0.4165 * 413.16, 2 * 0.8972 * OCTOBER, 3 * 185.54),
    ),
    # 68,499 EUR: over the first ceiling with two children, 68,217, and under it with the one of 20, 73,901
    "20 years, just over a ceiling": (
        {"born": ("1999-01", "2010-05", "2013-02"), "income_2017": 76_110.0},
        (0.32 * YEAR - (68_499 - 68_217) + 0.20234 * YEAR, 0, 0, 0),
    ),
    # Of two children of the same age, one gives the increase
    "twins of 15": (
        {"born": ("2004-03", "2004-03"), "income_2017": 60_000.0}, ((0.32 + 0.16) * YEAR, 0, 0, 0),
    ),
    # The age that the child reaches in the year
    "6 years in December": ({"born": ("2013-12",), "income_2017": 20_000.0}, (0, 0, 0.8972 * OCTOBER, 0)),
    # 18 years on 15 September ends the right, 18 years later does not
    "18 years in September and in October": (
        {"born": ("2001-09", "2001-10"), "income_2017": 20_000.0},
        ((0.32 + 0.16) * YEAR, 0, 0.9795 * OCTOBER, 0),
    ),
    # A job takes nothing away before 16 years: January to May. Then one child is left, who goes to school
    "at work, 16 years in June": (
        {"born": ("2003-06", "2010-05"), "income_2017": 20_000.0, "jobs": (2,)},
        (0.32 * (YEAR - 7 * 413.16), 0, 0.8972 * OCTOBER, 0),
    ),
}  # fmt: skip


def test_each_right_starts_and_ends_in_the_month_of_the_law(france: OpenFiscaApiAdapter) -> None:
    table = families(*(family for family, _ in BIRTHS.values()))
    result = _compute(france, table, FamilyBenefitsParameters(changes={})).output_fields

    for row, (name, (_, amounts)) in enumerate(BIRTHS.items()):
        assert [result[one.column][row].as_py() for one in BENEFITS] == pytest.approx(amounts, abs=0.1), name


def test_a_reform_gives_nothing_for_a_child_who_is_not_born_yet(france: OpenFiscaApiAdapter) -> None:
    table = families(*(BIRTHS[name][0] for name in ("born in May", "fourth child in December")))
    result = _compute(france, table, FamilyBenefitsParameters(changes={"baby": 0.5})).output_fields

    gain = np.subtract(result["disposable_income"], result["income"])
    assert gain == pytest.approx([7 * (0.5 - 0.4165) * 413.16, 0], abs=0.01)


CHANGES: list[tuple[str, float, str, str, float]] = [
    ("allowance_two_children", 0.40, "two children", _ALLOWANCES, 0.08 * YEAR),
    ("allowance_next_child", 0.50, "three children, one parent", _ALLOWANCES, 0.09 * YEAR),
    ("allowance_from_14", 0.0, "three children, one parent", _ALLOWANCES, -0.16 * YEAR),
    ("allowance_at_20", 0.30, "20 years in June", _ALLOWANCES, (0.30 - 0.20234) * 7 * 413.16),
    ("allowance_ceiling_1", 62_000, "over the first ceiling", _ALLOWANCES, 0.32 * YEAR / 2),
    ("allowance_ceiling_2", 100_000, "over the second ceiling", _ALLOWANCES, 0.32 * YEAR / 4),
    ("allowance_ceiling_per_child", 8_000, "over the first ceiling", _ALLOWANCES, 0.32 * YEAR / 2),
    ("allowance_over_1", 0.60, "over the first ceiling", _ALLOWANCES, 0.32 * YEAR * 0.10),
    ("allowance_over_2", 0, "over the second ceiling", _ALLOWANCES, -0.32 * YEAR / 4),
    ("supplement", 0.50, "three children, one parent", _SUPPLEMENT, (0.50 - 0.4165) * YEAR),
    ("supplement_high", 0.70, "three children, low income", _SUPPLEMENT, (0.70 - 0.6248) * YEAR),
    ("supplement_ceiling", 5_000, "three children, one parent", _SUPPLEMENT, -0.4165 * YEAR),
    ("supplement_ceiling_two_incomes", 14_000, "three children, one parent", _SUPPLEMENT,
     (0.6248 - 0.4165) * YEAR),
    ("supplement_ceiling_high", 0.60, "three children, one parent", _SUPPLEMENT, (0.6248 - 0.4165) * YEAR),
    ("school_6_to_10", 1, "two children", _SCHOOL, 2 * (1 - 0.8972) * OCTOBER),
    ("school_11_to_14", 1, "three children, low income", _SCHOOL, 2 * (1 - 0.9467) * OCTOBER),
    ("school_15_to_18", 1, "three children, one parent", _SCHOOL, (1 - 0.9795) * OCTOBER),
    ("school_ceiling", 10_000, "two children", _SCHOOL, -2 * 0.8972 * OCTOBER),
    ("school_ceiling_per_child", 0, "two children", _SCHOOL, -2 * 0.8972 * OCTOBER),
    ("baby", 0.50, "baby", _BABY, (0.50 - 0.4165) * YEAR),
    ("baby_ceiling_full", 25_000, "baby, two incomes", _BABY, 0.4165 * YEAR / 2),
    ("baby_ceiling_half", 20_000, "baby, two incomes", _BABY, -0.4165 * YEAR / 2),
]  # fmt: skip


@pytest.mark.integration
@pytest.mark.parametrize(("name", "value", "family", "benefit", "expected"), CHANGES)
def test_each_number_changes_its_own_benefit_as_the_law_says(
    france: OpenFiscaApiAdapter, name: str, value: float, family: str, benefit: str, expected: float
) -> None:
    result = _of_families(france, **{name: value})

    gain = np.subtract(result["disposable_income"], result["current_law_disposable_income"])
    assert gain[ROW[family]] == pytest.approx(expected, abs=0.1)
    assert [one.column for one in BENEFITS if result[one.column] != result[given_by_law(one.column)]] == [
        benefit
    ]


def test_the_monthly_base_changes_all_the_benefits_from_april(france: OpenFiscaApiAdapter) -> None:
    result = _of_families(france, monthly_base=450)

    gain = np.subtract(result["disposable_income"], result["income"])
    more = 450 - 413.16
    assert gain[ROW["two children"]] == pytest.approx((9 * 0.32 + 2 * 0.8972) * more, abs=0.1)
    assert gain[ROW["baby"]] == pytest.approx(9 * 0.4165 * more, abs=0.1)
    table = families(BIRTHS["born in February 2018"][0])
    raised = _compute(france, table, FamilyBenefitsParameters(changes={"monthly_base": 450}))
    assert raised.output_fields["disposable_income"] == table["income"]
    assert {name for name, *_ in CHANGES} | {"monthly_base"} == set(FAMILY_PARAMETERS)


def test_the_values_of_the_law_given_again_change_nothing(france: OpenFiscaApiAdapter) -> None:
    """All of them at once. The law had another monthly base before April, and it stays."""
    again = _of_families(france, **{name: one.in_force for name, one in FAMILY_PARAMETERS.items()})

    assert again == _of_families(france)


@pytest.mark.integration
def test_blocks_of_families_give_what_one_block_gives(
    france: OpenFiscaApiAdapter, monkeypatch: pytest.MonkeyPatch
) -> None:
    whole = _of_families(france, baby=0.5)
    monkeypatch.setattr(openfisca_api_adapter, "_FAMILIES_AT_ONCE", 3)

    assert _of_families(france, baby=0.5).equals(whole)


def test_families_are_sorted_by_what_their_benefits_depend_on(france: OpenFiscaApiAdapter) -> None:
    """By the income of 2017 for each consumption unit, before and after: not by the income of the year."""
    rows = [{"born": ("2010-05", "2013-02"), "income_2017": 10_000.0 * n, "income": 9.0} for n in range(10)]
    table = families(*reversed(rows))
    result = _compute(france, table).output_fields

    assert household_tenths(table).tolist() == list(range(10, 0, -1))
    units = result.append_column("consumption_units", table["consumption_units"])
    assert household_tenths(units).tolist() == list(range(10, 0, -1))


_HOUSEHOLDS = pa.table({"household_id": [1], "income": [30_000.0], "carbon_emissions": [2.0]})
_CARBON_TAX = CarbonTaxParameters(rate_schedule={2019: 44.6})


@pytest.mark.parametrize(
    ("table", "policy", "year", "message"),
    [
        (_HOUSEHOLDS, _REFORM, 2019, "Choose a population of families with children"),
        (tax_households(), _REFORM, 2019, "Choose a population of families with children"),
        (families(*FAMILIES.values()), _REFORM, 2026, "family benefits is not simulated in 2026"),
        (families(*FAMILIES.values()), _CARBON_TAX, 2019, "only holds families with children"),
        (families(*FAMILIES.values()), TaxBenefitParameters(), 2019, "only holds families with children"),
    ],
)
def test_what_a_population_cannot_show_is_refused(
    france: OpenFiscaApiAdapter, table: pa.Table, policy: Any, year: int, message: str
) -> None:
    with pytest.raises(ApiMappingError, match=message):
        _compute(france, table, policy, year)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"asf": 200}, "'asf' cannot be changed.*other parent does not pay.*allowance_two_children"),
        ({"allowance_two_children": 32}, "32 is out of bounds.*from 0 to 2"),
        ({"allowance_ceiling_1": 80_000}, "from 0 to 68000"),
    ],
)
def test_a_number_out_of_the_list_or_of_its_bounds_is_refused(
    changes: dict[str, float], message: str
) -> None:
    with pytest.raises(PolicyError, match=message):
        FamilyBenefitsParameters(changes=changes)


def test_a_reform_of_family_benefits_is_simulated_alone() -> None:
    reform = PolicyConfig(policy=_REFORM, name="benefits")
    for other in (_CARBON_TAX, TaxBenefitParameters(changes={"first_rate": 0.11}), _REFORM):
        with pytest.raises(Refusal, match="(?i)simulated alone"):
            PolicyPortfolio("both", (reform, PolicyConfig(policy=other, name="other")))


@pytest.mark.integration
def test_the_values_in_force_are_those_of_the_law(france: OpenFiscaApiAdapter) -> None:
    """In every month of 2019 from the one where they start, and not in the month before."""

    def in_law(path: str, month: int) -> float:
        node = france._system().parameters(f"2019-{month:02d}-01")
        for part in path.split("."):
            node = getattr(node, part)
        return float(node)

    for one in FAMILY_PARAMETERS.values():
        values = [in_law(one.path, month) for month in range(1, 13)]
        assert values[one.since - 1 :] == [one.in_force] * (13 - one.since), one.name
        assert one.since == 1 or values[one.since - 2] != one.in_force
