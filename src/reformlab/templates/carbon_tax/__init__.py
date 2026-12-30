# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Carbon tax on a table of households (``compute``) and its range (``sensitivity``)."""

from reformlab.templates.carbon_tax.compute import simulate_household_carbon_tax
from reformlab.templates.carbon_tax.sensitivity import (
    SENSITIVITY_FILE,
    Variant,
    VariantResult,
    carbon_tax_sensitivity,
    load_variants,
)

__all__ = [
    "SENSITIVITY_FILE",
    "Variant",
    "VariantResult",
    "carbon_tax_sensitivity",
    "load_variants",
    "simulate_household_carbon_tax",
]
