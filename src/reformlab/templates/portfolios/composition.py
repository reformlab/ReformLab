# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy sets as plain data, and the policies of a set that add up."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from reformlab.templates.exceptions import PolicyError
from reformlab.templates.policy_format import plain, policy_from_dict, policy_to_dict
from reformlab.templates.portfolios.portfolio import PolicyPortfolio
from reformlab.templates.schema import PolicyConfig, PolicyParameters
from reformlab.text import Text, in_both, listed, read_written


def portfolio_to_dict(portfolio: PolicyPortfolio) -> dict[str, Any]:
    """Return a policy set as plain data."""
    return {
        "name": plain(portfolio.name),
        "description": plain(portfolio.description),
        "policies": [
            {
                "name": plain(config.name),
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
            name=read_written(data["name"]),
            description=read_written(data.get("description", "")),
            policies=tuple(
                PolicyConfig(
                    name=read_written(item.get("name", "")),
                    policy=policy_from_dict(item["policy"], item["policy_type"], f"policies[{index}].policy"),
                )
                for index, item in enumerate(data["policies"])
            ),
        )
    except (AttributeError, KeyError, TypeError) as exc:
        raise PolicyError(
            Text("This is not a policy set", "Ce n'est pas un ensemble de politiques"),
            Text(
                f"Its name, its policies or their type are missing ({exc!r})",
                f"Son nom, ses politiques ou leur type manquent ({exc!r})",
            ),
            Text(
                "Give a name, and for each policy a policy_type and a policy",
                "Donnez un nom, et pour chaque politique un policy_type et une policy",
            ),
        ) from None


# As the screen calls them
_WORDS = {
    "transport_fuel": Text("motor fuels", "les carburants"),
    "heating_fuel": Text("heating oil", "le fioul domestique"),
    "natural_gas": Text("natural gas", "le gaz naturel"),
}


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
    description: Text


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
        one, other = in_both(first.name), in_both(second.name)
        subject = listed([_WORDS.get(category, category.replace("_", " ")) for category in categories])
        overlaps.append(
            Overlap(
                policy_indices=(i, j),
                years=years,
                categories=categories,
                description=Text(
                    f"Policies {i + 1} ({one.en}) and {j + 1} ({other.en}) "
                    f"{f'both apply to {subject.en}' if categories else 'are of the same type'} "
                    "in the same years: their amounts add up.",
                    f"Les politiques {i + 1} ({one.fr}) et {j + 1} ({other.fr}) "
                    f"{f'portent toutes deux sur {subject.fr}' if categories else 'sont du même type'}, "
                    "les mêmes années : leurs montants s'additionnent.",
                ),
            )
        )
    return tuple(overlaps)


def _categories(policy: PolicyParameters) -> set[str]:
    """Return what a policy covers, such as motor fuel."""
    return {*getattr(policy, "covered_categories", ()), *getattr(policy, "eligible_categories", ())}
