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
    assert {item["type"] for item in templates} == {"carbon_tax", "energy_voucher", "tax_benefit"}
    assert {item["runtime_availability"] for item in templates} == {"live_ready"}


def test_a_template_comes_with_its_parameters(runs_api: TestClient) -> None:
    template = runs_api.get("/api/templates/carbon-tax-flat-lump-sum-dividend").json()

    assert template["default_policy"]["rate_schedule"]["2026"] == 44.6
    assert template["default_policy"]["redistribution_type"] == "lump_sum"
    assert template in runs_api.get("/api/templates").json()["templates"]


def test_an_unknown_template_is_explained(runs_api: TestClient) -> None:
    answer = runs_api.get("/api/templates/missing")

    assert answer.status_code == 404
    assert set(answer.json()["detail"]) == {"what", "why", "fix"}
