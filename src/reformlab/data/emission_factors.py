# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
from __future__ import annotations

from dataclasses import dataclass

import pyarrow as pa
import pyarrow.compute as pc


@dataclass(frozen=True)
class EmissionFactorIndex:
    """Frozen index wrapping a ``pa.Table`` of emission factors with lookup methods."""

    _table: pa.Table

    def by_category(self, category: str) -> pa.Table:
        """Return rows matching *category*."""
        mask = pc.equal(self._table.column("category"), category)
        return self._table.filter(mask)

    def by_category_and_year(self, category: str, year: int) -> pa.Table:
        """Return rows matching *category* and *year*."""
        if "year" not in self._table.column_names:
            raise ValueError(
                "Emission factor lookup failed - "
                "missing required 'year' column - "
                "Use a table that includes a year column for year-specific lookups"
            )
        mask = pc.and_(
            pc.equal(self._table.column("category"), category),
            pc.equal(self._table.column("year"), year),
        )
        return self._table.filter(mask)

    def categories(self) -> tuple[str, ...]:
        """Return sorted unique category names."""
        unique = pc.unique(self._table.column("category")).to_pylist()
        return tuple(sorted(v for v in unique if v is not None))


# CO2 released by burning one unit of fuel: (category, kg CO2 per unit, unit, fuel).
# Combustion only, no upstream emissions, because that is what a carbon tax on
# fuels charges. Diesel has its own column, ``energy_transport_diesel``; the other
# transport fuel is counted as petrol.
HOUSEHOLD_FUEL_FACTORS: tuple[tuple[str, float, str, str], ...] = (
    ("transport_fuel", 2.32, "kgCO2/L", "petrol"),
    ("transport_diesel", 2.62, "kgCO2/L", "diesel"),
    ("heating_fuel", 2.65, "kgCO2/L", "heating oil"),
    ("natural_gas", 2.086, "kgCO2/m3", "natural gas, 2025"),
)
HOUSEHOLD_FUEL_FACTORS_SOURCE = (
    "OFEV (Swiss Federal Office for the Environment), Facteurs d'émission de CO2 "
    "selon l'inventaire des gaz à effet de serre de la Suisse, January 2026, tables 1-2"
)


def household_fuel_emission_index(year: int) -> EmissionFactorIndex:
    """Return the default household fuel factors, valid for *year*."""
    n = len(HOUSEHOLD_FUEL_FACTORS)
    categories, values, units, fuels = zip(*HOUSEHOLD_FUEL_FACTORS, strict=True)
    return EmissionFactorIndex(
        _table=pa.table(
            {
                "category": pa.array(categories, type=pa.utf8()),
                "factor_value": pa.array(values, type=pa.float64()),
                "unit": pa.array(units, type=pa.utf8()),
                "year": pa.array([year] * n, type=pa.int64()),
                "subcategory": pa.array(fuels, type=pa.utf8()),
                "source": pa.array([HOUSEHOLD_FUEL_FACTORS_SOURCE] * n, type=pa.utf8()),
            }
        )
    )


def build_emission_factor_index(table: pa.Table) -> EmissionFactorIndex:
    """Create an ``EmissionFactorIndex`` from a loaded emission factor table."""
    return EmissionFactorIndex(_table=table)
