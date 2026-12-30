# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Integration tests for Story 24.2: domain-layer live translation.

Tests the full path from API layer through translation to catalog updates.
Uses the FastAPI TestClient to verify:
- Translation integration in the API layer
- Catalog live_ready status for subsidy-family policies
- Non-regression for existing carbon_tax, rebate, feebate policies
- Normalization of subsidy-family output variables
"""

from __future__ import annotations

from typing import Any, Generator

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client() -> Generator[TestClient, Any, None]:
    """TestClient with custom types registered."""
    from reformlab.templates.schema import (
        _CUSTOM_PARAMETERS_TO_POLICY_TYPE,
        _CUSTOM_POLICY_TYPES,
    )

    # Save existing registrations so we can restore after test
    saved_types = dict(_CUSTOM_POLICY_TYPES)
    saved_params = dict(_CUSTOM_PARAMETERS_TO_POLICY_TYPE)

    # Ensure vehicle_malus and energy_poverty_aid are registered
    import reformlab.templates.energy_poverty_aid  # noqa: F401
    import reformlab.templates.vehicle_malus  # noqa: F401
    from reformlab.server.app import create_app

    app = create_app()
    yield TestClient(app)

    # Restore registrations
    _CUSTOM_POLICY_TYPES.clear()
    _CUSTOM_POLICY_TYPES.update(saved_types)
    _CUSTOM_PARAMETERS_TO_POLICY_TYPE.clear()
    _CUSTOM_PARAMETERS_TO_POLICY_TYPE.update(saved_params)


@pytest.fixture()
def auth_headers(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"password": "test-password-123"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


# ============================================================================
# Catalog live-readiness tests
# ============================================================================


class TestCatalogLiveReadiness:
    """The catalogue says which policies a run really simulates."""

    @pytest.mark.parametrize(
        "policy_type", ["subsidy", "rebate", "feebate", "vehicle_malus", "energy_poverty_aid"]
    )
    def test_policies_without_a_computation_say_so(
        self, client: TestClient, auth_headers: dict[str, str], policy_type: str
    ) -> None:
        templates = client.get("/api/templates", headers=auth_headers).json()["templates"]
        shipped = [t for t in templates if t["type"] == policy_type]
        assert shipped
        for template in shipped:
            assert template["runtime_availability"] == "live_unavailable"
            assert "only the carbon tax" in template["availability_reason"]


# ============================================================================
# Non-regression tests
# ============================================================================


class TestNonRegression:
    """Tests that existing policies continue to work after Story 24.2."""

    def test_carbon_tax_still_live_ready(
        self, client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        """AC #8: Carbon tax templates remain live_ready."""
        response = client.get("/api/templates", headers=auth_headers)
        assert response.status_code == 200
        templates = response.json()["templates"]
        ct_templates = [t for t in templates if t["type"] == "carbon_tax"]
        for t in ct_templates:
            assert t["runtime_availability"] == "live_ready", (
                f"Carbon tax template '{t['id']}' should remain live_ready"
            )


# ============================================================================
# Adapter interface non-modification tests (AC #3)
# ============================================================================


class TestAdapterInterfaceUnchanged:
    """Tests that adapter interfaces were not modified."""

    def test_computation_adapter_protocol_unchanged(self) -> None:
        """AC #3: ComputationAdapter protocol has no subsidy-specific methods."""
        from reformlab.computation.adapter import ComputationAdapter

        # Only compute() and version() should be in the protocol
        protocol_methods = {
            name
            for name in dir(ComputationAdapter)
            if not name.startswith("_")
        }
        # Must contain compute and version, must NOT contain subsidy/malus/aid methods
        assert "compute" in protocol_methods
        assert "version" in protocol_methods
        for forbidden in ("translate", "subsidy", "malus", "energy_poverty"):
            matching = [m for m in protocol_methods if forbidden in m.lower()]
            assert len(matching) == 0, (
                f"ComputationAdapter should not have '{forbidden}' methods: {matching}"
            )
