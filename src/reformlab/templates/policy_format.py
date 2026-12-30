# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy parameters as plain data: one writer and one reader, for files, the browser and manifests."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import fields
from typing import Any, get_args, get_origin, get_type_hints

from reformlab.templates.exceptions import PolicyError, TemplateError
from reformlab.templates.schema import (
    CarbonTaxParameters,
    PolicyParameters,
    RebateParameters,
    parameters_class,
)

# In files, what is done with the revenue can be a block: ``redistribution: {type: lump_sum}``.
_REDISTRIBUTION_FIELDS: dict[type[PolicyParameters], dict[str, str]] = {
    CarbonTaxParameters: {"type": "redistribution_type", "income_weights": "income_weights"},
    RebateParameters: {"type": "rebate_type", "income_weights": "income_weights"},
}


def policy_to_dict(policy: PolicyParameters) -> dict[str, Any]:
    """Return every parameter as plain data. Years become text, as JSON wants them."""
    return {field.name: _plain(getattr(policy, field.name)) for field in fields(policy)}


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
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
        raise _wrong(f"{where}_type", str(exc), "Use one of the types of the catalogue") from None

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
        raise _wrong(where, str(exc), "Correct this parameter") from None


def _read(value: Any, kind: Any, where: str) -> Any:
    """Convert a value to the type that the class of the policy declares."""
    if get_origin(kind) is dict:
        key_kind, item_kind = get_args(kind)
        items = _mapping(value, where).items()
        return {_read(key, key_kind, where): _read(item, item_kind, where) for key, item in items}
    if get_origin(kind) is tuple:
        if not isinstance(value, (list, tuple)):
            raise _wrong(where, f"it must be a list, not {value!r}", "Give a list")
        return tuple(_read(item, get_args(kind)[0], where) for item in value)
    if kind not in (int, float, str):
        return value
    try:
        return kind(value)
    except (TypeError, ValueError):
        expected = {int: "a whole number", float: "a number"}.get(kind, "text")
        raise _wrong(where, f"{value!r} is not {expected}", f"Give {expected}") from None


def _mapping(value: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise _wrong(where, f"it must give a value for each name, not {value!r}", "Give names and values")
    return value


def _wrong(where: str, reason: str, fix: str) -> PolicyError:
    return PolicyError(summary=f"Cannot read '{where}'", reason=reason, fix=fix, invalid_fields=(where,))
