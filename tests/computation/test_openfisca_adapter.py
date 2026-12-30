# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The computation engine, on a tiny country then on the real French system (``-m integration``)."""

from __future__ import annotations

import re
import sys
from types import ModuleType
from typing import Any

import pyarrow as pa
import pytest

pytest.importorskip("openfisca_core")

from openfisca_core.entities import Entity, GroupEntity
from openfisca_core.holders import set_input_divide_by_period
from openfisca_core.periods import DateUnit
from openfisca_core.populations import ADD
from openfisca_core.taxbenefitsystems import TaxBenefitSystem
from openfisca_core.variables import Variable

from reformlab.computation.exceptions import ApiMappingError, EngineNotInstalledError
from reformlab.computation.openfisca_api_adapter import OpenFiscaApiAdapter
from reformlab.computation.types import ComputationResult, PopulationData
from reformlab.templates.schema import CarbonTaxParameters, PolicyConfig, PolicyParameters, SubsidyParameters

_CURRENT_LAW = PolicyConfig(policy=PolicyParameters(rate_schedule={}), name="current law")


def _compute(
    adapter: OpenFiscaApiAdapter, year: int = 2024, **tables: dict[str, list[Any]]
) -> ComputationResult:
    population = PopulationData(tables={name: pa.table(columns) for name, columns in tables.items()})
    return adapter.compute(population, _CURRENT_LAW, year)


# A country with persons and households, and three variables


_PERSON = Entity("person", "persons", "", "")
_HOME = GroupEntity("home", "homes", "", "", roles=[{"key": "adult", "plural": "adults"}, {"key": "child"}])


class wage(Variable):
    value_type = float
    entity = _PERSON
    definition_period = DateUnit.MONTH
    set_input = set_input_divide_by_period


class rent(Variable):
    value_type = float
    entity = _HOME
    definition_period = DateUnit.YEAR


class left_over(Variable):
    value_type = float
    entity = _HOME
    definition_period = DateUnit.YEAR

    def formula(home: Any, period: Any) -> Any:  # noqa: N805
        wages = home.members("wage", period, options=[ADD])
        return home.sum(wages, role=_HOME.ADULT) - home("rent", period)


@pytest.fixture
def country(monkeypatch: pytest.MonkeyPatch) -> str:
    class TinySystem(TaxBenefitSystem):
        def __init__(self) -> None:
            super().__init__([_PERSON, _HOME])
            self.add_variables(wage, rent, left_over)

    module = ModuleType("tiny_country")
    module.CountryTaxBenefitSystem = TinySystem  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "tiny_country", module)
    return "tiny_country"


def _tiny(country: str, *outputs: str) -> OpenFiscaApiAdapter:
    return OpenFiscaApiAdapter(country_package=country, output_variables=outputs or ("left_over",))


def test_persons_are_grouped_by_role_and_groups_matched_by_identifier(country: str) -> None:
    """Homes come out in the order of their identifiers, whatever the order of both tables."""
    result = _compute(
        _tiny(country, "wage", "left_over"),
        person={
            "wage": [1200.0, 2400.0, 600.0, 1200.0],
            "home_id": ["b", "a", "a", "a"],
            "home_role": ["adults", "adults", "child", "adults"],
        },
        homes={"home_id": ["b", "a"], "rent": [100.0, 700.0]},
    )

    assert result.entity_tables["homes"].to_pydict() == {"left_over": [3600.0 - 700.0, 1200.0 - 100.0]}
    # The amount given for a year is spread over its months, then added up
    assert result.output_fields.to_pydict() == {"wage": [1200.0, 2400.0, 600.0, 1200.0]}
    assert result.metadata == {"source": "api", "policy_name": "current law", "country_package": country}


def test_without_groups_each_person_lives_alone(country: str) -> None:
    result = _compute(_tiny(country), persons={"wage": [1200.0, 2400.0]})
    assert result.output_fields.to_pydict() == {"left_over": [1200.0, 2400.0]}


@pytest.mark.parametrize(
    ("tables", "message"),
    [
        ({"person": {"wage": [1.0]}, "car": {"age": [3]}}, "car is not a kind of entity"),
        ({"home": {"rent": [1.0]}}, "only has home"),
        ({"person": {"wage": [1.0]}, "home": {"rent": [1.0]}}, "nothing says to which home"),
        ({"person": {"wage": [1.0], "home_id": [1]}}, "has no home_role"),
        ({"person": {"home_id": [1, None], "home_role": ["adults", "child"]}}, "row 1 has home_id=None"),
        ({"person": {"home_id": [1, 1], "home_role": ["adults", "cat"]}}, "roles are adults, child"),
        ({"person": {"home_id": [1, 1], "home_role": ["adults", None]}}, "home_role=None"),
    ],
)
def test_an_unusable_population_is_refused(country: str, tables: dict[str, Any], message: str) -> None:
    with pytest.raises(ApiMappingError, match=message):
        _compute(_tiny(country), **tables)


@pytest.mark.parametrize("home", [{"rent": [1.0]}, {"home_id": [2]}, {"home_id": [1, 1]}])
def test_a_table_of_groups_must_have_each_group_once(country: str, home: dict[str, Any]) -> None:
    with pytest.raises(ApiMappingError, match="home does not match the persons"):
        _compute(_tiny(country), person={"home_id": [1], "home_role": ["adults"]}, home=home)


def test_an_unknown_output_variable_is_refused_with_a_suggestion(country: str) -> None:
    with pytest.raises(ApiMappingError, match="did you mean wage"):
        _compute(_tiny(country, "wages"), person={"wage": [1.0]})
    with pytest.raises(ApiMappingError, match="nothing to compute"):
        OpenFiscaApiAdapter(country_package=country, output_variables=())


def test_a_policy_that_openfisca_would_ignore_is_refused(country: str) -> None:
    persons = PopulationData(tables={"person": pa.table({"wage": [1.0]})})
    policy = PolicyConfig(policy=CarbonTaxParameters(rate_schedule={2024: 50.0}), name="tax")
    with pytest.raises(ApiMappingError, match="'tax' would have no effect"):
        _tiny(country).compute(persons, policy, 2024)


def test_only_a_carbon_tax_runs_on_households(country: str) -> None:
    households = PopulationData.from_table(
        pa.table({"household_id": [1], "income": [30_000.0], "carbon_emissions": [2.0]})
    )
    tax = CarbonTaxParameters(
        rate_schedule={2024: 50.0}, covered_categories=("transport_fuel", "heating_fuel", "natural_gas")
    )
    adapter = _tiny(country)
    result = adapter.compute(households, PolicyConfig(policy=tax, name="tax"), 2024)
    assert result.output_fields["carbon_tax"].to_pylist() == [100.0]
    assert result.metadata["source"] == "household_formula"
    assert "taxed_emissions" in result.metadata["assumptions"]

    with pytest.raises(ApiMappingError, match="no rate for 2025"):
        adapter.compute(households, PolicyConfig(policy=tax, name="tax"), 2025)
    subsidy = PolicyConfig(policy=SubsidyParameters(rate_schedule={2024: 50.0}), name="aid")
    with pytest.raises(ApiMappingError, match="cannot be simulated on a population with one row"):
        adapter.compute(households, subsidy, 2024)


@pytest.mark.parametrize("year", [0, -2024, 24, 20245])
def test_a_period_is_a_year(country: str, year: int) -> None:
    with pytest.raises(ApiMappingError, match="not a year with 4 digits"):
        _compute(_tiny(country), year, person={"wage": [1.0]})


def test_the_version_is_also_that_of_the_law(country: str) -> None:
    france = OpenFiscaApiAdapter(country_package="openfisca_france", output_variables=("wage",))
    assert re.fullmatch(r"openfisca-core [\d.]+, openfisca-france [\d.]+", france.version())
    assert re.fullmatch(r"openfisca-core [\d.]+", _tiny(country).version())


def test_a_country_that_is_not_installed() -> None:
    adapter = OpenFiscaApiAdapter(country_package="openfisca_atlantis", output_variables=("wage",))
    with pytest.raises(EngineNotInstalledError, match="openfisca_atlantis is not installed"):
        _compute(adapter, person={"wage": [1.0]})


# The real French system. Tax amounts computed with openfisca-france 175.0.18 and
# openfisca-core 44.2.2 on 28 February and 2 March 2026, for the income of 2024.
# openfisca-france 177.1.10 gives the same within 50 cents.


_TAX = "impot_revenu_restant_a_payer"  # negative: the household pays


@pytest.fixture(scope="module")
def france() -> OpenFiscaApiAdapter:
    pytest.importorskip("openfisca_france")
    return OpenFiscaApiAdapter(output_variables=("salaire_net", _TAX, "revenu_disponible"))


def _family(*children: int) -> dict[str, list[Any]]:
    """Return who belongs together in a couple with children of these ages."""
    n = len(children)
    return {
        "age": [40, 38, *children],
        "famille_id": [0] * (2 + n),
        "famille_role": ["parents"] * 2 + ["enfants"] * n,
        "foyer_fiscal_id": [0] * (2 + n),
        "foyer_fiscal_role": ["declarants"] * 2 + ["personnes_a_charge"] * n,
        "menage_id": [0] * (2 + n),
        "menage_role": ["personne_de_reference", "conjoint"] + ["enfants"] * n,
    }


@pytest.mark.integration
def test_income_tax_of_single_persons(france: OpenFiscaApiAdapter) -> None:
    expected = {
        0.0: 0.0,
        15_000.0: 0.0,
        20_000.0: -150.0,
        30_000.0: -1_588.0,
        50_000.0: -6_665.0,
        75_000.0: -13_415.0,
        100_000.0: -20_845.0,
    }
    result = _compute(france, individu={"salaire_imposable": list(expected)})
    taxes = result.entity_tables["foyers_fiscaux"][_TAX].to_pylist()
    assert taxes == pytest.approx(list(expected.values()), abs=0.5)


@pytest.mark.integration
@pytest.mark.parametrize(
    ("wages", "children", "expected"),
    [
        ((30_000.0, 25_000.0), (), -2_765.0),
        ((40_000.0, 30_000.0), (), -5_231.0),
        ((40_000.0, 30_000.0), (10,), -3_768.0),
        ((40_000.0, 30_000.0), (10, 8), -3_085.0),
    ],
)
def test_income_tax_of_families(
    france: OpenFiscaApiAdapter, wages: tuple[float, float], children: tuple[int, ...], expected: float
) -> None:
    taxable = [*wages, *(0.0 for _ in children)]
    result = _compute(france, individu={"salaire_imposable": taxable, **_family(*children)})
    assert result.entity_tables["foyers_fiscaux"][_TAX].to_pylist() == pytest.approx([expected], abs=0.5)


@pytest.mark.integration
def test_each_entity_has_its_own_table(france: OpenFiscaApiAdapter) -> None:
    result = _compute(france, individu={"salaire_de_base": [40_000.0, 30_000.0, 0.0], **_family(10)})

    assert {name: table.num_rows for name, table in result.entity_tables.items()} == {
        "individus": 3,
        "foyers_fiscaux": 1,
        "menages": 1,
    }
    first, second, child = result.output_fields["salaire_net"].to_pylist()
    assert 30_000 < first < 33_000 and 22_000 < second < 25_000 and child == 0
    (tax,), (income,) = (
        result.entity_tables[name][column].to_pylist()
        for name, column in (("foyers_fiscaux", _TAX), ("menages", "revenu_disponible"))
    )
    assert tax < 0 < income < 70_000
