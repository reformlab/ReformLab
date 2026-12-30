# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Parameters of an energy poverty aid. The server refuses to simulate it: its amounts have no source yet."""

from __future__ import annotations

from dataclasses import dataclass, field

from reformlab.templates.exceptions import TemplateError
from reformlab.templates.schema import (
    _CUSTOM_PARAMETERS_TO_POLICY_TYPE,
    _CUSTOM_POLICY_TYPES,
    PolicyParameters,
    register_custom_template,
    register_policy_type,
)


@dataclass(frozen=True)
class EnergyPovertyAidParameters(PolicyParameters):
    """Energy poverty aid for low-income, energy-burdened households.

    Models the French cheque energie and similar income-conditioned
    energy poverty aid policies. Uses a simplified linear model:
    aid = base_aid_amount * income_ratio * energy_burden_factor.

    Fields:
        income_ceiling: EUR RFR/UC threshold (cheque energie default ~11,000).
        energy_share_threshold: Minimum energy expenditure share of income (8% TEE_3D).
        base_aid_amount: Base aid in EUR (average cheque energie ~150).
        max_energy_factor: Cap on energy burden multiplier.
        income_ceiling_schedule: Year -> income_ceiling overrides.
        energy_share_schedule: Year -> energy_share_threshold overrides.
        aid_schedule: Year -> base_aid_amount overrides.
    """

    income_ceiling: float = 11000.0
    energy_share_threshold: float = 0.08
    base_aid_amount: float = 150.0
    max_energy_factor: float = 2.0
    income_ceiling_schedule: dict[int, float] = field(default_factory=dict)
    energy_share_schedule: dict[int, float] = field(default_factory=dict)
    aid_schedule: dict[int, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.income_ceiling <= 0:
            msg = (
                f"income_ceiling must be > 0, got {self.income_ceiling}. "
                f"Cannot compute income_ratio with non-positive ceiling."
            )
            raise TemplateError(msg)
        if self.energy_share_threshold <= 0:
            msg = (
                f"energy_share_threshold must be > 0, got {self.energy_share_threshold}. "
                f"Cannot compute energy_burden_factor with non-positive threshold."
            )
            raise TemplateError(msg)
        if self.max_energy_factor <= 0:
            msg = (
                f"max_energy_factor must be > 0, got {self.max_energy_factor}. "
                f"Cap must be positive."
            )
            raise TemplateError(msg)


# A type shipped with the package. A second import must not register it again.
if "energy_poverty_aid" not in _CUSTOM_POLICY_TYPES:
    register_custom_template(register_policy_type("energy_poverty_aid"), EnergyPovertyAidParameters)
elif EnergyPovertyAidParameters not in _CUSTOM_PARAMETERS_TO_POLICY_TYPE:
    register_custom_template(_CUSTOM_POLICY_TYPES["energy_poverty_aid"], EnergyPovertyAidParameters)

__all__ = ["EnergyPovertyAidParameters"]
