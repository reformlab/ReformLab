# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy sets as plain data, and the policies of a set that add up."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from reformlab.templates.exceptions import PolicyError
from reformlab.templates.policy_format import policy_from_dict, policy_to_dict
from reformlab.templates.portfolios.portfolio import PolicyPortfolio
from reformlab.templates.schema import PolicyConfig, PolicyParameters


def portfolio_to_dict(portfolio: PolicyPortfolio) -> dict[str, Any]:
    """Return a policy set as plain data."""
    return {
        "name": portfolio.name,
        "description": portfolio.description,
        "policies": [
            {
                "name": config.name,
                "policy_type": config.policy.policy_type,
                "policy": policy_to_dict(config.policy),
            }
            for config in portfolio.policies
        ],
    }


def portfolio_from_dict(data: Mapping[str, Any]) -> PolicyPortfolio:
    """Build a policy set from what ``portfolio_to_dict`` returned."""
    try:
        return PolicyPortfolio(
            name=data["name"],
            description=data.get("description", ""),
            policies=tuple(
                PolicyConfig(
                    name=item.get("name", ""),
                    policy=policy_from_dict(item["policy"], item["policy_type"], f"policies[{index}].policy"),
                )
                for index, item in enumerate(data["policies"])
            ),
        )
    except (AttributeError, KeyError, TypeError) as exc:
        raise PolicyError(
            summary="This is not a policy set",
            reason=f"its name, its policies or their type are missing ({exc!r})",
            fix="Give a name, and for each policy a policy_type and a policy",
        ) from None


# As the screen calls them
_WORDS = {"transport_fuel": "motor fuels", "heating_fuel": "heating oil"}


@dataclass(frozen=True)
class Overlap:
    """Two policies of a set that apply to the same thing in the same years: their amounts add up.

    Attributes:
        policy_indices: Positions of the two policies in the set.
        years: Years when both apply.
        categories: What both cover, empty when the policies do not say what they cover.
        description: The same, in words for the screen.
    """

    policy_indices: tuple[int, int]
    years: tuple[int, ...]
    categories: tuple[str, ...]
    description: str


def find_overlaps(portfolio: PolicyPortfolio) -> tuple[Overlap, ...]:
    """Return the pairs of policies that apply to the same thing in the same years.

    It is not an error: the simulation adds up what each policy costs or gives. The user
    has to know it, since the same tax entered twice counts twice.
    """
    overlaps: list[Overlap] = []
    for (i, first), (j, second) in combinations(enumerate(portfolio.policies), 2):
        years = tuple(sorted(set(first.policy.rate_schedule) & set(second.policy.rate_schedule)))
        covered = [_categories(first.policy), _categories(second.policy)]
        categories = tuple(sorted(covered[0] & covered[1]))
        same_type = first.policy.policy_type == second.policy.policy_type and not all(covered)
        if not years or not (categories or same_type):
            continue
        names = " and ".join(f"{index + 1} ({config.name})" for index, config in ((i, first), (j, second)))
        subject = ", ".join(_WORDS.get(category, category.replace("_", " ")) for category in categories)
        in_a_row = len(years) > 1 and years[-1] - years[0] == len(years) - 1
        period = f"{years[0]} to {years[-1]}" if in_a_row else ", ".join(map(str, years))
        what = f"both apply to {subject}" if subject else "are of the same type"
        overlaps.append(
            Overlap(
                policy_indices=(i, j),
                years=years,
                categories=categories,
                description=f"Policies {names} {what} in {period}: their amounts add up.",
            )
        )
    return tuple(overlaps)


def _categories(policy: PolicyParameters) -> set[str]:
    """Return what a policy covers, such as motor fuel."""
    return {*getattr(policy, "covered_categories", ()), *getattr(policy, "eligible_categories", ())}
