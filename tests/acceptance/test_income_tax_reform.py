# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What the server answers when a reform of the income tax cannot be computed, and why.

The reform itself runs with the real OpenFisca in ``tests/computation/test_income_tax_reform.py``.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

_CUT = {
    "template_name": "income-tax-cut-2020",
    "policy": {},
    "population_id": "fr-foyers-2019",
    "start_year": 2019,
    "end_year": 2019,
}
_CARBON_TAX = {
    "template_name": "carbon-tax-flat-no-redistribution",
    "policy": {"rate_schedule": {"2019": 44.6}},
}


@pytest.mark.parametrize(
    ("change", "why", "fix"),
    [
        (_CARBON_TAX, "not the fuels they burn", "Choose a population of households"),
        ({"population_id": "fr-types-2019"}, "are households", "Choose a population of tax households"),
        ({"start_year": 2026, "end_year": 2026}, "those of 2019", "Simulate 2019 alone"),
        ({"policy": {"changes": {"rsa": 600}}}, "who receives benefits", "first_rate"),
        ({"policy": {"changes": {"first_rate": 11}}}, "0.11 for 11 %", "from 0 to 1"),
        ({"policy": {"rates": {"first_rate": 0.1}}}, "no parameter with this name", "changes"),
    ],
)
def test_a_reform_that_cannot_be_computed_is_explained(
    api: TestClient, change: dict[str, Any], why: str, fix: str
) -> None:
    answer = api.post("/api/runs", json=_CUT | change)

    assert answer.status_code == 422, answer.text
    problem = answer.json()
    assert problem["what"]
    assert why in problem["why"]["en"]
    assert fix in problem["fix"]["en"]


def test_a_reform_is_not_saved_with_another_policy(api: TestClient) -> None:
    policies = [
        {"name": "cut", "policy_type": "tax_benefit", "extra_params": {"changes": {"first_rate": 0.11}}},
        {"name": "tax", "policy_type": "carbon_tax", **_CARBON_TAX["policy"]},
    ]
    answer = api.post("/api/portfolios", json={"name": "both", "policies": policies})

    assert answer.status_code == 422, answer.text
    assert "do not add up" in answer.json()["why"]["en"]
    assert "in one reform" in answer.json()["fix"]["en"]


def test_a_reform_with_a_typing_error_is_not_saved(api: TestClient) -> None:
    policy = {"name": "cut", "policy_type": "tax_benefit", "extra_params": {"changees": {"first_rate": 0.1}}}
    answer = api.post("/api/portfolios", json={"name": "wrong", "policies": [policy]})

    assert answer.status_code == 422, answer.text
    assert "changees" in answer.json()["what"]["en"]


def test_the_population_says_that_it_counts_tax_households(api: TestClient) -> None:
    units = {item["id"]: item["unit"] for item in api.get("/api/populations").json()["populations"]}
    assert units["fr-foyers-2019"] == "tax_household"
    assert units["fr-types-2019"] == units["fr-deciles-2017"] == "household"
    columns = api.get("/api/populations/fr-foyers-2019/preview").json()["columns"]
    described = {column["name"]: column["description"] for column in columns}
    assert described["household_weight"] == {
        "en": "Weight of the row, tax households",
        "fr": "Poids de la ligne, foyers fiscaux",
    }
    assert described["income"]["en"] == "Reference tax income, before the tax, EUR per year"
