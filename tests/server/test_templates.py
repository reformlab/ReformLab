# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The catalogue of the templates shipped."""

from __future__ import annotations

from fastapi.testclient import TestClient

from reformlab.templates import packs


def test_the_catalogue_only_has_policies_that_a_run_simulates(runs_api: TestClient) -> None:
    templates = runs_api.get("/api/templates").json()["templates"]

    assert sorted(item["id"] for item in templates) == sorted(packs.list_templates())
    assert [(item["type"], item["id"]) for item in templates] == sorted(
        (item["type"], item["id"]) for item in templates
    )
    types = {"carbon_tax", "energy_voucher", "family_benefits", "purchase_aid", "tax_benefit"}
    assert {item["type"] for item in templates} == types


def test_a_template_comes_with_its_parameters(runs_api: TestClient) -> None:
    template = runs_api.get("/api/templates/carbon-tax-flat-lump-sum-dividend").json()

    assert template["default_policy"]["rate_schedule"]["2026"] == 44.6
    assert template["default_policy"]["redistribution_type"] == "lump_sum"
    assert template in runs_api.get("/api/templates").json()["templates"]


def test_a_reform_comes_with_what_a_user_can_change(runs_api: TestClient) -> None:
    """The form of the screen has nothing else to show: a value without bounds or source would be a blank."""
    reform = runs_api.get("/api/templates/income-tax-cut-2020").json()
    parameters = {one["name"]: one for one in reform["parameters"]}

    assert len(parameters) == 12 and set(reform["default_policy"]["changes"]) <= set(parameters)
    assert (reform["start_year"], reform["end_year"]) == (2019, 2019)
    assert all(one["lowest"] <= one["in_force"] <= one["highest"] for one in parameters.values())
    assert all(one["source"] and one["label"]["fr"] and one["unit"]["fr"] for one in parameters.values())
    rate, threshold = parameters["first_rate"], parameters["first_threshold"]
    assert (rate["in_force"], rate["percent"]) == (0.14, True)
    assert (threshold["in_force"], threshold["percent"]) == (10064, False)


def test_an_unknown_template_is_explained(runs_api: TestClient) -> None:
    answer = runs_api.get("/api/templates/missing")

    assert answer.status_code == 404
    assert set(answer.json()) == {"what", "why", "fix"}
