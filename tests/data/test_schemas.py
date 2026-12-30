# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
from __future__ import annotations

import pyarrow as pa

from reformlab.data.schemas import SYNTHETIC_POPULATION_SCHEMA


class TestSyntheticPopulationSchema:
    """Tests for SYNTHETIC_POPULATION_SCHEMA with energy columns."""

    def test_schema_includes_required_columns(self) -> None:
        """Verify required columns are present."""
        schema = SYNTHETIC_POPULATION_SCHEMA.schema
        names = schema.names
        assert "household_id" in names
        assert "person_id" in names
        assert "age" in names
        assert "income" in names

    def test_schema_includes_energy_columns(self) -> None:
        """Verify optional energy columns are present in schema definition."""
        schema = SYNTHETIC_POPULATION_SCHEMA.schema
        names = schema.names
        # AC-2 requires energy consumption data for carbon tax computation
        assert "energy_transport_fuel" in names
        assert "energy_heating_fuel" in names
        assert "energy_natural_gas" in names

    def test_energy_columns_are_float64(self) -> None:
        """Verify energy columns have correct data type."""
        schema = SYNTHETIC_POPULATION_SCHEMA.schema
        assert schema.field("energy_transport_fuel").type == pa.float64()
        assert schema.field("energy_heating_fuel").type == pa.float64()
        assert schema.field("energy_natural_gas").type == pa.float64()

    def test_energy_columns_are_required(self) -> None:
        """Verify energy columns are listed as required."""
        required = SYNTHETIC_POPULATION_SCHEMA.required_columns
        assert "energy_transport_fuel" in required
        assert "energy_heating_fuel" in required
        assert "energy_natural_gas" in required
