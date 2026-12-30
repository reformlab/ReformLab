# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The catalogue: templates shipped, categories, and policies started from an empty form."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from reformlab.templates import packs


def test_every_template_says_whether_a_run_simulates_it(runs_api: TestClient) -> None:
    templates = runs_api.get("/api/templates").json()["templates"]

    assert sorted(item["id"] for item in templates) == sorted(packs.list_templates())
    assert [(item["type"], item["id"]) for item in templates] == sorted(
        (item["type"], item["id"]) for item in templates
    )
    found = {(item["type"], item["runtime_availability"], item["category_id"]) for item in templates}
    assert found == {
        ("carbon_tax", "live_ready", "carbon_emissions"),
        ("energy_poverty_aid", "live_unavailable", "income"),
        ("feebate", "live_unavailable", None),
        ("rebate", "live_unavailable", None),
        ("subsidy", "live_unavailable", None),
        ("vehicle_malus", "live_unavailable", "vehicle_emissions"),
    }
    for item in templates:
        reason = item["availability_reason"] or ""
        assert ("only the carbon tax" in reason) == (item["type"] != "carbon_tax")


def test_a_template_comes_with_its_parameters(runs_api: TestClient) -> None:
    template = runs_api.get("/api/templates/carbon-tax-flat-lump-sum-dividend").json()

    assert template["default_policy"]["rate_schedule"]["2026"] == 44.6
    assert template["default_policy"]["redistribution_type"] == "lump_sum"
    assert template["parameter_groups"] == list(template["default_policy"])
    assert template["parameter_count"] == len(template["default_policy"])


def test_an_unknown_template_is_explained(runs_api: TestClient) -> None:
    answer = runs_api.get("/api/templates/missing")

    assert answer.status_code == 404
    assert set(answer.json()["detail"]) == {"what", "why", "fix"}


def test_categories_say_which_policies_they_accept(runs_api: TestClient) -> None:
    categories = {item["id"]: item["compatible_types"] for item in runs_api.get("/api/categories").json()}

    assert categories == {
        "carbon_emissions": ["tax", "subsidy", "transfer"],
        "energy_consumption": ["tax", "subsidy", "transfer"],
        "vehicle_emissions": ["tax", "subsidy"],
        "housing": ["subsidy", "transfer"],
        "income": ["transfer"],
    }


@pytest.mark.parametrize(
    ("policy_type", "category", "name", "groups"),
    [
        ("tax", "carbon_emissions", "Tax — Carbon Emissions", 4),
        ("subsidy", "housing", "Subsidy — Housing", 3),
        ("transfer", "income", "Transfer — Income", 3),
    ],
)
def test_an_empty_policy_has_a_name_and_its_groups(
    policy_type: str, category: str, name: str, groups: int, runs_api: TestClient
) -> None:
    answer = runs_api.post(
        "/api/templates/from-scratch", json={"policy_type": policy_type, "category_id": category}
    )

    assert answer.status_code == 201
    policy: dict[str, Any] = answer.json()
    assert (policy["name"], policy["policy_type"], policy["category_id"]) == (name, policy_type, category)
    assert (policy["parameters"]["rate"], policy["rate_schedule"]) == (0, {})
    assert len(policy["parameter_groups"]) == groups
    assert ("Redistribution" in policy["parameter_groups"]) == (policy_type == "tax")


@pytest.mark.parametrize(
    ("policy_type", "category", "text"),
    [
        ("Tax", "carbon_emissions", "Invalid policy type 'Tax'"),
        ("tax", "missing", "'missing' not found"),
        ("tax", "income", "'income' is not compatible with 'tax'"),
        ("transfer", "vehicle_emissions", "not compatible"),
    ],
)
def test_an_empty_policy_that_makes_no_sense_is_refused(
    policy_type: str, category: str, text: str, runs_api: TestClient
) -> None:
    answer = runs_api.post(
        "/api/templates/from-scratch", json={"policy_type": policy_type, "category_id": category}
    )

    assert answer.status_code == 400
    assert text in answer.json()["detail"]["what"]
