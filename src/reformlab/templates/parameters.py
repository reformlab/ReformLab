# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a user can change in a policy, one number at a time: the form of the screen is made from it."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from reformlab.templates.exceptions import PolicyError
from reformlab.text import Text, number

# The unit of a rate. A person reads and types it in %.
SHARE = Text("share, 0.11 for 11%", "part, 0,11 pour 11 %")


@dataclass(frozen=True)
class Parameter:
    """An amount or a rate of the law. The policy keeps a new value in ``changes``, under ``name``.

    ``group`` is the heading that parameters in a row share. ``source`` says where the value in force
    comes from. ``lowest`` and ``highest`` only catch a typing mistake: they have no source.
    """

    name: str
    group: Text
    label: Text
    unit: Text
    in_force: float
    lowest: float
    highest: float
    source: str

    @property
    def percent(self) -> bool:
        """Whether a person reads the value in %: 0.11 is 11 %."""
        return self.unit is SHARE


@dataclass(frozen=True)
class LawParameter(Parameter):
    """A value of a law that OpenFisca computes. ``path`` is its place in OpenFisca-France.

    ``in_force`` applies from the month ``since`` of the year simulated: the law had another value before.
    """

    path: str
    since: int = 1


def check_changes(changes: Mapping[str, float], parameters: Iterable[Parameter], why_no_other: Text) -> None:
    """Refuse a name that is not among the parameters, or a value out of its bounds.

    Raises:
        PolicyError: With ``why_no_other`` and the names that exist, or with the bounds.
    """
    known = {parameter.name: parameter for parameter in parameters}
    for name, value in changes.items():
        parameter = known.get(name)
        if parameter is None:
            raise PolicyError(
                Text(f"'{name}' cannot be changed", f"« {name} » ne peut pas être modifié"),
                why_no_other,
                Text(
                    f"Change one or more of these: {', '.join(known)}",
                    f"Modifiez un ou plusieurs de ces paramètres : {', '.join(known)}",
                ),
                invalid_fields=(f"policy.changes.{name}",),
            )
        if not parameter.lowest <= value <= parameter.highest:  # also refuses what is not a number
            label, unit = parameter.label, parameter.unit
            values = (value, parameter.in_force, parameter.lowest, parameter.highest)
            given, now, low, high = (number(one, ".12g") for one in values)
            raise PolicyError(
                Text(f"{label.en}: {given.en} is out of bounds", f"{label.fr} : {given.fr} est hors limites"),
                Text(
                    f"The unit is: {unit.en}. The value in force is {now.en}",
                    f"L'unité est : {unit.fr}. La valeur en vigueur est {now.fr}",
                ),
                Text(
                    f"Give {name} a value from {low.en} to {high.en}",
                    f"Donnez à {name} une valeur de {low.fr} à {high.fr}",
                ),
                invalid_fields=(f"policy.changes.{name}",),
            )
