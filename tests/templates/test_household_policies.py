# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The record of a type of policy: what follows a policy reads it, for a type that nobody foresaw too."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pytest

from reformlab import run_scenario
from reformlab.interfaces.api import ScenarioConfig, SimulationResult, compare_with_current_law
from reformlab.templates.household_policies import POLICIES, Column, HouseholdPolicy, Law, state_columns
from reformlab.templates.schema import CarbonTaxParameters, EnergyVoucherParameters, PolicyParameters
from reformlab.templates.sensitivity import Variant, concerning, household_sensitivity
from reformlab.text import Refusal, Text

_WORDS = Text("home aid", "aide au logement")
_POPULATION = "household_id,household_weight,income,carbon_emissions\n1,10,20000,2\n2,30,40000,3\n"


@dataclass(frozen=True)
class HomeAid(PolicyParameters, policy_type="test_home_aid"):
    """An aid of ``rate_schedule`` EUR a year for each household."""


def _aid(households: pa.Table, policy: HomeAid, year: int) -> tuple[pa.Table, dict[str, Any]]:
    given = pa.array([policy.rate_schedule[year]] * households.num_rows)
    after = pc.add(households["income"], given)
    return households.append_column("home_aid", given).append_column("disposable_income", after), {}


_LAW = Law(_WORDS, lambda years: HomeAid(dict.fromkeys(years, 20.0)), _WORDS, _WORDS)
_RECORD = HouseholdPolicy(_WORDS, _aid, _LAW, gives=Column("home_aid", _WORDS), depends_on=("incomes",))


@pytest.fixture()
def population(tmp_path: Path) -> Path:
    path = tmp_path / "mine.csv"
    path.write_text(_POPULATION, encoding="utf-8")
    return path


def _run(population: Path) -> SimulationResult:
    scenario = ScenarioConfig(
        "aid", {"rate_schedule": {2026: 50.0}}, 2026, 2026, population, policy_type="test_home_aid"
    )
    return compare_with_current_law(run_scenario(scenario), population_path=population)


def test_a_new_aid_is_compared_with_its_own_law(population: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(POLICIES, "test_home_aid", _RECORD)
    result = _run(population)

    assert result.panel_output is not None
    panel = result.panel_output.table
    effect = pc.subtract(panel["disposable_income"], panel["current_law_disposable_income"])
    assert effect.to_pylist() == [30, 30]
    # 40 households: the State gives 50 EUR to each one, and receives nothing
    budget = result.indicators("fiscal").table
    amounts = dict(zip(budget["metric"].to_pylist(), budget["value"].to_pylist(), strict=True))
    assert (amounts["revenue"], amounts["cost"]) == (0, 2000)


def test_its_range_is_not_the_one_of_a_tax(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(POLICIES, "test_home_aid", _RECORD)
    households = pa.table({"household_weight": [10.0, 30.0], "income": [20_000.0, 40_000.0]})
    aid, law = HomeAid({2026: 50.0}), HomeAid({2026: 20.0})
    central, richer = household_sensitivity(
        households, [aid], [2026], [Variant("richer", _WORDS, _WORDS)], reference=[law]
    )[2026]
    assert central.revenue == 0
    assert (central.paid, central.budget, central.mean_effect) == ({"test_home_aid": 2000}, -1200, 30)
    assert central.entitled_households is None
    assert richer.paid == {"test_home_aid": 2000}

    energy, incomes = Variant("e", _WORDS, _WORDS), Variant("i", _WORDS, _WORDS, data="other.parquet")
    assert concerning([energy, incomes], [aid]) == (incomes,)
    assert concerning([energy, incomes], [CarbonTaxParameters({2026: 1.0})]) == (energy,)
    assert concerning([energy, incomes], [aid, CarbonTaxParameters({2026: 1.0})]) == (energy, incomes)


def test_a_type_without_a_record_is_refused_and_never_taken_for_a_carbon_tax(population: Path) -> None:
    from reformlab.templates.current_law import law_in_force

    with pytest.raises(Refusal, match="carbon tax, energy voucher and targeted aid"):
        _run(population)
    with pytest.raises(Refusal, match="does not know the law in force .* 'test_home_aid'"):
        law_in_force(["carbon_tax", "test_home_aid"], [2026])


def test_a_formula_needs_a_law_and_a_policy_computed_elsewhere_has_neither() -> None:
    from reformlab.templates.current_law import law_in_force

    with pytest.raises(ValueError, match="without a law"):
        HouseholdPolicy(_WORDS, _aid)
    assert law_in_force(["tax_benefit"], [2019]) == ()
    laws = law_in_force(["energy_voucher", "carbon_tax", "carbon_tax"], [2026])
    assert [type(law) for law in laws] == [EnergyVoucherParameters, CarbonTaxParameters]


def test_the_columns_of_the_state_are_known_by_their_whole_name() -> None:
    names = [
        "carbon_tax", "energy_voucher_1_energy_voucher", "carbon_tax_0_carbon_tax",
        "carbon_tax_redistribution", "mean_tax", "land_tax", "old_voucher", "population_redistribution",
        "income_tax",
    ]  # fmt: skip
    received, paid = state_columns(names)
    assert received == {
        "carbon_tax": ["carbon_tax", "carbon_tax_0_carbon_tax"],
        "tax_benefit": ["income_tax"],
    }
    assert paid == {
        "carbon_tax": ["carbon_tax_redistribution"],
        "energy_voucher": ["energy_voucher_1_energy_voucher"],
    }
