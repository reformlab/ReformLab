# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""CO2 released by burning one unit of each household fuel, with its source."""

from __future__ import annotations

from reformlab.text import Text

# (category, kg CO2 per unit, unit, fuel). Combustion only, no upstream emissions, because
# that is what a carbon tax on fuels charges. Diesel has its own column,
# ``energy_transport_diesel``; the other transport fuel is counted as petrol.
HOUSEHOLD_FUEL_FACTORS: tuple[tuple[str, float, str, Text], ...] = (
    ("transport_fuel", 2.32, "kgCO2/L", Text("petrol", "essence")),
    ("transport_diesel", 2.62, "kgCO2/L", Text("diesel", "gazole")),
    ("heating_fuel", 2.65, "kgCO2/L", Text("heating oil", "fioul domestique")),
    ("natural_gas", 2.086, "kgCO2/m³", Text("natural gas, 2025", "gaz naturel, 2025")),
)
_REPORT = "Facteurs d'émission de CO2 selon l'inventaire des gaz à effet de serre de la Suisse"
HOUSEHOLD_FUEL_FACTORS_SOURCE = Text(
    f"OFEV (Swiss Federal Office for the Environment), {_REPORT}, January 2026, tables 1-2",
    f"OFEV (Office fédéral suisse de l'environnement), {_REPORT}, janvier 2026, tableaux 1 et 2",
)
KG_CO2_PER_UNIT = {category: value for category, value, _, _ in HOUSEHOLD_FUEL_FACTORS}
