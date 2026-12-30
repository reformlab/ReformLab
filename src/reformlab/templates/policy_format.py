# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy parameters as plain data: one writer and one reader, for files, the browser and manifests."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, fields
from typing import Any, get_args, get_origin, get_type_hints

from reformlab.templates.exceptions import PolicyError, TemplateError
from reformlab.templates.schema import (
    CarbonTaxParameters,
    PolicyParameters,
    RebateParameters,
    parameters_class,
)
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
        data: Parameters by name. A name that this type of policy does not have is ignored.
        policy_type: Such as "carbon_tax". None builds only what all policies have in common.
        where: Where ``data`` comes from, to name the wrong field in errors.
    """
    try:
        cls = parameters_class(policy_type) if policy_type else PolicyParameters
    except TemplateError as exc:
        fix = Text("Use one of the types of the catalogue", "Prenez un des types du catalogue")
        raise _wrong(f"{where}_type", said(exc), fix) from None

    data = _mapping(data, where)
    if "redistribution" in data and cls in _REDISTRIBUTION_FIELDS:
        block = _mapping(data["redistribution"], f"{where}.redistribution")
        names = _REDISTRIBUTION_FIELDS[cls]
        data = {**data, **{names[key]: value for key, value in block.items() if key in names}}

    kinds = get_type_hints(cls)
    values = {
        field.name: _read(data[field.name], kinds[field.name], f"{where}.{field.name}")
        for field in fields(cls)
        if field.name in data
    }
    try:
        return cls(**{"rate_schedule": {}, **values})
    except (TemplateError, TypeError, ValueError) as exc:
        raise _wrong(where, said(exc), Text("Correct this parameter", "Corrigez ce paramètre")) from None


def _read(value: Any, kind: Any, where: str) -> Any:
    """Convert a value to the type that the class of the policy declares."""
    if get_origin(kind) is dict:
        key_kind, item_kind = get_args(kind)
        items = _mapping(value, where).items()
        return {_read(key, key_kind, where): _read(item, item_kind, where) for key, item in items}
    if get_origin(kind) is tuple:
        if not isinstance(value, (list, tuple)):
            why = Text(f"It must be a list, not {value!r}", f"Il faut une liste, pas {value!r}")
            raise _wrong(where, why, Text("Give a list", "Donnez une liste"))
        return tuple(_read(item, get_args(kind)[0], where) for item in value)
    if kind not in (int, float, str):
        return value
    try:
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


def _mapping(value: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        why = Text(
            f"It must give a value for each name, not {value!r}",
            f"Il faut une valeur pour chaque nom, pas {value!r}",
        )
        raise _wrong(where, why, Text("Give names and values", "Donnez des noms et des valeurs"))
    return value


def _wrong(where: str, why: Text, fix: Text) -> PolicyError:
    what = Text(f"Cannot read '{where}'", f"« {where} » est illisible")
    return PolicyError(what, why, fix, invalid_fields=(where,))
