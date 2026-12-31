# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policies: the parameters of each type, and the years they are simulated for.

A type of policy is a class with its name::

    @dataclass(frozen=True)
    class ParkingLevyParameters(PolicyParameters, policy_type="parking_levy"):
        levy: float = 50.0

What a class says of itself is also what the MCP server tells an assistant: give the unit, the bounds and
the possible values of each parameter there.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar

from reformlab.templates.exceptions import PolicyError, TemplateError
from reformlab.templates.parameters import Parameter, check_changes
from reformlab.templates.tax_benefit import TAX_PARAMETERS, WHY_NO_OTHER
from reformlab.text import Text, Written

_CLASSES: dict[str, type[PolicyParameters]] = {}


@dataclass(frozen=True)
class PolicyParameters:
    """What all policies have in common. Rates are in EUR per tonne of CO2 for a carbon tax."""

    policy_type: ClassVar[str] = ""
    # What a user changes one number at a time. Empty for a type that has another form, such as a carbon tax
    can_change: ClassVar[tuple[Parameter, ...]] = ()

    rate_schedule: dict[int, float]
    exemptions: tuple[dict[str, Any], ...] = ()
    thresholds: tuple[dict[str, Any], ...] = ()
    covered_categories: tuple[str, ...] = ()

    def __init_subclass__(cls, policy_type: str = "") -> None:
        """Remember which class has the parameters of a type of policy."""
        if not policy_type:
            return  # it has the type of its parent
        known = _CLASSES.get(policy_type)
        if known and (known.__module__, known.__qualname__) != (cls.__module__, cls.__qualname__):
            raise TemplateError(f"The policy type {policy_type!r} is already the one of {known.__name__}.")
        cls.policy_type = policy_type
        _CLASSES[policy_type] = cls


def policy_types() -> list[str]:
    """Return the types of policies that can be described, simulated or not."""
    return list(_CLASSES)


def parameters_class(policy_type: str) -> type[PolicyParameters]:
    """Return the class that holds the parameters of a type of policy."""
    if policy_type not in _CLASSES:
        raise TemplateError(
            Text(
                f"No parameters are known for the policy type '{policy_type}'",
                f"Aucun paramètre n'est connu pour une politique de type « {policy_type} »",
            )
        )
    return _CLASSES[policy_type]


@dataclass(frozen=True)
class CarbonTaxParameters(PolicyParameters, policy_type="carbon_tax"):
    """A tax on the CO2 of the energies that households burn. It replaces the one in force.

    ``rate_schedule``: the rate of each year, in EUR per tonne of CO2, 0 or more.
    ``covered_categories``: the energies taxed, among "transport_fuel" (petrol and diesel),
    "heating_fuel" (heating oil) and "natural_gas".
    ``redistribution_type``: what is done with all the revenue of this tax. "" keeps it, "lump_sum" gives
    the same amount to each household, "progressive_dividend" gives more to some tenths of households.
    ``income_weights``: only with "progressive_dividend", the weight of each tenth in what is paid back, 1 for
    one left out, such as {"decile_1": 1.5, "decile_10": 0}.
    ``exemptions``: such as [{"category": "heating_fuel", "rate_reduction": 1}], where 1 is no tax at all.
    ``thresholds``: only to multiply the rate of some tenths, such as
    [{"name": "progressive_rate_multipliers", "decile_1": 0.5}].

    Several taxes add up. To pay back only the rise of today's tax, simulate two: the one in force, which
    keeps its revenue, and the rise alone, which pays it back.
    """

    redistribution_type: str = ""
    income_weights: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class TaxBenefitParameters(PolicyParameters, policy_type="tax_benefit"):
    """A reform of the income tax, alone, on the incomes of 2019 and the law that applied to them.

    ``changes``: the new values by name, such as {"first_rate": 0.11}. The law keeps the others.
    ``source``: where they come from, such as a bill. A choice of the user has none.
    """

    can_change: ClassVar[tuple[Parameter, ...]] = tuple(TAX_PARAMETERS.values())

    rate_schedule: dict[int, float] = field(default_factory=dict)  # not used: a reform is of one year
    changes: dict[str, float] = field(default_factory=dict)
    source: str = ""

    def __post_init__(self) -> None:
        for name in ("rate_schedule", "exemptions", "thresholds", "covered_categories"):
            if getattr(self, name):  # it would be left out without a word
                raise PolicyError(
                    Text(
                        f"A reform of the income tax has no {name}",
                        f"Une réforme de l'impôt sur le revenu n'a pas de {name}",
                    ),
                    Text("Its new values are in changes, by name", "Ses nouvelles valeurs sont dans changes"),
                    Text("Give changes instead", "Donnez plutôt changes"),
                    invalid_fields=(f"policy.{name}",),
                )
        check_changes(self.changes, self.can_change, WHY_NO_OTHER)


# The server refuses to simulate the policies below: their amounts have no source yet.


@dataclass(frozen=True)
class SubsidyParameters(PolicyParameters, policy_type="subsidy"):
    """A subsidy, with the highest income that gives a right to it."""

    eligible_categories: tuple[str, ...] = ()
    income_caps: dict[int, float] = field(default_factory=dict)


@dataclass(frozen=True)
class RebateParameters(PolicyParameters, policy_type="rebate"):
    """An amount given to households, equal or by tenth of households."""

    rebate_type: str = ""
    income_weights: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class FeebateParameters(PolicyParameters, policy_type="feebate"):
    """A fee above a pivot, which pays for a rebate below it."""

    pivot_point: float = 0.0
    fee_rate: float = 0.0
    rebate_rate: float = 0.0


@dataclass(frozen=True)
class VehicleMalusParameters(PolicyParameters, policy_type="vehicle_malus"):
    """A penalty on cars that emit more than a threshold, in gCO2/km. A year can have its own."""

    emission_threshold: float = 118.0
    malus_rate_per_gkm: float = 50.0
    threshold_schedule: dict[int, float] = field(default_factory=dict)


@dataclass(frozen=True)
class EnergyPovertyAidParameters(PolicyParameters, policy_type="energy_poverty_aid"):
    """An aid for low incomes that spend a large share on energy. A year can have its own values."""

    income_ceiling: float = 11000.0
    energy_share_threshold: float = 0.08
    base_aid_amount: float = 150.0
    max_energy_factor: float = 2.0
    income_ceiling_schedule: dict[int, float] = field(default_factory=dict)
    energy_share_schedule: dict[int, float] = field(default_factory=dict)
    aid_schedule: dict[int, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("income_ceiling", "energy_share_threshold", "max_energy_factor"):
            if getattr(self, name) <= 0:
                raise TemplateError(f"{name} must be above 0, not {getattr(self, name)}.")


@dataclass(frozen=True)
class PolicyConfig:
    """A policy, and the name that messages and results give it."""

    policy: PolicyParameters
    name: Written = ""


@dataclass(frozen=True)
class YearSchedule:
    """Years from the first to the last, both included."""

    start_year: int
    end_year: int

    def __post_init__(self) -> None:
        if self.start_year > self.end_year:
            raise ValueError(f"start_year ({self.start_year}) must be <= end_year ({self.end_year})")


@dataclass(frozen=True)
class OfficialCost:
    """What a policy was expected to cost the State, in EUR per year, and who says so.

    ``losers`` says what to know before reading how many lose, when the population makes this
    number misleading.
    """

    amount: float
    source: str
    losers: Written = ""


@dataclass(frozen=True)
class Scenario:
    """A policy, and the years it is simulated for."""

    name: Written
    year_schedule: YearSchedule
    policy: PolicyParameters
    description: Written = ""
    official_cost: OfficialCost | None = None
