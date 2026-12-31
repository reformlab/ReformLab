# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What the web screens send, replayed on the real server.

Each helper below copies one screen action. The tests of the screen check that it sends the
very files of ``frontend/src/__tests__/fixtures``, so the two sides cannot stop agreeing.
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from reformlab.governance.replication import (
    import_replication_package,
    reproduce_from_package,
)
from reformlab.server import dependencies as deps
from reformlab.templates import schema
from reformlab.templates.packs import list_templates

_FIXTURES = Path(__file__).resolve().parents[2] / "frontend/src/__tests__/fixtures"
_POPULATION = "fr-deciles-2017"
_TOP_LEVEL = ("exemptions", "thresholds", "covered_categories")


def _sent(fixture: str) -> Any:
    return json.loads((_FIXTURES / fixture).read_text(encoding="utf-8"))


def _as_javascript(value: Any) -> Any:
    """JavaScript has one type of number: it sends 1.0 as 1."""
    if isinstance(value, dict):
        return {key: _as_javascript(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_as_javascript(item) for item in value]
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _add_template(api: TestClient, template_id: str) -> dict[str, Any]:
    """Click on a template: ``policyFromTemplate`` in utils/policies.ts."""
    detail = api.get(f"/api/templates/{template_id}").json()
    parameters = dict(detail["default_policy"])
    rates = parameters.pop("rate_schedule", {})
    return {"type": detail["type"], "rates": rates, "parameters": parameters}


def _composed(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """The policies as the screen sends them: ``policiesRequest`` in utils/policies.ts."""
    policies = [
        {
            "name": f"policy {i}",
            "policy_type": entry["type"],
            "rate_schedule": entry["rates"],
            **{key: entry["parameters"].get(key, []) for key in _TOP_LEVEL},
            "extra_params": {k: v for k, v in entry["parameters"].items() if k not in _TOP_LEVEL},
        }
        for i, entry in enumerate(entries)
    ]
    return dict(_as_javascript({"policies": policies}))


def _save(api: TestClient, name: str, entries: list[dict[str, Any]]) -> None:
    response = api.post("/api/portfolios", json={"name": name, **_composed(entries)})
    assert response.status_code == 201, response.text


def _load(api: TestClient, name: str) -> list[dict[str, Any]]:
    """Open a saved policy set."""
    policies = api.get(f"/api/portfolios/{name}").json()["policies"]
    return [
        {"type": p["policy_type"], "rates": p["rate_schedule"], "parameters": p["parameters"]}
        for p in policies
    ]


def _launch(api: TestClient, population: str | None = _POPULATION, **policy: Any) -> Any:
    """Click on "Run the simulation"."""
    body = {"start_year": 2026, "end_year": 2027, "seed": 42, "population_id": population}
    return api.post("/api/runs", json={**body, **policy})


def _run_id(response: Any) -> str:
    assert response.status_code == 200, response.text
    return str(response.json()["run_id"])


def _total(api: TestClient, run_id: str, metric: str) -> list[float]:
    data = api.post("/api/indicators/fiscal", json={"run_id": run_id}).json()["data"]
    return [value for name, value in zip(data["metric"], data["value"], strict=True) if name == metric]


def _revenue(api: TestClient, run_id: str) -> list[float]:
    return _total(api, run_id, "revenue")


def test_the_example_shows_who_gains_and_who_loses(api: TestClient) -> None:
    run_id = _run_id(api.post("/api/runs", json=_sent("example-run.json")))

    answer = api.post("/api/indicators/effects", json={"run_id": run_id}).json()
    effects, first_year = answer["data"], answer["data"]["year"].index(2026)
    everyone, *tenths = effects["mean_effect"][first_year : first_year + 11]
    # Low incomes gain and high incomes lose: what the text of the example says on screen
    assert all(effect > 0 for effect in tenths[:4]) and all(effect < 0 for effect in tenths[4:])
    assert tenths[0] == pytest.approx(91, abs=1)
    # The State gives back exactly what the extra tax brings in: no year has a mean effect, to the last digit
    assert everyone == 0 and set(effects["budget"]) == {0}

    def view(name: str, by: list[str]) -> dict[str, Any]:
        response = api.post("/api/views", json={"run_id": run_id, "view": name, "by": by, "year": 2026})
        return dict(response.json())

    by_year = view("means", ["year"])["data"]
    assert by_year["mean_effect"] == by_year["share_of_income"] == [0] * 5
    # In billions of euros: 10.75 paid, 5.96 given back, 4.79 that households already pay today
    state = view("budget", [])["data"]
    names = ("received", "paid_carbon_tax", "replaced_carbon_tax", "change")
    parts = [state[name][0] / 1e9 for name in names]
    assert parts == pytest.approx([10.75, -5.96, -4.79, 0], abs=0.01) and abs(sum(parts)) < 1e-6
    # The effect depends more on the cars of a household than on its tenth, and the answer says so
    by_cars = view("means", ["cars"])["data"]["mean_effect"]
    assert view("means", ["decile"])["metadata"]["depends_more_on"] == {
        "column": "cars",
        "lowest": pytest.approx(min(by_cars)),
        "highest": pytest.approx(max(by_cars)),
    }

    # It has a range, and by heating the losses are the largest for homes heated with oil
    assert api.post("/api/indicators/sensitivity", json={"run_id": run_id}).status_code == 200
    by_heating = api.post("/api/indicators/effects", json={"run_id": run_id, "group_by": "heating"})
    data = by_heating.json()["data"]
    losses = dict(zip(data["heating"], data["mean_effect"], strict=False))
    assert min(losses, key=losses.__getitem__) == "oil"


def test_every_template_can_be_saved_then_run(api: TestClient) -> None:
    """On households. The other one needs tax households: ``tests/computation/test_income_tax_reform.py``."""
    templates = [t["id"] for t in api.get("/api/templates").json()["templates"]]
    templates.remove("income-tax-cut-2020")
    templates.remove("aid-solar-panels")  # it is not in the results of households: see the next test
    assert len(templates) >= 6
    for template in templates:
        voucher, levy = template == "energy-voucher-france", template == "levy-second-car"
        targeted = template in list_templates("transfer")
        metric = "cost" if voucher or (targeted and not levy) else "revenue"
        population = "fr-types-2019" if voucher or targeted else _POPULATION
        _save(api, template, [_add_template(api, template)])
        saved = _total(api, _run_id(_launch(api, population, portfolio_name=template)), metric)
        direct = _total(api, _run_id(_launch(api, population, template_name=template)), metric)
        assert saved == pytest.approx(direct)
        assert min(saved) > (0.1e9 if targeted else 0.5e9 if voucher else 1e9)


def test_the_aid_of_the_catalogue_costs_the_same_once_saved(api: TestClient) -> None:
    _save(api, "aid", [_add_template(api, "aid-solar-panels")])
    costs = []
    for asked in ({"portfolio_name": "aid"}, {"template_name": "aid-solar-panels"}):
        run_id = _run_id(_launch(api, "fr-types-2019", **asked))
        effects = api.post("/api/indicators/effects", json={"run_id": run_id}).json()
        costs.append(effects["data"]["aid_cost"])
    assert costs[0] == costs[1] and 108e6 < costs[0][0] < 109e6


def test_a_policy_set_opened_and_saved_again_gives_the_same_result(api: TestClient) -> None:
    template = "carbon-tax-progressive-progressive-dividend"
    _save(api, "first", [_add_template(api, template)])
    _save(api, "again", _load(api, "first"))
    first, again = (
        _revenue(api, _run_id(_launch(api, portfolio_name=name))) for name in ("first", "again")
    )
    assert first == again


def test_a_policy_set_saved_again_under_its_name_is_simulated_with_its_new_rates(api: TestClient) -> None:
    # The screen sends these very bodies: frontend/src/__tests__/workflows/policy-set-saves.test.tsx
    saves = _sent("policy-set-saves.json")
    created = api.post("/api/portfolios", json=saves["create"])
    assert created.status_code == 201, created.text
    before = _revenue(api, _run_id(_launch(api, portfolio_name="Daily work")))

    updated = api.put("/api/portfolios/Daily work", json=saves["update"])
    assert updated.status_code == 200, updated.text
    after = _revenue(api, _run_id(_launch(api, portfolio_name="Daily work")))
    assert after == pytest.approx([revenue * 60 / 44.6 for revenue in before])


def test_two_taxes_add_up_and_compare_with_one(api: TestClient) -> None:
    entry = _add_template(api, "carbon-tax-flat-no-redistribution")
    fuel = {**entry, "parameters": {**entry["parameters"], "covered_categories": ["transport_fuel"]}}
    gas = {**entry, "parameters": {**entry["parameters"], "covered_categories": ["natural_gas"]}}
    _save(api, "fuel", [fuel])
    _save(api, "fuel-and-gas", [fuel, gas])
    _save(api, "gas", [gas])
    one, both, other = (
        _run_id(_launch(api, portfolio_name=name)) for name in ("fuel", "fuel-and-gas", "gas")
    )

    totals = [sum(_revenue(api, run)) for run in (one, other, both)]
    assert totals[2] == pytest.approx(totals[0] + totals[1])

    # The record of the run holds both policies, and the assumptions behind them.
    result = deps.get_result_cache().get(both)
    assert result is not None
    recorded = [entry["policy"]["covered_categories"] for entry in result.manifest.policy["policies"]]
    assert recorded == [["transport_fuel"], ["natural_gas"]]
    assert "emission_factors_source" in {entry["key"] for entry in result.manifest.assumptions}

    # The range covers both taxes, and starts from the figures of the run.
    answer = api.post("/api/indicators/sensitivity", json={"run_id": both})
    assert answer.status_code == 200, answer.text
    data = answer.json()["data"]
    central = [r for r, v in zip(data["revenue"], data["variant"], strict=True) if v == "central"]
    assert central == pytest.approx(_revenue(api, both))
    assert min(data["revenue"]) < min(central) and max(data["revenue"]) > max(central)

    side_by_side = api.post("/api/comparison", json={"run_ids": [one, both]})
    assert side_by_side.status_code == 200, side_by_side.text
    assert side_by_side.json()["labels"] == ["fuel", "fuel-and-gas"]
    tables = side_by_side.json()["comparisons"]
    years = [row for row, metric in enumerate(tables["fiscal"]["metric"]) if metric == "revenue"]
    for column, run in (("fuel", one), ("delta_fuel-and-gas", other)):
        assert [tables["fiscal"][column][row] for row in years] == pytest.approx(_revenue(api, run))
    # Welfare compares the income left after every policy, so adding the tax on gas costs its revenue.
    pairs = zip(tables["welfare"]["metric"], tables["welfare"]["fuel-and-gas"], strict=True)
    assert sum(value for metric, value in pairs if metric == "net_change") == pytest.approx(-totals[1])


def test_mistakes_are_explained(api: TestClient) -> None:
    unknown = _launch(api, template_name="carbon-tax")
    assert unknown.status_code == 404
    assert "carbon-tax" in unknown.json()["why"]["en"]

    deleted = _launch(api, portfolio_name="my-taxes")
    assert deleted.status_code == 404
    assert deleted.json()["what"]["en"] == "Policy set 'my-taxes' not found"
    assert "/api/" not in deleted.text

    no_policy = _launch(api)
    assert no_policy.status_code == 404

    no_population = _launch(api, None, template_name="carbon-tax-flat-no-redistribution")
    assert no_population.status_code == 422
    assert "population" in no_population.text


def test_the_library_shows_the_real_size_and_year_of_each_population(api: TestClient) -> None:
    items = {item["id"]: item for item in api.get("/api/populations").json()["populations"]}
    ours = items[_POPULATION]
    assert (ours["rows"], ours["households"], ours["years"]) == (10, 29_478_400, [2017])
    assert ours["problem"] is None


def test_the_explorer_shows_the_file_that_a_run_uses(api: TestClient) -> None:
    library = api.get("/api/populations").json()["populations"]
    assert _POPULATION in {item["id"] for item in library}
    for item in library:
        preview = api.get(f"/api/populations/{item['id']}/preview").json()
        profile = api.get(f"/api/populations/{item['id']}/profile").json()
        assert preview["total_rows"] == item["rows"]
        assert preview["name"] == item["name"]
        assert [column["name"] for column in preview["columns"]] == [c["name"] for c in profile["columns"]]


def test_the_explorer_describes_each_column(api: TestClient) -> None:
    def column(population: str, name: str) -> dict[str, Any]:
        columns = api.get(f"/api/populations/{population}/profile").json()["columns"]
        return next(entry["profile"] for entry in columns if entry["name"] == name)

    income = column("made-up-100", "income")
    cut = income["percentiles"]
    assert income["min"] < cut["p10"] < cut["p25"] < cut["p50"] < cut["p75"] < cut["p90"] < income["max"]


def test_rows_without_a_value_are_counted_too(api: TestClient) -> None:
    households = pa.table(
        {
            "household_id": [0, 1, 2],
            "household_weight": [1, 1, 1],
            "income": [20_000.0, 30_000.0, 40_000.0],
            "carbon_emissions": [1.0, 2.0, 3.0],
            "region": pa.array(["75", None, None], type=pa.string()),
            "heating": ["gas", "oil", "oil"],
        }
    )
    file = io.BytesIO()
    pq.write_table(households, file)
    uploaded = api.post("/api/populations/upload", files={"file": ("mine.parquet", file.getvalue())}).json()
    url = f"/api/populations/{uploaded['id']}"
    assert api.get(f"{url}/preview").json()["name"] == "mine.parquet"
    pairs = api.get(f"{url}/crosstab", params={"col_a": "region", "col_b": "heating"}).json()["data"]
    counts = {(pair["region"], pair["heating"]): pair["region_count"] for pair in pairs}
    assert counts == {("75", "gas"): 1, (None, "oil"): 2}


def test_a_policy_set_of_a_forgotten_type_does_not_hide_the_others(api: TestClient) -> None:
    """A type that a Python program added is unknown to the next server."""

    @dataclass(frozen=True)
    class Amount(schema.PolicyParameters, policy_type="forgotten_type"):
        amount: float = 1.0

    try:
        _save(api, "lost", [{"type": "forgotten_type", "rates": {"2026": 1}, "parameters": {"amount": 2.0}}])
        _save(api, "kept", [_add_template(api, "carbon-tax-flat-no-redistribution")])
    finally:
        del schema._CLASSES["forgotten_type"]
    assert [entry["name"] for entry in api.get("/api/portfolios").json()] == ["kept"]
    lost = api.get("/api/portfolios/lost")
    assert lost.status_code == 422
    assert "forgotten_type" in lost.json()["why"]["en"]


def test_a_run_is_reproduced_from_its_package(api: TestClient, tmp_path: Path) -> None:
    template = "carbon-tax-flat-lump-sum-dividend"
    tax = _add_template(api, template)
    _save(api, "one", [tax])
    _save(api, "two", [tax, tax])
    population = deps.get_population_library().find(_POPULATION).data_path
    packages = {}
    for name, policy in {
        "template": {"template_name": template},
        "one": {"portfolio_name": "one"},
        "two": {"portfolio_name": "two"},
        "purchases": {"template_name": template, "decisions": ["car", "heating"]},
        "two with purchases": {"portfolio_name": "two", "decisions": ["car", "heating"]},
    }.items():
        run_id = _run_id(_launch(api, **policy))
        file = tmp_path / "package.zip"
        file.write_bytes(api.get(f"/api/results/{run_id}/export/replication").content)
        packages[name] = import_replication_package(file)
    for name, package in packages.items():
        again = reproduce_from_package(package, deps.get_adapter(), population_path=population)
        assert again.passed, (name, again.differences)
        assert again.result is not None
        assert again.result.manifest.policy == package.manifest.policy


def test_a_run_says_what_it_computed_whatever_its_name(api: TestClient) -> None:
    tax = _add_template(api, "carbon-tax-flat-lump-sum-dividend")
    tax["rates"] = {"2026": 80}
    tax["parameters"]["covered_categories"] = ["transport_fuel"]

    asked = _launch(api, "fr-types-2019", end_year=2026, portfolio_name="At 100", **_composed([tax]))

    (run,) = api.get("/api/results").json()
    assert (run["run_id"], run["portfolio_name"]) == (_run_id(asked), "At 100")
    assert run["population_name"] == {
        "en": "French households from published tables, 2019",
        "fr": "Ménages français d'après des tableaux publiés, 2019",
    }
    (computed,) = run["policies"]
    assert (computed["name"], computed["rate_schedule"]) == ("policy 0", {"2026": 80})
    assert computed["parameters"]["covered_categories"] == ["transport_fuel"]
    # 80 EUR on petrol and diesel only, all paid back: the first tenth also gains from the end of today's tax
    effects = api.post("/api/indicators/effects", json={"run_id": run["run_id"]}).json()["data"]
    assert effects["revenue"][0] == pytest.approx(5.222e9, rel=1e-3)
    assert effects["mean_effect"][1] == pytest.approx(182, abs=1)


def test_a_composed_policy_set_is_simulated_without_being_saved(api: TestClient) -> None:
    template = "carbon-tax-flat-lump-sum-dividend"
    tax = _add_template(api, template)
    _save(api, "saved", [tax, tax])

    run_id = _run_id(_launch(api, portfolio_name="saved (modified)", **_composed([tax])))

    assert api.get(f"/api/results/{run_id}").json()["portfolio_name"] == "saved (modified)"
    assert [entry["name"] for entry in api.get("/api/portfolios").json()] == ["saved"]
    alone = _revenue(api, _run_id(_launch(api, template_name=template)))
    assert _revenue(api, run_id) == pytest.approx(alone)
    saved = _revenue(api, _run_id(_launch(api, portfolio_name="saved")))
    assert saved == pytest.approx([2 * value for value in alone])
    answer = api.post("/api/portfolios/validate", json=_composed([tax, tax]))
    (overlap,) = answer.json()["overlaps"]
    assert overlap["description"]["en"].endswith("their amounts add up.")

    empty = _launch(api, **_composed([]))
    assert empty.status_code == 422
    assert empty.json()["fix"]["en"] == "Add at least one policy"


def test_a_setting_that_a_run_would_ignore_is_refused(api: TestClient) -> None:
    tax = _add_template(api, "carbon-tax-flat-no-redistribution")
    response = _launch(api, resolution_strategy="max", **_composed([tax, tax]))
    assert response.status_code == 422
    assert response.json()["why"] == {
        "en": "resolution_strategy: Extra inputs are not permitted",
        "fr": "resolution_strategy : ce champ n'existe pas",
    }
    assert response.json()["what"]["en"] and response.json()["fix"]["en"]

    wrong = _launch(api, seed="a", keep="all", decisions=3, **_composed([tax]))
    assert wrong.json()["why"]["fr"] == (
        "seed : il faut un nombre entier ; decisions : il faut une liste ; "
        "keep : il faut 'households' ou 'groups'"
    )

    composed = _composed([tax])
    composed["policies"][0]["rate_schedul"] = {"2026": 500}
    saved = api.post("/api/portfolios", json={"name": "typo", **composed})
    assert saved.status_code == 422
    assert "rate_schedul: Extra inputs are not permitted" in saved.json()["why"]["en"]


def test_a_negative_tax_is_refused(api: TestClient) -> None:
    tax = _add_template(api, "carbon-tax-flat-no-redistribution")
    response = _launch(api, **_composed([tax | {"rates": {"2026": 10.0, "2027": -50.0}}]))
    assert response.status_code == 422
    assert "The carbon tax has a negative rate for 2027: -50. Give 0 or more" in response.json()["why"]["en"]


def test_the_policy_of_a_set_that_cannot_be_simulated_is_named(api: TestClient) -> None:
    lasting = _add_template(api, "carbon-tax-flat-no-redistribution")
    late = lasting | {"rates": {"2027": 10.0}}
    for number, entries in enumerate(([late, lasting], [lasting, late])):
        response = _launch(api, portfolio_name="Unsaved policy set", **_composed(entries))
        assert response.status_code == 422, response.text
        why = response.json()["why"]["en"]
        assert f"policy {number}: The carbon tax has no rate for 2026, only for 2027" in why
