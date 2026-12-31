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

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, ClassVar

from reformlab.templates.energy_voucher import VOUCHER_PARAMETERS, check_scale
from reformlab.templates.energy_voucher import WHY_NO_OTHER as ONLY_THE_SCALE
from reformlab.templates.exceptions import PolicyError, TemplateError
from reformlab.templates.family_benefits import BENEFITS_YEAR, FAMILY_PARAMETERS
from reformlab.templates.family_benefits import WHY_NO_OTHER as ONLY_FOUR_BENEFITS
from reformlab.templates.parameters import LawParameter, Parameter, check_changes
from reformlab.templates.tax_benefit import INCOME_YEAR, TAX_PARAMETERS
from reformlab.templates.tax_benefit import WHY_NO_OTHER as ONLY_THE_INCOME_TAX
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


def _refuse_unread(policy: PolicyParameters, names: Iterable[str], what: Text, instead: Text) -> None:
    """Refuse the fields that this type of policy does not read: they would be left out without a word."""
    for name in names:
        if getattr(policy, name):
            raise PolicyError(
                Text(f"{what.en} has no '{name}'", f"{what.fr} n'a pas de paramètre « {name} »"),
                Text("It would be left out of the calculation", "Le calcul n'en tiendrait pas compte"),
                instead,
                invalid_fields=(f"policy.{name}",),
            )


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
class LawReform(PolicyParameters):
    """New values for a law that OpenFisca computes, against the same law without them.

    It is simulated alone, for the one year whose incomes and law are known.
    """

    can_change: ClassVar[tuple[LawParameter, ...]] = ()
    why_no_other: ClassVar[Text]
    reform: ClassVar[Text]  # at the start of a sentence
    year: ClassVar[int]

    rate_schedule: dict[int, float] = field(default_factory=dict)  # not used: a reform is of one year
    changes: dict[str, float] = field(default_factory=dict)
    source: str = ""

    def __post_init__(self) -> None:
        _refuse_unread(
            self,
            ("rate_schedule", "exemptions", "thresholds", "covered_categories"),
            self.reform,
            Text("Give the new values in changes, by name", "Donnez les nouvelles valeurs dans changes"),
        )
        check_changes(self.changes, self.can_change, self.why_no_other)


@dataclass(frozen=True)
class TaxBenefitParameters(LawReform, policy_type="tax_benefit"):
    """A reform of the income tax, alone, on the incomes of 2019 and the law that applied to them.

    ``changes``: the new values by name, such as {"first_rate": 0.11}. The law keeps the others.
    ``source``: where they come from, such as a bill. A choice of the user has none.
    """

    can_change = tuple(TAX_PARAMETERS.values())
    why_no_other = ONLY_THE_INCOME_TAX
    reform = Text("A reform of the income tax", "Une réforme de l'impôt sur le revenu")
    year = INCOME_YEAR


@dataclass(frozen=True)
class FamilyBenefitsParameters(LawReform, policy_type="family_benefits"):
    """A reform of French family benefits, alone, in 2019, for families with children under 21.

    Four benefits: allocations familiales, complément familial, allocation de rentrée scolaire and the
    allocation de base of the Paje. They are always computed together, before the CRDS.
    ``changes``: the new values by name, such as {"allowance_two_children": 0.34}. The law keeps the others.
    ``source``: where they come from, such as a bill. A choice of the user has none.
    """

    can_change = tuple(FAMILY_PARAMETERS.values())
    why_no_other = ONLY_FOUR_BENEFITS
    reform = Text("A reform of family benefits", "Une réforme des prestations familiales")
    year = BENEFITS_YEAR


@dataclass(frozen=True)
class EnergyVoucherParameters(PolicyParameters, policy_type="energy_voucher"):
    """A voucher for homes with a low income. By default, the French scale since 2025 (chèque énergie).

    ``rate_schedule``: for each simulated year, the number that multiplies the amounts, from 0, no voucher, to
    10. 1 keeps those of the scale.
    ``changes``: other ceilings and amounts by name, such as {"ceiling_4": 12000}. The law keeps the others. A
    ceiling is an income divided by consumption units: 1 for the first person, 0.5 for the second, 0.3 for
    each other one. A household under it is entitled to the amounts.
    """

    can_change: ClassVar[tuple[Parameter, ...]] = VOUCHER_PARAMETERS

    changes: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _refuse_unread(
            self,
            ("covered_categories", "exemptions", "thresholds"),
            Text("An energy voucher", "Un chèque énergie"),
            Text("Give rate_schedule and changes only", "Donnez seulement rate_schedule et changes"),
        )
        check_changes(self.changes, self.can_change, ONLY_THE_SCALE)
        check_scale(self.rate_schedule, self.changes)


@dataclass(frozen=True)
class PurchaseAidParameters(PolicyParameters, policy_type="purchase_aid"):
    """An aid for what households buy or for works at home, or another change of what an option costs them.

    ``decision``: the id of the decision that it changes, such as "solar_panels". The households of the run
    then take this decision.
    ``changes``: the new values by name, such as {"small_aid": 1000}, for all the years simulated. The others
    stay as today, with the aid that already exists. A value is one number for all, or ten numbers, one for
    each tenth of households from the lowest incomes, or {"value": {"owner": 1000, "tenant": 0},
    "by": "tenure"}, one for each value of a column or of a class. {"value": 30, "percent_of": "small_price"}
    is 30 % of another value.
    """

    rate_schedule: dict[int, float] = field(default_factory=dict)  # not used: the same for all years
    decision: str = ""
    changes: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _refuse_unread(
            self,
            ("rate_schedule", "exemptions", "thresholds", "covered_categories"),
            Text("An aid for a purchase", "Une aide à l'achat"),
            Text("Give decision and changes only", "Donnez seulement decision et changes"),
        )
        for name in ("decision", "changes"):
            if not getattr(self, name):
                raise PolicyError(
                    Text("This aid would change nothing", "Cette aide ne changerait rien"),
                    Text(f"It has no '{name}'", f"Elle n'a pas de « {name} »"),
                    Text(
                        "Choose a decision, such as solar_panels, and give another value to a cost",
                        "Choisissez une décision, comme solar_panels, et donnez une autre valeur à un coût",
                    ),
                    invalid_fields=(f"policy.{name}",),
                )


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
