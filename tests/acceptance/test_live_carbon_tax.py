# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Acceptance tests: a real simulation, through the API, with real OpenFisca.

Rules for this folder:
- no mock, no MockAdapter, no replay data;
- a missing OpenFisca is a failure, never a skip;
- assertions check economic results, not only status codes.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps

_YEAR = 2025
_POPULATION = "made-up-100"
_TEMPLATE = "carbon-tax-flat-no-redistribution"

_SHIPPED = Path(__file__).resolve().parents[2] / "data" / "populations"
# Those of households. Tax households: tests/computation/test_income_tax_reform.py
_BUNDLED_POPULATIONS = sorted(
    path.parent.name
    for path in _SHIPPED.glob("*/recipe.json")
    if json.loads(path.read_text(encoding="utf-8"))["output"]["unit"] == "household"
)


def _run(api: TestClient, rate: float, population_id: str = _POPULATION) -> str:
    """Run a one-year carbon tax at ``rate`` EUR/tCO2 and return the run id."""
    response = api.post(
        "/api/runs",
        json={
            "template_name": _TEMPLATE,
            "policy": {"rate_schedule": {str(_YEAR): rate}},
            "start_year": _YEAR,
            "end_year": _YEAR,
            "population_id": population_id,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["success"] is True
    return str(body["run_id"])


def _column(api: TestClient, run_id: str, name: str) -> list[float]:
    """Read one household-level column from the exported panel."""
    response = api.get(f"/api/results/{run_id}/export/csv")
    assert response.status_code == 200, response.text
    assert "content-length" in response.headers, "sent line by line: over a minute for 100,000 households"
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert rows, "exported panel is empty"
    assert name in rows[0], f"column {name!r} missing, got {sorted(rows[0])}"
    return [float(row[name]) for row in rows]


def test_server_uses_real_openfisca(api: TestClient) -> None:
    assert type(deps.get_adapter()).__name__ == "OpenFiscaApiAdapter"


@pytest.mark.parametrize("population_id", _BUNDLED_POPULATIONS)
def test_every_bundled_population_can_be_simulated(api: TestClient, population_id: str) -> None:
    _run(api, rate=44.0, population_id=population_id)


def test_carbon_tax_rate_changes_household_results(api: TestClient) -> None:
    """0 vs 100 EUR/tCO2 must give different taxes and disposable incomes."""
    without, with_tax = _run(api, rate=0.0), _run(api, rate=100.0)

    tax_without = _column(api, without, "carbon_tax")
    tax_with = _column(api, with_tax, "carbon_tax")
    assert len(tax_with) == 100
    assert tax_without == pytest.approx([0.0] * 100)
    assert all(tax > 0 for tax in tax_with)

    # Without redistribution, each household loses exactly the tax it pays.
    income_without = _column(api, without, "disposable_income")
    income_with = _column(api, with_tax, "disposable_income")
    losses = [before - after for before, after in zip(income_without, income_with, strict=True)]
    assert losses == pytest.approx(tax_with, abs=0.01)


def test_carbon_tax_is_proportional_to_the_rate(api: TestClient) -> None:
    """Without behavioural response, doubling the rate doubles the tax."""
    tax_50 = _column(api, _run(api, rate=50.0), "carbon_tax")
    tax_100 = _column(api, _run(api, rate=100.0), "carbon_tax")
    assert sum(tax_50) > 0
    assert tax_100 == pytest.approx([2 * tax for tax in tax_50])


def test_tax_amount_matches_a_hand_calculation(api: TestClient) -> None:
    """First household of ``fr-deciles-2017``: 2.4 tCO2 from four fuels, at 100 EUR/t."""
    tax = _column(api, _run(api, rate=100.0, population_id="fr-deciles-2017"), "carbon_tax")
    tonnes = (197.785 * 2.32 + 410.779 * 2.62 + 126.593 * 2.65 + 271.453 * 2.086) / 1000
    assert len(tax) == 10
    assert tax[0] == pytest.approx(100 * tonnes, abs=0.01)


def test_manifest_states_the_assumptions(api: TestClient) -> None:
    from reformlab.server.dependencies import get_result_cache

    result = get_result_cache().get(_run(api, rate=44.0))
    assert result is not None
    stated = {entry["key"]: entry["value"] for entry in result.manifest.assumptions}
    assert "disposable income" in stated["income_concept"]["en"]
    assert "tCO2" in stated["taxed_emissions"]["en"]


def test_a_stored_run_can_be_checked_for_changes(api: TestClient) -> None:
    from dataclasses import replace

    from reformlab.governance.errors import ManifestIntegrityError
    from reformlab.server.dependencies import get_result_store

    stored = get_result_store().load_manifest(_run(api, rate=44.0))
    stored.verify_integrity()
    with pytest.raises(ManifestIntegrityError):
        replace(stored, policy={**stored.policy, "rate_schedule": {"2025": 45.0}}).verify_integrity()


def test_lump_sum_dividend_leaves_a_balanced_budget(api: TestClient) -> None:
    """The template's own schedule and dividend apply when the request sends no policy."""
    response = api.post(
        "/api/runs",
        json={
            "template_name": "carbon-tax-flat-lump-sum-dividend",
            "start_year": 2026,
            "end_year": 2026,
            "population_id": _POPULATION,
        },
    )
    assert response.status_code == 200, response.text
    run_id = response.json()["run_id"]
    assert sum(_column(api, run_id, "carbon_tax")) > 0

    data = api.post("/api/indicators/fiscal", json={"run_id": run_id}).json()["data"]
    fiscal = dict(zip(data["metric"], data["value"], strict=True))
    assert fiscal["revenue"] == pytest.approx(sum(_column(api, run_id, "carbon_tax")))
    assert fiscal["balance"] == pytest.approx(0.0, abs=0.01)
