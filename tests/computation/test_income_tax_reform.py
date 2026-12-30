# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A reform of the French income tax: what is refused, then the real law (``-m integration``)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pyarrow as pa
import pytest

from reformlab.computation.exceptions import ApiMappingError
from reformlab.computation.openfisca_api_adapter import OpenFiscaApiAdapter
from reformlab.computation.types import ComputationResult, PopulationData
from reformlab.interfaces.api import ScenarioConfig, create_adapter, resolve_policy
from reformlab.templates.exceptions import PolicyError
from reformlab.templates.packs import load_template
from reformlab.templates.portfolios.portfolio import PolicyPortfolio
from reformlab.templates.schema import CarbonTaxParameters, PolicyConfig, TaxBenefitParameters
from reformlab.templates.tax_benefit import TAX_PARAMETERS
from tests.tax_households import FAMILIES, tax_households

_CUT = load_template("income-tax-cut-2020").policy
_HOUSEHOLDS = pa.table({"household_id": [1], "income": [30_000.0], "carbon_emissions": [2.0]})


def _compute(
    adapter: OpenFiscaApiAdapter, table: pa.Table, policy: Any = _CUT, year: int = 2019
) -> ComputationResult:
    return adapter.compute(PopulationData.from_table(table), PolicyConfig(policy=policy, name="reform"), year)


@pytest.mark.parametrize(
    ("table", "policy", "year", "message"),
    [
        (_HOUSEHOLDS, _CUT, 2019, "Choose a population of tax households"),
        (tax_households(), CarbonTaxParameters(rate_schedule={2019: 44.6}), 2019, "not the fuels they burn"),
        (tax_households(), _CUT, 2026, "The income tax of 2026 is not simulated"),
        (tax_households(situation=["divorced"] * 7), _CUT, 2019, "'divorced'.*single, couple, widowed"),
    ],
)
def test_what_a_population_cannot_show_is_refused(
    table: pa.Table, policy: Any, year: int, message: str
) -> None:
    with pytest.raises(ApiMappingError, match=message):
        _compute(create_adapter(), table, policy, year)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"rsa": 600}, "'rsa' cannot be changed.*who receives benefits.*first_rate"),
        ({"first_rate": 11}, "11 is out of bounds.*0.11 for 11 %.*from 0 to 1"),
        ({"second_threshold": 9000}, "from 20000 to 50000"),
        ({"first_rate": float("nan")}, "nan is out of bounds"),
    ],
)
def test_a_parameter_out_of_the_list_or_of_its_bounds_is_refused(
    changes: dict[str, float], message: str
) -> None:
    with pytest.raises(PolicyError, match=message):
        TaxBenefitParameters(changes=changes)


def test_a_reform_is_not_put_with_another_policy() -> None:
    tax = PolicyConfig(policy=CarbonTaxParameters(rate_schedule={2019: 44.6}), name="tax")
    cut = PolicyConfig(policy=_CUT, name="cut")
    assert PolicyPortfolio("alone", (cut,)).policy_count == 1
    with pytest.raises(PolicyError, match="their effects do not add up"):
        PolicyPortfolio("both", (cut, tax))


def test_the_source_of_a_template_is_that_of_its_own_values() -> None:
    def source(changes: dict[str, Any]) -> str:
        policy = resolve_policy(ScenarioConfig("income-tax-cut-2020", changes, 2019, 2019))
        assert isinstance(policy, TaxBenefitParameters)
        return policy.source

    assert source({}).startswith("Finance law for 2020")
    assert source({"changes": {"first_rate": 0.10}}) == ""
    assert source({"changes": {"first_rate": 0.10}, "source": "a bill"}) == "a bill"


@pytest.fixture(scope="module")
def france() -> OpenFiscaApiAdapter:
    return create_adapter()


@pytest.mark.integration
def test_the_cut_of_2020_gives_the_published_gain_of_each_family(france: OpenFiscaApiAdapter) -> None:
    """To the euro, for the seven families of the report."""
    result = _compute(france, tax_households()).output_fields
    gain = np.subtract(result["disposable_income"], result["current_law_disposable_income"])
    assert gain.round().tolist() == [published for *_, published in FAMILIES]
    # The report also gives the tax of the second family, before and after
    before = result["income"][1].as_py() - result["current_law_disposable_income"][1].as_py()
    assert (round(before), round(result["income_tax"][1].as_py())) == (4137, 3251)


@pytest.mark.integration
def test_each_column_of_a_tax_household_changes_its_tax_as_the_law_says(france: OpenFiscaApiAdapter) -> None:
    """One person with 36,000 EUR of wages, and one thing more on each line."""
    lines: list[dict[str, Any]] = [
        {},
        {"half_part_box": "L"},
        {"children": 1},
        {"shared_children": 1},
        {"adult_children": 1},
        {"gifts": 1000.0},
        {"care_home": 12000.0},
        {"school_reduction": 153.0},
        {"overseas_reduction": 30},
        {"overseas_reduction": 40},
        {"flat_tax_income": 1000.0},
    ]
    one = {name: values[0] for name, values in tax_households().to_pydict().items()}
    one |= dict.fromkeys(("gifts", "care_home", "school_reduction", "overseas_reduction"), 0.0)
    one["wages"] = 36000.0
    table = pa.Table.from_pylist([one | line | {"household_id": i} for i, line in enumerate(lines)])
    result = _compute(france, table, TaxBenefitParameters()).output_fields

    assert result["tax_parts"].to_pylist() == [1, 1.5, 1.5, 1.25, 1.5, 1, 1, 1, 1, 1, 1]
    tax = np.asarray(result["income_tax"])
    # 14 % from 10,064 to 27,794 EUR, then 30 %, on 90 % of the wages
    alone = 0.14 * (27794 - 10064) + 0.30 * (32400 - 27794)
    assert tax[0] == pytest.approx(alone, abs=1)
    saved = (tax[0] - tax).round()
    assert saved[5:8].tolist() == [660, 2500, 153]
    assert saved[8:10] == pytest.approx([0.3 * alone, 0.4 * alone], abs=1)
    assert saved[10] == -128  # 12.8 %, outside the scale
    assert result["income"][10].as_py() == pytest.approx(result["income"][0].as_py() + 1000)
    # Without a change, nobody gains or loses
    assert result["disposable_income"] == result["current_law_disposable_income"]


@pytest.mark.integration
def test_the_values_in_force_are_those_of_the_law(france: OpenFiscaApiAdapter) -> None:
    law = france._system().parameters("2019-01-01").impot_revenu
    scale, others = law.bareme_ir_depuis_1945.bareme, law.calcul_impot_revenu.plaf_qf
    bands = [value for band in zip(scale.thresholds[1:], scale.rates[1:], strict=True) for value in band]
    discount = [others.decote.seuil_celib, others.decote.seuil_couple, others.decote.taux]
    assert [parameter.in_force for parameter in TAX_PARAMETERS.values()] == pytest.approx(
        [*bands, *discount, others.reduction_ss_condition_revenus.taux]
    )
