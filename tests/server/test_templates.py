# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The catalogue of the templates shipped."""

from __future__ import annotations

from fastapi.testclient import TestClient

from reformlab.templates import packs


def test_every_template_says_whether_a_run_simulates_it(runs_api: TestClient) -> None:
    templates = runs_api.get("/api/templates").json()["templates"]

    assert sorted(item["id"] for item in templates) == sorted(packs.list_templates())
    assert [(item["type"], item["id"]) for item in templates] == sorted(
        (item["type"], item["id"]) for item in templates
    )
    assert {(item["type"], item["runtime_availability"]) for item in templates} == {
        ("carbon_tax", "live_ready"),
        ("energy_poverty_aid", "live_unavailable"),
        ("feebate", "live_unavailable"),
        ("rebate", "live_unavailable"),
        ("subsidy", "live_unavailable"),
        ("tax_benefit", "live_ready"),
        ("vehicle_malus", "live_unavailable"),
    }
    for item in templates:
        reason = item["availability_reason"] or {"en": ""}
        assert ("only carbon taxes" in reason["en"]) == (item["runtime_availability"] != "live_ready")


def test_a_template_comes_with_its_parameters(runs_api: TestClient) -> None:
    template = runs_api.get("/api/templates/carbon-tax-flat-lump-sum-dividend").json()

    assert template["default_policy"]["rate_schedule"]["2026"] == 44.6
    assert template["default_policy"]["redistribution_type"] == "lump_sum"
    assert template in runs_api.get("/api/templates").json()["templates"]


def test_an_unknown_template_is_explained(runs_api: TestClient) -> None:
    answer = runs_api.get("/api/templates/missing")

    assert answer.status_code == 404
    assert set(answer.json()) == {"what", "why", "fix"}
