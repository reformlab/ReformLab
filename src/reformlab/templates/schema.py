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

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Any, ClassVar

from reformlab.rules.numbers import YEAR
from reformlab.templates.energy_voucher import VOUCHER_PARAMETERS, check_scale
from reformlab.templates.energy_voucher import WHY_NO_OTHER as ONLY_THE_SCALE
from reformlab.templates.exceptions import PolicyError, TemplateError
from reformlab.templates.parameters import Parameter, check_changes
from reformlab.templates.tax_benefit import TAX_PARAMETERS, WHY_NO_OTHER
from reformlab.templates.transfer import HOUSEHOLDS, STATE, Rules, read_rules
from reformlab.text import Text, Written, listed

_CLASSES: dict[str, type[PolicyParameters]] = {}


@dataclass(frozen=True)
class PolicyParameters:
    """What all policies have in common. Rates are in EUR per tonne of CO2 for a carbon tax."""

    policy_type: ClassVar[str] = ""
    # What a user changes one number at a time. Empty for a type that has another form, such as a carbon tax
    can_change: ClassVar[tuple[Parameter, ...]] = ()

    rate_schedule: dict[int, float] = field(default_factory=dict)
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

    @property
    def with_variants(self) -> Sequence[tuple[Mapping[str, Any], PolicyParameters]]:
        """The policy with each other value of its own assumptions, for the range, and what is said of it."""
        return ()

    def of_year(self, year: int) -> float | None:
        """Return what changes from one year to another: two years with the same have the same results."""
        return self.rate_schedule.get(year)

    @property
    def columns(self) -> Collection[str]:
        """The columns of the population that its own rules name, when it has some."""
        return ()

    def reads(self, given: str) -> bool:
        """Say whether it needs the "energy", the "incomes" or the "tax_incomes" of households.

        Of the first two, only for those that ``depends_on`` gives to its type.
        """
        return given != "tax_incomes"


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
class TaxBenefitParameters(PolicyParameters, policy_type="tax_benefit"):
    """A reform of the income tax, alone, on the incomes of 2019 and the law that applied to them.

    ``changes``: the new values by name, such as {"first_rate": 0.11}. The law keeps the others.
    ``source``: where they come from, such as a bill. A choice of the user has none.
    """

    can_change: ClassVar[tuple[Parameter, ...]] = tuple(TAX_PARAMETERS.values())

    changes: dict[str, float] = field(default_factory=dict)
    source: str = ""

    def __post_init__(self) -> None:
        _refuse_unread(
            self,
            ("rate_schedule", "exemptions", "thresholds", "covered_categories"),
            Text("A reform of the income tax", "Une réforme de l'impôt sur le revenu"),
            Text("Give the new values in changes, by name", "Donnez les nouvelles valeurs dans changes"),
        )
        check_changes(self.changes, self.can_change, WHY_NO_OTHER)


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
    """An aid or a tax on what households buy or on works at home, or another change of what it costs them.

    ``decision``: the id of the decision that it changes, such as "solar_panels". The households of the run
    then take this decision.
    ``changes``: the new values by name, such as {"small_aid": 1000}, for all the years simulated. The others
    stay as today, with the aid that already exists. A value is one number for all, or ten numbers, one for
    each tenth of households from the lowest incomes, or {"value": {"owner": 1000, "tenant": 0},
    "by": "tenure"}, one for each value of a column or of a class. {"value": 30, "percent_of": "small_price"}
    is 30 % of another value. A name made of an option and ``.aid`` or ``.tax`` adds an aid of the State to
    this option, or a tax that the State receives, on top of what exists: {"electric.aid": {"amount": 3000,
    "who": {"income_decile": {"at_most": 5}}}, "petrol.tax": 1000}. A list gives several rules, which add up.
    """

    decision: str = ""
    changes: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _refuse_unread(
            self,
            ("rate_schedule", "exemptions", "thresholds", "covered_categories"),
            Text("An aid or a tax on a purchase", "Une aide ou une taxe à l'achat"),
            Text("Give decision and changes only", "Donnez seulement decision et changes"),
        )
        for name in ("decision", "changes"):
            if not getattr(self, name):
                raise PolicyError(
                    Text("This aid or tax would change nothing", "Cette aide ou taxe ne changerait rien"),
                    Text(f"It has no '{name}'", f"Elle n'a pas de « {name} »"),
                    Text(
                        "Choose a decision, such as solar_panels, and give another value to a cost, or an "
                        "aid or a tax to an option",
                        "Choisissez une décision, comme solar_panels, et donnez une autre valeur à un coût, "
                        "ou une aide ou une taxe à une option",
                    ),
                    invalid_fields=(f"policy.{name}",),
                )


@dataclass(frozen=True)
class TransferParameters(PolicyParameters, policy_type="transfer"):
    """A targeted aid that households receive each year, or a levy that they pay. Any rule on any column.

    ``amount``: how much, in EUR per year for each household, 0 or more. The only parameter needed.
    ``who``: the condition to meet. None: all households.
    ``take_up``: the share of those entitled who claim the aid, or pay the levy, from 0 to 1. 1 by default.
    ``paid_by``: "state" for an aid, "households" for a levy.
    ``values``: numbers with a name, to write each one once: [{"name": "bill", "column": "energy_natural_gas",
    "times": 0.9}]. An amount, a share or a limit takes one by its name. A condition can be about one of them.
    Each can have a ``label``, a ``unit`` and a ``source``. In "%", 19.2 is a share of 0.192.
    ``classes``: groups made from conditions, such as bands of income.
    ``replaces``: what it replaces: "energy_voucher" or "carbon_tax", as in force, or other rules in the same
    format, such as {"amount": 100}. By default, nothing: it adds to the law.
    ``variants``: other possible values of an assumption, for the range: [{"name": "few", "label": "Half of
    them claim it", "source": "assumption", "set": {"claims": 0.5}}], for a value named "claims".
    ``source``: the public text that gives these rules, if there is one.

    The column "year" is the year simulated: {"value": {"2026": 100, "2027": 150}, "by": "year"}.
    When households decide, their columns say what they own and burn on 1 January of each year, and a decision
    can add some: {"car": ["electric"]}. "heating_at_first" is what "heating" was before any choice.
    200 EUR for the first three tenths heated with gas: {"who": {"income_decile": {"at_most": 3}, "heating":
    ["gas"]}, "amount": 200}.
    """

    amount: Any = None
    who: dict[str, Any] = field(default_factory=dict)
    take_up: Any = 1
    paid_by: str = STATE
    values: tuple[dict[str, Any], ...] = ()
    classes: dict[str, Any] = field(default_factory=dict)
    replaces: Any = ""
    variants: tuple[dict[str, Any], ...] = ()
    source: str = ""

    def __post_init__(self) -> None:
        _refuse_unread(
            self,
            ("rate_schedule", "exemptions", "thresholds", "covered_categories"),
            Text("A targeted aid or levy", "Une aide ou un prélèvement ciblé"),
            Text("Say who and how much: who and amount", "Dites qui et combien : who et amount"),
        )
        if self.paid_by not in (STATE, HOUSEHOLDS):
            raise _wrong_field(
                "paid_by",
                Text(f"'{self.paid_by}' does not pay", f"« {self.paid_by} » ne paie pas"),
                Text(
                    f"Write {STATE} for an aid, {HOUSEHOLDS} for a levy",
                    f"Écrivez {STATE} pour une aide, {HOUSEHOLDS} pour un prélèvement",
                ),
            )
        # Read here, they are kept: what is wrong is refused at once
        _ = self.rules, self.replaced, self.with_variants

    @cached_property
    def rules(self) -> Rules:
        """The rules, once read."""
        return read_rules(self)

    @property
    def columns(self) -> Collection[str]:
        return self.rules.columns

    @cached_property
    def replaced(self) -> PolicyParameters | str:
        """What it replaces: other rules, or the type of policy whose law in force is no more. "": nothing."""
        from reformlab.templates.household_policies import POLICIES  # it reads this class
        from reformlab.templates.policy_format import policy_from_dict

        if isinstance(self.replaces, Mapping):
            for name in {"replaces", "variants"} & self.replaces.keys():
                raise _wrong_field(
                    "replaces",
                    Text(f"What it replaces has no '{name}'", f"Ce qu'elle remplace n'a pas de « {name} »"),
                    Text("Leave it out", "Retirez-le"),
                )
            try:
                return policy_from_dict({"paid_by": self.paid_by, **self.replaces}, self.policy_type)
            except PolicyError as exc:
                raise PolicyError(
                    Text(
                        "What this policy replaces cannot be read",
                        "Ce que cette politique remplace est illisible",
                    ),
                    exc.why,
                    exc.fix,
                    ("policy.replaces",),
                ) from exc
        known = [type_ for type_, about in POLICIES.items() if about.law]
        if self.replaces and self.replaces not in known:
            names = listed(known)
            raise _wrong_field(
                "replaces",
                Text(
                    f"The law in force is not known for {self.replaces!r}",
                    f"La loi en vigueur n'est pas connue pour {self.replaces!r}",
                ),
                Text(
                    f'Write {names.en}, or rules, such as {{"amount": 100}}',
                    f'Écrivez {names.fr}, ou des règles, comme {{"amount": 100}}',
                ),
            )
        return str(self.replaces)

    @cached_property
    def with_variants(self) -> Sequence[tuple[Mapping[str, Any], PolicyParameters]]:
        """Each of the variants, with the same policy once its values are changed."""
        changed = []
        for i, variant in enumerate(self.variants):
            if missing := [key for key in ("name", "label", "source", "set") if not variant.get(key)]:
                names = listed(missing)
                raise _wrong_field(
                    f"variants.{i}",
                    Text(f"It has no {names.en}", f"Il lui manque {names.fr}"),
                    Text("Complete it", "Complétez-la"),
                )
            values = with_values(self.values, variant["set"], f"variants.{i}.set")
            changed.append((variant, replace(self, values=values, variants=())))
        return changed

    def of_year(self, year: int) -> float | None:
        return year if YEAR in self.rules.columns else None

    def reads(self, given: str) -> bool:
        if given == "incomes":  # the tenths depend on them, whatever the rules read
            return True
        start = {"energy": "energy_", "tax_incomes": "tax_"}[given]
        return any(column.startswith(start) for column in self.columns)


def with_values(
    values: Iterable[Mapping[str, Any]], new: Mapping[str, Any], where: str = "values"
) -> tuple[dict[str, Any], ...]:
    """Give other numbers to some of the ``values`` of a policy, by name. They lose the source of the others.

    Raises:
        PolicyError: If one has a name that no value has.
    """
    entries = [dict(entry) for entry in values]
    known = [str(entry.get("name")) for entry in entries]
    if unknown := [name for name in new if name not in known]:
        names, possible = listed(unknown), listed(known)
        raise _wrong_field(
            f"{where}.{unknown[0]}",
            Text(f"No value is named {names.en}", f"Aucune valeur ne s'appelle {names.fr}"),
            Text(f"There are {possible.en}", f"Il y a {possible.fr}")
            if known
            else Text("Give names to the numbers in 'values'", "Nommez les nombres dans « values »"),
        )
    kept = ("name", "label", "unit", "percent_of", "by")
    return tuple(
        entry
        if entry["name"] not in new
        else {key: entry[key] for key in kept if key in entry} | _as_number(new[entry["name"]])
        for entry in entries
    )


def _as_number(given: Any) -> dict[str, Any]:
    return dict(given) if isinstance(given, Mapping) else {"value": given}


def _wrong_field(name: str, why: Text, fix: Text) -> PolicyError:
    what = Text(f"'{name}' cannot be read", f"« {name} » est illisible")
    return PolicyError(what, why, fix, invalid_fields=(f"policy.{name}",))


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
