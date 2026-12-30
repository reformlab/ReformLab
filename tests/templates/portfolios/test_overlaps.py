# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policies of a set that apply to the same thing: their amounts add up, and the user is told so."""

from __future__ import annotations

from pathlib import Path

import pytest

from reformlab.templates.portfolios import PolicyConfig, PolicyPortfolio, find_overlaps, load_portfolio
from reformlab.templates.schema import (
    CarbonTaxParameters,
    PolicyParameters,
    RebateParameters,
    SubsidyParameters,
)

_ALL_FUELS = ("transport_fuel", "heating_fuel", "natural_gas")


def _tax(years: range, *categories: str) -> CarbonTaxParameters:
    return CarbonTaxParameters(rate_schedule=dict.fromkeys(years, 50.0), covered_categories=categories)


def _set(*policies: PolicyParameters) -> PolicyPortfolio:
    return PolicyPortfolio(
        name="set", policies=tuple(PolicyConfig(policy=p, name=f"policy {i}") for i, p in enumerate(policies))
    )


def test_names_what_two_taxes_share() -> None:
    portfolio = _set(_tax(range(2026, 2029), *_ALL_FUELS), _tax(range(2027, 2031), "transport_fuel"))

    (overlap,) = find_overlaps(portfolio)

    assert overlap.policy_indices == (0, 1)
    assert overlap.years == (2027, 2028)
    assert overlap.categories == ("transport_fuel",)
    assert overlap.description == (
        "Policies 1 (policy 0) and 2 (policy 1) both apply to transport fuel in 2027 to 2028: "
        "their amounts add up."
    )


def test_lists_the_years_that_do_not_follow_each_other() -> None:
    every_year, twice = range(2026, 2031), range(2026, 2031, 4)

    (overlap,) = find_overlaps(_set(_tax(every_year, "heating_fuel"), _tax(twice, "heating_fuel")))

    assert "in 2026, 2030:" in overlap.description


@pytest.mark.parametrize(
    "policies",
    [
        (_tax(range(2026, 2028), *_ALL_FUELS),),
        (_tax(range(2026, 2028), "transport_fuel"), _tax(range(2026, 2028), "natural_gas")),
        (_tax(range(2026, 2028), *_ALL_FUELS), _tax(range(2028, 2030), *_ALL_FUELS)),
        (_tax(range(2026, 2028), *_ALL_FUELS), RebateParameters(rate_schedule={2026: 100.0})),
    ],
    ids=["one policy", "other fuels", "other years", "nothing in common"],
)
def test_says_nothing_when_nothing_is_shared(policies: tuple[PolicyParameters, ...]) -> None:
    assert find_overlaps(_set(*policies)) == ()


def test_covers_what_a_subsidy_pays_for() -> None:
    subsidy = SubsidyParameters(rate_schedule={2026: 1000.0}, eligible_categories=("heating_fuel",))

    (overlap,) = find_overlaps(_set(_tax(range(2026, 2027), "heating_fuel"), subsidy))

    assert overlap.categories == ("heating_fuel",)
    assert "in 2026:" in overlap.description


def test_two_policies_of_the_same_type_add_up_even_when_they_do_not_say_what_they_cover() -> None:
    twice = (RebateParameters(rate_schedule={2026: 100.0}), RebateParameters(rate_schedule={2026: 50.0}))

    (overlap,) = find_overlaps(_set(*twice))

    assert "are of the same type in 2026" in overlap.description


def test_a_file_with_two_taxes_opens(tmp_path: Path) -> None:
    path = tmp_path / "set.yaml"
    path.write_text(
        """
name: "Two taxes"
version: "1.0"
policies:
  - policy_type: carbon_tax
    policy: {rate_schedule: {2026: 50}, covered_categories: [transport_fuel]}
  - policy_type: carbon_tax
    policy: {rate_schedule: {2026: 60}, covered_categories: [transport_fuel]}
"""
    )

    assert len(find_overlaps(load_portfolio(path))) == 1
