# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""CO2 released by burning one unit of each household fuel, with its source."""

from __future__ import annotations

# (category, kg CO2 per unit, unit, fuel). Combustion only, no upstream emissions, because
# that is what a carbon tax on fuels charges. Diesel has its own column,
# ``energy_transport_diesel``; the other transport fuel is counted as petrol.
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
KG_CO2_PER_UNIT = {category: value for category, value, _, _ in HOUSEHOLD_FUEL_FACTORS}
