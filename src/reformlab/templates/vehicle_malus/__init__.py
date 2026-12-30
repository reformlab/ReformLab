# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Parameters of a vehicle malus. The server refuses to simulate it: its amounts have no source yet."""

from __future__ import annotations

from dataclasses import dataclass, field

from reformlab.templates.schema import (
    _CUSTOM_PARAMETERS_TO_POLICY_TYPE,
    _CUSTOM_POLICY_TYPES,
    PolicyParameters,
    register_custom_template,
    register_policy_type,
)


@dataclass(frozen=True)
class VehicleMalusParameters(PolicyParameters):
    """Vehicle malus (penalty) for high-emission vehicles.

    Models the French malus ecologique and similar emission-based
    vehicle registration penalties. Uses a simplified linear rate model:
    malus = max(0, emissions - threshold) * rate_per_gkm.

    Fields:
        emission_threshold: gCO2/km threshold below which no malus applies.
        malus_rate_per_gkm: EUR per gCO2/km above threshold.
        threshold_schedule: Year -> emission_threshold overrides.
            When a year is present, it overrides the default emission_threshold.
    """

    emission_threshold: float = 118.0
    malus_rate_per_gkm: float = 50.0
    threshold_schedule: dict[int, float] = field(default_factory=dict)


# A type shipped with the package. A second import must not register it again.
if "vehicle_malus" not in _CUSTOM_POLICY_TYPES:
    register_custom_template(register_policy_type("vehicle_malus"), VehicleMalusParameters)
elif VehicleMalusParameters not in _CUSTOM_PARAMETERS_TO_POLICY_TYPE:
    register_custom_template(_CUSTOM_POLICY_TYPES["vehicle_malus"], VehicleMalusParameters)

__all__ = ["VehicleMalusParameters"]
