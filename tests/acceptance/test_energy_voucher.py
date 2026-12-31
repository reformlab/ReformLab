# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The energy voucher on the real server: alone, with a carbon tax, compared with the law, and refused."""

from __future__ import annotations

from collections.abc import Sequence
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps
from reformlab.server.routes.indicators import _about_vouchers

# Ten thousand households. Their vouchers, read by hand in the scale of 2025: 194, 176, 76 and 0 EUR
_TABLE = """\
household_id,household_weight,income,energy_transport_fuel,energy_transport_diesel,energy_natural_gas,tax_income,tax_units
1,4000,9000,0,0,0,5000,1
2,3000,20000,500,0,0,12000,1.8
3,2000,38000,0,800,900,22000,2.1
4,1000,80000,900,900,0,70000,1.5
"""
_FUELS = {"covered_categories": ["transport_fuel", "heating_fuel", "natural_gas"]}
_PAID_BACK = {"extra_params": {"redistribution_type": "lump_sum"}}  # equally, to every household


def _voucher(times: float = 1, **changes: float) -> dict[str, Any]:
    policy = {"name": "voucher", "policy_type": "energy_voucher", "rate_schedule": {"2026": times}}
    return {**policy, "extra_params": {"changes": changes}}


def _tax(rate: float) -> dict[str, Any]:
    return {"name": "tax", "policy_type": "carbon_tax", "rate_schedule": {"2026": rate}, **_FUELS}


@pytest.fixture()
def table(api: TestClient) -> str:
    answer = api.post("/api/populations/upload", files={"file": ("mine.csv", _TABLE.encode())})
    assert answer.status_code == 200, answer.text
    return str(answer.json()["id"])


def _ask(api: TestClient, population: str, *policies: dict[str, Any], **request: Any) -> Any:
    years = {"start_year": 2026, "end_year": 2026}
    body = {"policies": list(policies), "population_id": population, **years, **request}
    return api.post("/api/runs", json=body)


def _view(api: TestClient, run_id: str, view: str, by: Sequence[str] = ()) -> dict[str, Any]:
    answer = api.post("/api/views", json={"run_id": run_id, "view": view, "by": [*by]})
    assert answer.status_code == 200, answer.text
    return dict(answer.json())


def _run(api: TestClient, population: str, *policies: dict[str, Any], **request: Any) -> str:
    answer = _ask(api, population, *policies, **request)
    assert answer.status_code == 200, answer.text
    return str(answer.json()["run_id"])


def _effects(api: TestClient, run_id: str) -> dict[str, Any]:
    answer = api.post("/api/indicators/effects", json={"run_id": run_id})
    assert answer.status_code == 200, answer.text
    return dict(answer.json())


def _changes(run_id: str) -> list[float]:
    """Return what the run changes for each household."""
    result = deps.get_result_cache().get(run_id)
    assert result is not None and result.panel_output is not None
    panel = result.panel_output.table
    law = "current_law_disposable_income"
    before = law if law in panel.column_names else "income"
    columns = (panel[name].to_pylist() for name in ("disposable_income", before))
    return [after - before for after, before in zip(*columns, strict=True)]


def test_doubling_every_voucher_costs_what_they_cost_today(api: TestClient, table: str) -> None:
    run_id = _run(api, table, _voucher(2))
    effects = _effects(api, run_id)

    today = 4000 * 194 + 3000 * 176 + 2000 * 76
    assert effects["data"]["spending"][0] == 2 * today
    assert effects["data"]["budget"][0] == -today  # compared with the voucher in force
    assert effects["data"]["entitled"][0] == 9000
    assert _changes(run_id) == [194, 176, 76, 0]
    assert effects["metadata"]["compared_with"] == "current_law"
    assert effects["metadata"]["current_law_rate"] is None  # no carbon tax in this run
    assert effects["metadata"]["policy_types"] == ["energy_voucher"]
    assert set(effects["data"]["revenue"]) == {None}  # no tax, which is not a tax of 0


def test_the_voucher_in_force_changes_nothing(api: TestClient, table: str) -> None:
    assert _changes(_run(api, table, _voucher())) == [0, 0, 0, 0]
    alone = _run(api, table, _voucher(), compare_with="none")
    assert _changes(alone) == [194, 176, 76, 0]


def test_other_ceilings_help_other_households(api: TestClient, table: str) -> None:
    raised = _voucher(ceiling_3=11000, ceiling_4=20000)
    # The third one goes from the last band to the one before: 126 EUR instead of 76
    assert _changes(_run(api, table, raised)) == [0, 0, 50, 0]


def test_a_tax_and_a_voucher_together_change_what_each_changes_alone(api: TestClient, table: str) -> None:
    tax, voucher = _tax(100), _voucher(2)
    for compare_with in ("current_law", "none"):
        both, first, second = (
            _changes(_run(api, table, *policies, compare_with=compare_with))
            for policies in ((tax, voucher), (tax,), (voucher,))
        )
        assert both == pytest.approx([a + b for a, b in zip(first, second, strict=True)])
        assert min(both) < 0 < max(both)


def test_the_carbon_tax_does_not_change_when_a_voucher_is_added(api: TestClient, table: str) -> None:
    revenue = [_effects(api, _run(api, table, *policies))["data"]["revenue"][0] for policies in (
        (_tax(100),), (_tax(100), _voucher()), (_voucher(), _tax(100))
    )]  # fmt: skip
    assert revenue == pytest.approx([revenue[0]] * 3)
    assert revenue[0] > 0


def test_what_each_policy_pays_to_households_is_told_apart(api: TestClient, table: str) -> None:
    vouchers = 4000 * 194 + 3000 * 176 + 2000 * 76
    kept, given = _tax(100), _tax(100) | _PAID_BACK
    collected = _effects(api, _run(api, table, kept))["data"]["revenue"][0]
    for policies, payments in (
        ((kept,), {}),
        ((kept, _voucher()), {"paid_energy_voucher": vouchers}),
        ((given,), {"paid_carbon_tax": collected}),
        ((given, _voucher(2)), {"paid_carbon_tax": collected, "paid_energy_voucher": 2 * vouchers}),
        ((given, given), {"paid_carbon_tax": 2 * collected}),
        ((_voucher(0),), {"paid_energy_voucher": 0}),
    ):
        run_id = _run(api, table, *policies, compare_with="none")
        effects = _effects(api, run_id)
        data = effects["data"]
        named = [payment["column"] for payment in effects["metadata"]["payments"]]
        assert named == [name for name in data if name.startswith("paid_")] == [*payments]
        assert {name: data[name][0] for name in named} == pytest.approx(payments)
        assert data["spending"][0] == (pytest.approx(sum(payments.values())) if payments else None)
        # Compared with none of them, the State gains what it collects minus what it pays
        balance = (data["revenue"][0] or 0) - sum(payments.values())
        assert data["budget"][0] == pytest.approx(balance, abs=0.01)
        # The chart of the State budget has one bar for each, and they add up
        chart = _view(api, run_id, "budget")
        assert chart["metadata"]["payments"] == effects["metadata"]["payments"]
        bars = {name: amount for name, (amount,) in chart["data"].items() if name != "year"}
        assert {name: -bars[name] for name in named} == pytest.approx(payments)
        change = bars.pop("change")
        assert change == data["budget"][0] and chart["metadata"]["replaced"] == []
        assert sum(bars.values()) == pytest.approx(change, abs=0.01)


_TAX_TODAY, _VOUCHER_TODAY = {"replaced_carbon_tax": -4.79}, {"replaced_energy_voucher": 0.76}


def test_the_chart_of_the_state_budget_sets_a_tax_and_a_voucher_against_those_of_today(
    api: TestClient,
) -> None:
    """In billions of EUR: 4.79 of tax that the State already receives, and 0.76 of vouchers that it pays."""
    given = _tax(100) | _PAID_BACK
    for policies, expected in (
        ((given, _voucher()), {"received": 10.73, "paid_carbon_tax": -10.73, "paid_energy_voucher": -0.76,
                               **_TAX_TODAY, **_VOUCHER_TODAY, "change": -4.79}),
        ((given,), {"received": 10.73, "paid_carbon_tax": -10.73, **_TAX_TODAY, "change": -4.79}),
        ((_voucher(),), {"received": 0, "paid_energy_voucher": -0.76, **_VOUCHER_TODAY, "change": 0}),
        ((_voucher(2),), {"received": 0, "paid_energy_voucher": -1.53, **_VOUCHER_TODAY, "change": -0.76}),
    ):  # fmt: skip
        data = _view(api, _run(api, "fr-types-2019", *policies), "budget")["data"]
        bars = {name: amount / 1e9 for name, (amount,) in data.items() if name != "year"}
        assert bars == pytest.approx(expected, abs=0.01)
        assert sum(bars.values()) == pytest.approx(2 * bars["change"], abs=1e-9)


def test_the_table_under_the_chart_says_how_many_are_entitled_and_how_many_lose(
    api: TestClient, table: str
) -> None:
    run_id = _run(api, table, _voucher(0.5))
    everyone = _effects(api, run_id)["data"]
    assert everyone["entitled"][0] == 9000
    by_year = _view(api, run_id, "means", by=["year"])["data"]
    assert by_year["entitled"] == pytest.approx([100 * 9000 / everyone["households"][0]])
    assert by_year["losers"] == by_year["entitled"]  # half a voucher: all those who have one lose
    assert "entitled" not in _view(api, _run(api, table, _tax(100)), "means", by=["year"])["data"]


def test_the_record_says_the_law_and_what_is_not_counted(api: TestClient, table: str) -> None:
    result = deps.get_result_cache().get(_run(api, table, _tax(100), _voucher(2)))
    assert result is not None
    recorded = {entry["key"]: entry for entry in result.manifest.assumptions}

    law = recorded["comparison_point"]
    tax, voucher = (law["value"]["laws"][type_]["policy"] for type_ in ("carbon_tax", "energy_voucher"))
    assert tax["rate_schedule"]["2026"] == 44.6
    assert (voucher["rate_schedule"]["2026"], voucher["changes"]["ceiling_4"]) == (1, 11000)
    assert "service-public.gouv.fr/particuliers/vosdroits/F33667" in law["source"]["fr"]
    assert "Every household entitled" in str(recorded["energy_voucher.take_up"]["value"])


def test_a_population_that_does_not_say_who_is_entitled_is_refused(api: TestClient) -> None:
    answer = _ask(api, "fr-deciles-2017", _voucher())

    assert answer.status_code == 422, answer.text
    assert "tax_income" in answer.json()["why"]["en"] and "tax_income" in answer.json()["why"]["fr"]
    assert "Ménages français en 1\u00a0680 types, 2019" in answer.json()["fix"]["fr"]


def test_an_income_tax_and_a_voucher_are_not_simulated_together(api: TestClient) -> None:
    cut = {"name": "cut", "policy_type": "tax_benefit", "extra_params": {"changes": {"first_rate": 0.11}}}
    answer = _ask(api, "fr-foyers-2019", cut, _voucher())

    assert answer.status_code == 422, answer.text
    assert "foyers fiscaux" in answer.json()["why"]["fr"]


def test_two_vouchers_are_not_simulated_together(api: TestClient, table: str) -> None:
    answer = _ask(api, table, _voucher(), _voucher(2))

    assert answer.status_code == 422, answer.text
    assert "one energy voucher" in answer.json()["what"]["en"]


def test_a_table_with_one_of_the_two_columns_is_refused(api: TestClient) -> None:
    rows = [line.rsplit(",", 1)[0] for line in _TABLE.splitlines()]
    answer = api.post("/api/populations/upload", files={"file": ("mine.csv", "\n".join(rows).encode())})

    assert answer.status_code == 422, answer.text
    assert answer.json()["fix"]["fr"] == "Ajoutez tax_units, ou retirez tax_income"


def test_on_french_households_it_gives_the_cost_its_range_and_its_known_errors(api: TestClient) -> None:
    run_id = _run(api, "fr-types-2019", _voucher(), compare_with="none")
    effects = _effects(api, run_id)

    data, about = effects["data"], effects["metadata"]["energy_voucher"]
    entitled, spending = data["entitled"][0], data["spending"][0]
    assert entitled == pytest.approx(5.115e6, rel=1e-3)
    assert spending == pytest.approx(764.5e6, rel=1e-3)
    # The mean voucher is near the one of those sent in 2025, the number is not: some must ask for it
    assert spending / entitled == pytest.approx(151.43, rel=0.05)
    assert "4,2 millions de chèques en 2025" in about["take_up"]["text"]["fr"]
    assert about["take_up"]["source"].startswith("Sénat, rapport général n° 156")
    assert [check["obtained"] for check in about["failed_checks"]] == [73.4, 6.8, 28.6]
    assert [check.get("ours", False) for check in about["failed_checks"]] == [False, False, True]
    assert about["failed_checks"][0]["source"]["fr"].startswith("Cour des comptes")
    assert all({"en", "fr"} <= set(check["explanation"]) for check in about["failed_checks"])

    answer = api.post("/api/indicators/sensitivity", json={"run_id": run_id})
    assert answer.status_code == 200, answer.text
    ranges = answer.json()["data"]
    assert (
        min(ranges["entitled_households"]) / 1e6,
        max(ranges["entitled_households"]) / 1e6,
    ) == pytest.approx((4.30, 5.51), abs=0.01)
    assert (min(ranges["budget"]) / 1e6, max(ranges["budget"]) / 1e6) == pytest.approx((-816, -656), abs=1)
    assert ranges["spending"] == [-value for value in ranges["budget"]]  # compared with no voucher
    assert len(ranges["variant"]) == 6  # those of the carbon tax change nothing here


def test_a_tax_paid_back_is_not_counted_in_the_cost_of_the_vouchers(api: TestClient) -> None:
    """Today's vouchers cost 0.76 billion EUR, with a tax of 100 EUR paid back equally as without it."""
    tax = _tax(100) | _PAID_BACK

    def paid(*policies: dict[str, Any]) -> dict[str, tuple[float, float, float]]:
        run_id = _run(api, "fr-types-2019", *policies)
        effects = _effects(api, run_id)
        ranges = api.post("/api/indicators/sensitivity", json={"run_id": run_id}).json()["data"]
        columns = {"Versé aux ménages": "spending"} | {
            payment["name"]["fr"]: payment["column"] for payment in effects["metadata"]["payments"]
        }
        return {
            name: (effects["data"][column][0] / 1e9, min(ranges[column]) / 1e9, max(ranges[column]) / 1e9)
            for name, column in columns.items()
        }

    both, tax_alone, voucher_alone = paid(tax, _voucher()), paid(tax), paid(_voucher())
    assert both["Coût des chèques"] == pytest.approx((0.7645, 0.6562, 0.8164), abs=1e-4)
    assert both["Coût des chèques"] == voucher_alone["Coût des chèques"] == voucher_alone["Versé aux ménages"]
    assert both["Taxe carbone rendue aux ménages"] == tax_alone["Taxe carbone rendue aux ménages"]
    assert [*tax_alone] == ["Versé aux ménages", "Taxe carbone rendue aux ménages"]
    assert both["Versé aux ménages"][0] == pytest.approx(11.5, abs=0.05)
    assert both["Versé aux ménages"][0] == pytest.approx(
        both["Coût des chèques"][0] + both["Taxe carbone rendue aux ménages"][0]
    )


def test_a_small_rise_of_a_ceiling_helps_the_households_just_above_it(api: TestClient) -> None:
    """As in 2021. A calculation every 10 EUR gives 53,500 households more, and 3.09 million EUR."""
    data = _effects(api, _run(api, "fr-types-2019", _voucher(ceiling_4=11_100)))["data"]
    assert data["winners"][0] == pytest.approx(53_500, rel=0.02)
    assert data["budget"][0] == pytest.approx(-3.09e6, rel=0.02)
    assert data["losers"][0] == 0


def test_the_results_say_what_a_move_of_a_ceiling_is_worth(api: TestClient) -> None:
    def said(**changes: float) -> Any:
        run = _run(api, "fr-types-2019", _voucher(**changes))
        return _effects(api, run)["metadata"]["energy_voucher"]["precision"]

    moved = said(ceiling_4=11_100)
    assert moved["en"].startswith("Energy voucher: a ceiling moved by less than 50 EUR")
    assert moved in api.get("/api/populations/fr-types-2019").json()["warnings"]
    assert [said(amount_1_1=300), said(ceiling_4=11_000)] == [None, None]  # no ceiling moves


def test_a_ceiling_of_another_policy_says_nothing_of_the_vouchers() -> None:
    recipe = {"energy_voucher": {"precision": "A move of less than 50 EUR means nothing."}}

    def said(policy_type: str) -> Any:
        changed = {"policy_type": policy_type, "parameters": {"changes": {"ceiling_rent": 500}}}
        voucher = {"policy_type": "energy_voucher", "parameters": {"changes": {}}}
        return _about_vouchers(recipe, SimpleNamespace(policies=[voucher, changed]))["precision"]

    assert said("energy_voucher") == recipe["energy_voucher"]["precision"]
    assert said("rent_aid") is None


def test_a_ceiling_above_what_the_population_tells_apart_is_refused(api: TestClient, table: str) -> None:
    raised = _voucher(ceiling_4=40_000)
    answer = _ask(api, "fr-types-2019", raised)
    assert answer.status_code == 422, answer.text
    assert "20,000 EUR" in answer.json()["why"]["en"] and "20\u00a0000 €" in answer.json()["why"]["fr"]
    # A table of one's own has each income: 46,667 EUR by unit for the last household
    assert _changes(_run(api, table, raised)) == [0, 0, 0, 0]
    assert _changes(_run(api, table, _voucher(ceiling_4=50_000))) == [0, 0, 0, 63]


def test_who_is_entitled_by_heating_is_not_a_result(api: TestClient) -> None:
    run_id = _run(api, "fr-types-2019", _voucher(2), _tax(100))

    def warnings(column: str) -> list[dict[str, str]]:
        body = {"run_id": run_id, "group_by": column}
        return list(api.post("/api/indicators/effects", json=body).json()["warnings"])

    assert "do not conclude on who is entitled" in warnings("heating")[0]["en"]
    assert warnings("decile") == []
    # The charts say it too, whatever they show
    for view, by in (("means", ["decile", "heating"]), ("distribution", ["heating"])):
        assert _view(api, run_id, view, by)["warnings"] == warnings("heating")
    assert _view(api, run_id, "means", ["decile"])["warnings"] == []


def test_each_line_of_the_results_says_what_decided_its_voucher(api: TestClient, table: str) -> None:
    for policies in ((_voucher(),), (_tax(100), _voucher())):
        result = deps.get_result_cache().get(_run(api, table, *policies))
        assert result is not None and result.panel_output is not None
        kept = result.panel_output.table.select(["energy_voucher", "tax_income", "tax_units"]).to_pylist()
        assert kept[1] == {"energy_voucher": 176, "tax_income": 12_000, "tax_units": 1.8}


def test_what_a_voucher_does_not_read_is_refused(api: TestClient, table: str) -> None:
    answer = _ask(api, table, {**_voucher(), "covered_categories": ["natural_gas"]})
    assert answer.status_code == 422, answer.text
    assert answer.json()["what"]["fr"] == "Un chèque énergie n'a pas de paramètre « covered_categories »"


def test_the_range_of_a_voucher_on_ones_own_table_advises_a_population_that_has_one(
    api: TestClient, table: str
) -> None:
    answer = api.post("/api/indicators/sensitivity", json={"run_id": _run(api, table, _voucher())})
    assert "French households in 1,680 types, 2019" in answer.json()["fix"]["en"]


def test_a_tax_at_100_euros_and_doubled_vouchers_on_french_households(api: TestClient) -> None:
    run_id = _run(api, "fr-types-2019", _tax(100), _voucher(2))
    data = _effects(api, run_id)["data"]

    everyone, first, second, *others = data["mean_effect"][:11]
    assert first > 0 > second and max(others) < 0
    # The tax comes back to the State, less what the vouchers cost more than today
    tax_alone = _effects(api, _run(api, "fr-types-2019", _tax(100)))["data"]["budget"][0]
    assert data["budget"][0] == pytest.approx(tax_alone - 764.5e6, rel=1e-3)
    assert data["losers"][1] / data["households"][1] == pytest.approx(0.286, abs=0.001)
