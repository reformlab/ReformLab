# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy parameters as plain data: one writer and one reader, for files, the browser and manifests."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import asdict, fields
from typing import Any, get_args, get_origin, get_type_hints

from reformlab.templates.exceptions import PolicyError, TemplateError
from reformlab.templates.schema import (
    CarbonTaxParameters,
    PolicyParameters,
    RebateParameters,
    TaxBenefitParameters,
    parameters_class,
    policy_types,
)
from reformlab.templates.tax_benefit import TAX_PARAMETERS
from reformlab.text import Text, said

# In files, what is done with the revenue can be a block: ``redistribution: {type: lump_sum}``.
_REDISTRIBUTION_FIELDS: dict[type[PolicyParameters], dict[str, str]] = {
    CarbonTaxParameters: {"type": "redistribution_type", "income_weights": "income_weights"},
    RebateParameters: {"type": "rebate_type", "income_weights": "income_weights"},
}


def policy_to_dict(policy: PolicyParameters) -> dict[str, Any]:
    """Return every parameter as plain data. Years become text, as JSON wants them."""
    return {field.name: plain(getattr(policy, field.name)) for field in fields(policy)}


def plain(value: Any) -> Any:
    """Return a value as JSON and YAML write it: names as text, lists, and a ``Text`` as its languages."""
    if isinstance(value, Text):
        return asdict(value)
    if isinstance(value, Mapping):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    return value


def policy_from_dict(
    data: Mapping[str, Any], policy_type: str | None = None, where: str = "policy"
) -> PolicyParameters:
    """Build the parameters of a policy from plain data. A parameter left out keeps its default.

    Args:
        data: Parameters by name.
        policy_type: Such as "carbon_tax". None builds only what all policies have in common.
        where: Where ``data`` comes from, to name the wrong field in errors.

    Raises:
        PolicyError: If a value cannot be read, or if this type of policy has no such parameter: a
            typing error would otherwise be computed without what the user asked for.
    """
    try:
        cls = parameters_class(policy_type) if policy_type else PolicyParameters
    except TemplateError as exc:
        types = ", ".join(policy_types())
        fix = Text(f"Use one of: {types}", f"Prenez un de ceux-ci : {types}")
        raise _wrong(f"{where}_type", said(exc), fix) from None

    data = _mapping(data, where)
    if "redistribution" in data and cls in _REDISTRIBUTION_FIELDS:
        block = _mapping(data["redistribution"], f"{where}.redistribution")
        names = _REDISTRIBUTION_FIELDS[cls]
        _check_names(block, names, f"{where}.redistribution")
        data = {key: value for key, value in data.items() if key != "redistribution"}
        data |= {names[key]: value for key, value in block.items()}

    kinds = get_type_hints(cls)
    if policy_type:
        names_known = [field.name for field in fields(cls)]
        if misplaced := [parameter.name for parameter in cls.can_change if parameter.name in data]:
            name = misplaced[0]
            raise _wrong(
                f"{where}.{name}",
                Text("A reform keeps its new values in changes", "Les nouvelles valeurs sont dans changes"),
                Text(f"Give changes.{name}", f"Donnez changes.{name}"),
            )
        # The manifest of a run writes the type among the parameters
        _check_names([name for name in data if name != "policy_type"], names_known, where)
    values = {
        field.name: _read(data[field.name], kinds[field.name], f"{where}.{field.name}")
        for field in fields(cls)
        if field.name in data
    }
    try:
        policy = cls(**{"rate_schedule": {}, **values})
    except (TemplateError, TypeError, ValueError) as exc:
        raise _wrong(where, said(exc), Text("Correct this parameter", "Corrigez ce paramètre")) from None
    if isinstance(policy, TaxBenefitParameters) and not policy.changes:
        choices = ", ".join(TAX_PARAMETERS)
        raise _wrong(
            f"{where}.changes",
            Text(
                "It is empty: this reform would change nothing",
                "Il n'y a aucun changement : cette réforme n'aurait pas d'effet",
            ),
            Text(
                f"Give a new value to one or more of these: {choices}",
                f"Donnez une nouvelle valeur à un ou plusieurs de ces paramètres : {choices}",
            ),
        )
    return policy


def _check_names(given: Iterable[str], known: Collection[str], where: str) -> None:
    for name in given:
        if name not in known:
            raise _wrong(
                f"{where}.{name}",
                Text("There is no parameter with this name", "Il n'y a pas de paramètre de ce nom"),
                Text(f"Use one of: {', '.join(known)}", f"Prenez un de ceux-ci : {', '.join(known)}"),
            )


def _read(value: Any, kind: Any, where: str) -> Any:
    """Convert a value to the type that the class of the policy declares."""
    if get_origin(kind) is dict:
        key_kind, item_kind = get_args(kind)
        items = _mapping(value, where).items()
        return {_read(key, key_kind, where): _read(item, item_kind, where) for key, item in items}
    if get_origin(kind) is tuple:
        if not isinstance(value, (list, tuple)):
            why = Text(f"It must be a list, not {value!r}", f"Il faut une liste, pas {value!r}")
            raise _wrong(where, why, _written_like(where))
        return tuple(_read(item, get_args(kind)[0], where) for item in value)
    if kind not in (int, float, str):
        return value
    try:
        if isinstance(value, bool):  # Python would read true as 1, so as a rate of 100 %
            raise TypeError
        return kind(value)
    except (TypeError, ValueError):
        expected = _EXPECTED[kind]
        why = Text(f"{value!r} is not {expected.en}", f"{value!r} n'est pas {expected.fr}")
        raise _wrong(where, why, Text(f"Give {expected.en}", f"Donnez {expected.fr}")) from None


_EXPECTED = {
    int: Text("a whole number", "un nombre entier"),
    float: Text("a number", "un nombre"),
    str: Text("a text", "un texte"),
}


# How to write the parameters that are not a single number or text
EXAMPLES = {
    "rate_schedule": '{"2026": 44.6}',
    "exemptions": '[{"category": "heating_fuel", "rate_reduction": 1}]',
    "thresholds": '[{"name": "progressive_rate_multipliers", "decile_1": 0.5}]',
    "covered_categories": '["transport_fuel", "heating_fuel"]',
    "income_weights": '{"decile_1": 1.5}',
    "changes": '{"first_rate": 0.11}',
}


def _mapping(value: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        why = Text(
            f"It must give names or years with their values, not {value!r}",
            f"Il faut des noms ou des années avec leur valeur, pas {value!r}",
        )
        raise _wrong(where, why, _written_like(where))
    return value


def _written_like(where: str) -> Text:
    example = EXAMPLES.get(where.rpartition(".")[2])
    if example is None:
        return Text(
            "Look at an example of this type of policy", "Regardez un exemple de ce type de politique"
        )
    return Text(f"Write it as {example}", f"Écrivez-le comme {example}")


def _wrong(where: str, why: Text, fix: Text) -> PolicyError:
    what = Text(f"Cannot read '{where}'", f"« {where} » est illisible")
    return PolicyError(what, why, fix, invalid_fields=(where,))
