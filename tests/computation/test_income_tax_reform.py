# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A reform of the French income tax: what is refused, then the real law (``-m integration``).

``fr-foyers-2019`` and the tax cut of 2020 are compared with the official figures. The gaps are those
of ``validation/income_tax_2020/result.md``: if one moves, the page is corrected, not the test alone.
"""

from __future__ import annotations

import io
import json
import runpy
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import fr_foyers_2019
import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps
from reformlab.computation import openfisca_api_adapter
from reformlab.computation.exceptions import ApiMappingError
from reformlab.computation.openfisca_api_adapter import OpenFiscaApiAdapter
from reformlab.computation.types import ComputationResult, PopulationData
from reformlab.interfaces.api import ScenarioConfig, create_adapter, resolve_policy
from reformlab.population.table import PopulationError
from reformlab.templates.exceptions import PolicyError
from reformlab.templates.packs import load_template
from reformlab.templates.portfolios.portfolio import PolicyPortfolio
from reformlab.templates.schema import CarbonTaxParameters, PolicyConfig, TaxBenefitParameters
from reformlab.templates.tax_benefit import TAX_PARAMETERS
from reformlab.text import Refusal
from tests.acceptance.test_screen_answers import FIXTURES, check_recorded_answers
from tests.assistant import ask
from tests.tax_households import STUDY, tax_households

_ROOT = Path(__file__).resolve().parents[2]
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
        (tax_households(situation=["divorced"] * 9), _CUT, 2019, "'divorced'.*single, couple, widowed"),
    ],
)
def test_what_a_population_cannot_show_is_refused(
    table: pa.Table, policy: Any, year: int, message: str
) -> None:
    with pytest.raises((ApiMappingError, PopulationError), match=message):
        _compute(create_adapter(), table, policy, year)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"rsa": 600}, "'rsa' cannot be changed.*who receives benefits.*first_rate"),
        ({"first_rate": 11}, "11 is out of bounds.*0.11 for 11%.*from 0 to 1"),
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
    with pytest.raises(Refusal, match="do not add up"):
        PolicyPortfolio("both", (cut, tax))


def test_the_source_of_a_template_is_that_of_its_own_values() -> None:
    def source(changes: dict[str, Any]) -> str:
        policy = resolve_policy(ScenarioConfig("income-tax-cut-2020", changes, 2019, 2019))
        assert isinstance(policy, TaxBenefitParameters)
        return policy.source

    assert source({}).startswith("Loi de finances pour 2020")
    assert source({"changes": {"first_rate": 0.10}}) == ""
    assert source({"changes": {"first_rate": 0.10}, "source": "a bill"}) == "a bill"


@pytest.fixture(scope="module")
def france() -> OpenFiscaApiAdapter:
    return create_adapter()


def test_the_cut_of_2020_gives_the_published_gain_of_each_family(france: OpenFiscaApiAdapter) -> None:
    """Within one euro, for the nine families of the report. In the default suite: this is the law itself."""
    result = _compute(france, tax_households()).output_fields
    gain = np.subtract(result["disposable_income"], result["current_law_disposable_income"])
    assert gain == pytest.approx([published for *_, published in STUDY["FAMILIES"]], abs=1)
    # The report also gives the tax of the second family, before and after
    before = result["income"][1].as_py() - result["current_law_disposable_income"][1].as_py()
    assert (round(before), round(result["income_tax"][1].as_py())) == (4137, 3251)


def test_the_losers_of_another_reform_are_real(france: OpenFiscaApiAdapter) -> None:
    """The recipe of fr-foyers-2019 says so: 12 % instead of 11 % in the cut of 2020 is enough."""
    one = {name: values[:1] for name, values in tax_households().to_pydict().items()}
    alone = pa.table(one | {"wages": [36000.0], "income": [32400.0], "tax_parts": [1.0]})

    def gain(first_rate: float) -> float:
        reform = TaxBenefitParameters(changes={**_CUT.changes, "first_rate": first_rate})
        result = _compute(france, alone, reform).output_fields
        with_reform, without = result["disposable_income"], result["current_law_disposable_income"]
        return float(with_reform[0].as_py() - without[0].as_py())

    # Less on the first band, and 30 % from 25,659 EUR instead of 27,794
    for first_rate, expected in ((0.11, 126), (0.12, -30)):
        saved = 0.14 * (27794 - 10064) - first_rate * (25659 - 10064) - 0.30 * (27794 - 25659)
        assert saved == pytest.approx(expected, abs=1)
        assert gain(first_rate) == pytest.approx(saved, abs=1)


@pytest.mark.integration
def test_each_column_of_a_tax_household_changes_its_tax_as_the_law_says(france: OpenFiscaApiAdapter) -> None:
    """One person with 36,000 EUR of wages, and one thing more on each line.

    The table gives the income and the parts of the law: if OpenFisca found others, it would be refused.
    """
    lines: list[dict[str, Any]] = [
        {},
        {"half_part_box": "L", "tax_parts": 1.5},
        {"children": 1, "tax_parts": 1.5},
        {"shared_children": 1, "tax_parts": 1.25},
        {"adult_children": 1, "tax_parts": 1.5},
        {"gifts": 1000.0},
        {"care_home": 12000.0},
        {"school_reduction": 153.0},
        {"overseas_reduction": 30},
        {"overseas_reduction": 40},
        {"flat_tax_income": 1000.0, "income": 33400.0},
    ]
    one = {name: values[0] for name, values in tax_households().to_pydict().items()}
    one |= dict.fromkeys(("gifts", "care_home", "school_reduction", "overseas_reduction"), 0.0)
    one |= {"wages": 36000.0, "income": 32400.0, "tax_parts": 1.0}
    table = pa.Table.from_pylist([one | line | {"household_id": i} for i, line in enumerate(lines)])
    result = _compute(france, table, TaxBenefitParameters()).output_fields

    tax = np.asarray(result["income_tax"])
    # 14 % from 10,064 to 27,794 EUR, then 30 %, on 90 % of the wages
    alone = 0.14 * (27794 - 10064) + 0.30 * (32400 - 27794)
    assert tax[0] == pytest.approx(alone, abs=1)
    saved = (tax[0] - tax).round()
    assert saved[5:8].tolist() == [660, 2500, 153]
    assert saved[8:10] == pytest.approx([0.3 * alone, 0.4 * alone], abs=1)
    assert saved[10] == -128  # 12.8 %, outside the scale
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


def test_two_requests_at_the_same_time_are_computed_one_after_the_other(
    france: OpenFiscaApiAdapter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In the same thread, which uses the same memory again. The real calculation, only watched."""
    compute, running, seen = openfisca_api_adapter._calculate, [], []

    def watched(*arguments: Any) -> Any:
        running.append(1)
        seen.append((len(running), threading.current_thread().name))
        time.sleep(0.2)  # longer than the other request needs to get here
        result = compute(*arguments)
        running.pop()
        return result

    monkeypatch.setattr(openfisca_api_adapter, "_calculate", watched)
    with ThreadPoolExecutor(2) as requests:
        first, second = requests.map(france.income_tax, [tax_households()] * 2)
    assert seen == [(1, "openfisca_0")] * 2
    assert first == second
    assert round(first["income_tax"][1].as_py()) == 4137


@pytest.mark.integration
def test_the_study_of_the_cut_of_2020_has_the_documented_gaps() -> None:
    """Winners, gains and tenths are within the tolerances set beforehand. The cost has its written gap."""
    figures = STUDY["figures"]()
    row = runpy.run_path(str(_ROOT / "validation" / "report.py"))["Figure"]
    written = (_ROOT / "validation/income_tax_2020/result.md").read_text(encoding="utf-8").splitlines()
    assert [row(*figure).row() for figure in figures] == written[-len(figures) :]
    assert [label.removeprefix("Law of 2019: ") for label, *_, how in figures if "**out of**" in how] == [
        "with a tax to pay, income under 15,000 EUR, million tax households",
        "with a tax to pay, income from 30,000 to 50,000 EUR, million tax households",
        "income tax, ours before tax credits, the published one after, billion EUR",
        "the same, incomes above 100,000 EUR, billion EUR",
    ]


@pytest.mark.integration
def test_a_user_simulates_the_cut_of_2020_and_reads_its_effects(api: TestClient) -> None:
    """What the screen sends (``income-tax-reform.test.tsx``) gives the same amounts as in the study."""
    sent = json.loads((FIXTURES / "reform-run.json").read_text(encoding="utf-8"))
    answer = api.post("/api/runs", json=sent)
    assert answer.status_code == 200, answer.text
    run_id = {"run_id": answer.json()["run_id"]}

    effects = api.post("/api/indicators/effects", json=run_id).json()
    about, data = effects["metadata"], effects["data"]
    assert (about["unit"], about["tenths_by"], about["compared_with"]) == (
        "tax_household",
        "income_per_part",
        "tax_law",
    )
    cost, winners = -data["budget"][0], data["winners"][0]
    assert about["official_cost"]["amount"] == 5_040e6
    assert about["official_cost"]["losers"]["en"].startswith("Not real")
    assert about["official_cost"]["gap"] == pytest.approx(cost / 5_040e6 - 1)
    assert cost == pytest.approx(5_040e6 * 1.094, rel=0.001)  # 9.4 % above the report
    assert winners == pytest.approx(16.877e6, rel=0.10)
    assert cost / winners == pytest.approx(303, rel=0.10)
    assert data["losers"][0] < 0.005 * data["households"][0]
    assert data["decile"] == list(range(11))
    # Those who pay no tax gain nothing. The gain is the largest just above the middle
    assert data["mean_effect"][1] == pytest.approx(0, abs=1)
    assert int(np.argmax(data["mean_effect"][1:])) + 1 in (7, 8)

    answer = api.post("/api/indicators/sensitivity", json=run_id)
    assert answer.status_code == 200, answer.text
    costs = dict(zip(answer.json()["data"]["variant"], answer.json()["data"]["budget"], strict=True))
    assert -costs.pop("central") == pytest.approx(cost)
    assert min(costs, key=lambda name: -costs[name]) == "same_incomes"
    assert -min(costs.values()) == pytest.approx(5_585e6, rel=0.001)
    assert -max(costs.values()) == pytest.approx(5_194e6, rel=0.001)
    check_recorded_answers(api, "reform-answers.json", run_id["run_id"])


@pytest.mark.integration
def test_an_assistant_tries_the_cut_of_2020_and_compares_it_with_the_official_cost(api: TestClient) -> None:
    cut = {"policy": "income-tax-cut-2020", "name": "cut"}
    tried = {"cut.changes.first_rate": [0.11, 0.12], "cut.changes.second_threshold": [25659]}
    study = {"population": "fr-foyers-2019", "policies": [cut], "start_year": 2019, "vary": tried}
    answer = ask("simulate", **study)

    voted, other = answer["runs"]
    cost, lowest, highest = (-amount for amount in voted["budget"])
    assert cost == pytest.approx(5_040 * 1.094, rel=0.001)  # million EUR, 9.4 % above the report
    assert highest < cost < lowest
    assert voted["official_cost"]["million_eur"] == 5_040
    assert voted["official_cost"]["gap_of_our_result"] == "+9%"
    assert -other["budget"][0] < cost and "official_cost" not in other

    # Tax households are never called households
    assert (answer["unit"], answer["tenths_by"]) == ("tax_households", "income_per_part")
    everyone = ask("read_run", run_id=voted["run_id"])["all_tax_households"]["2019"]
    assert everyone["tax_households"] == pytest.approx(39.3e6, rel=0.01)
    assert everyone["mean_gain"] == pytest.approx(303, rel=0.10)
    explained = ask("explain_run", run_id=voted["run_id"])
    assert all(isinstance(limit, str) for limit in answer["limits"] + explained["limits"])
    assert all(len({*said["limits"]}) == len(said["limits"]) for said in (answer, explained))
    assert explained["assumptions"]["comparison_point"]["changes"][0]["in_force"] == 0.14


@pytest.mark.integration
def test_a_reform_saved_by_a_user_runs_on_their_own_table(api: TestClient) -> None:
    """The nine families, sent as a file, gain the published amounts together."""
    table = io.BytesIO()
    pa_csv.write_csv(tax_households(), table)
    file = {"file": ("families.csv", table.getvalue())}
    population = api.post("/api/populations/upload", files=file).json()["id"]
    detail = api.get("/api/templates/income-tax-cut-2020").json()["default_policy"]
    policy = {"name": "cut", "policy_type": "tax_benefit", "extra_params": {"changes": detail["changes"]}}
    saved = api.post("/api/portfolios", json={"name": "mine", "policies": [policy]})
    assert saved.status_code == 201, saved.text

    run = {"population_id": population, "start_year": 2019, "end_year": 2019}
    published = sum(gain for *_, gain in STUDY["FAMILIES"])
    for choice in ({"portfolio_name": "mine"}, {"template_name": "income-tax-cut-2020"}):
        answer = api.post("/api/runs", json=run | choice)
        assert answer.status_code == 200, answer.text
        effects = api.post("/api/indicators/effects", json={"run_id": answer.json()["run_id"]}).json()
        assert -effects["data"]["budget"][0] == pytest.approx(published, abs=1)


def test_an_income_that_does_not_follow_from_the_declaration_is_refused_at_upload(
    api: TestClient, france: OpenFiscaApiAdapter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(deps, "_adapter", france)  # OpenFisca is loaded once for this file
    for column, value, right in (("income", 20_000.0, "21,600.00"), ("tax_parts", 1.5, "1.00")):
        table = io.BytesIO()
        cells = [value, *tax_households()[column].to_pylist()[1:]]
        pa_csv.write_csv(tax_households(**{column: cells}), table)
        answer = api.post("/api/populations/upload", files={"file": ("mine.csv", table.getvalue())})
        assert answer.status_code == 422, answer.text
        assert f"give {right} with the law of 2019" in answer.json()["why"]["en"]


def test_the_example_of_the_page_about_tables_agrees_with_the_law(
    api: TestClient, france: OpenFiscaApiAdapter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(deps, "_adapter", france)
    page = Path(__file__).resolve().parents[2] / "docs/src/content/docs/your-own-table.mdx"
    example = page.read_text(encoding="utf-8").split("```csv\n")[2].split("```")[0]
    answer = api.post("/api/populations/upload", files={"file": ("mine.csv", example)})
    assert (answer.status_code, answer.json().get("warnings")) == (200, []), answer.text


@pytest.mark.integration
def test_the_shipped_tax_households_are_what_their_builder_produces(tmp_path: Path) -> None:
    fr_foyers_2019.main(tmp_path)
    for path in tmp_path.iterdir():
        assert path.read_bytes() == (fr_foyers_2019.FOLDER / path.name).read_bytes(), path.name
