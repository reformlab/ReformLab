# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What every reform of a law that OpenFisca computes has in common: the law with other values."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from reformlab.computation.exceptions import ApiMappingError
from reformlab.templates.current_law import COMPARISON_POINT
from reformlab.templates.schema import LawReform
from reformlab.text import Text

_SHOWN = ("name", "label", "unit", "in_force")


def with_changes(law: Any, reform: LawReform) -> Any:
    """Return the same law with the values of the reform, for its year.

    A value that the law changes within the year changes from the same month: the one in force, given again,
    changes nothing.
    """
    from openfisca_core.periods import instant
    from openfisca_core.reforms import Reform

    known = {parameter.name: parameter for parameter in reform.can_change}

    def change(parameters: Any) -> Any:
        for name, value in reform.changes.items():
            node = parameters
            for part in known[name].path.split("."):
                key, _, rank = part.partition("[")
                node = getattr(node, key)
                node = node.brackets[int(rank[:-1])] if rank else node
            start, stop = f"{reform.year}-{known[name].since:02d}-01", f"{reform.year}-12-31"
            node.update(start=instant(start), stop=instant(stop), value=value)
        return parameters

    class Changed(Reform):  # type: ignore[misc]
        def apply(self) -> None:
            self.modify_parameters(modifier_function=change)

    return Changed(law)


def comparison(reform: LawReform, law: Text) -> dict[str, Any]:
    """Return the entry of the manifest that says what the reform changes, and in which law."""
    known = {parameter.name: parameter for parameter in reform.can_change}
    return {
        COMPARISON_POINT: {
            "point": "law_before",
            "law": law,
            "changes": [
                {key: value for key, value in asdict(known[name]).items() if key in _SHOWN}
                | {"new_value": value}
                for name, value in reform.changes.items()
            ],
        }
    }


def refuse_year(reform: LawReform, year: int) -> ApiMappingError:
    """Say why a reform is not simulated in a year."""
    return ApiMappingError(
        Text(
            f"{reform.reform.en} is not simulated in {year}",
            f"{reform.reform.fr} n'est pas simulée en {year}",
        ),
        Text(
            f"The incomes and the law are those of {reform.year}, and nothing says how they change in other "
            "years",
            f"Les revenus et la loi sont ceux de {reform.year}, et rien ne dit comment ils changent les "
            "autres années",
        ),
        Text(
            f"Simulate {reform.year} alone: it is the first year and the last one",
            f"Ne simulez que {reform.year} : c'est la première année et la dernière",
        ),
    )
