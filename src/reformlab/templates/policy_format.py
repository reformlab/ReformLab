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
    TaxBenefitParameters,
    parameters_class,
)
from reformlab.templates.tax_benefit import TAX_PARAMETERS
from reformlab.text import Text

# In files, what is done with the revenue can be a block: ``redistribution: {type: lump_sum}``.
_REDISTRIBUTION_FIELDS = {"type": "redistribution_type", "income_weights": "income_weights"}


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
        raise _wrong(f"{where}_type", str(exc), "Use one of the types of the catalogue") from None

    data = _mapping(data, where)
    if "redistribution" in data and cls is CarbonTaxParameters:
        block = _mapping(data["redistribution"], f"{where}.redistribution")
        _check_names(block, _REDISTRIBUTION_FIELDS, f"{where}.redistribution")
        data = {key: value for key, value in data.items() if key != "redistribution"}
        data |= {_REDISTRIBUTION_FIELDS[key]: value for key, value in block.items()}

    kinds = get_type_hints(cls)
    if policy_type:
        names_known = [field.name for field in fields(cls)]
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
        raise _wrong(where, str(exc), "Correct this parameter") from None
    if isinstance(policy, TaxBenefitParameters) and not policy.changes:
        fix = f"Give a new value to one or more of these: {', '.join(TAX_PARAMETERS)}"
        raise _wrong(f"{where}.changes", "it is empty: this reform would change nothing", fix)
    return policy


def _check_names(given: Iterable[str], known: Collection[str], where: str) -> None:
    for name in given:
        if name not in known:
            raise _wrong(
                f"{where}.{name}", "there is no parameter with this name", f"Use one of: {', '.join(known)}"
            )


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
        if isinstance(value, bool):  # Python would read true as 1, so as a rate of 100 %
            raise TypeError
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
