# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Read and write a scenario, a policy and its years, as a YAML file."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

import yaml

from reformlab.templates.exceptions import PolicyError
from reformlab.templates.policy_format import plain, policy_from_dict, policy_to_dict
from reformlab.templates.schema import OfficialCost, Scenario, YearSchedule
from reformlab.text import Text, listed, read_written, said

_REQUIRED = ("name", "policy_type", "year_schedule", "policy")


def load_scenario_template(path: str | Path) -> Scenario:
    """Read a scenario, or raise a PolicyError that names the file and the field to correct."""
    path = Path(path)
    data = read_yaml(path)
    missing = tuple(name for name in _REQUIRED if not data.get(name))
    if missing:
        names = listed(missing)
        raise PolicyError(
            _unreadable(path),
            Text(f"Nothing is given for {names.en}", f"Rien n'est indiqué pour {names.fr}"),
            Text("Complete these fields", "Complétez ces champs"),
            invalid_fields=missing,
        )
    policy = policy_from_dict(data["policy"], str(data["policy_type"]))
    try:
        years = YearSchedule(int(data["year_schedule"]["start_year"]), int(data["year_schedule"]["end_year"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise PolicyError(
            _unreadable(path),
            Text(f"The years are not valid ({exc!r})", f"Les années ne sont pas valides ({exc!r})"),
            Text(
                "Give year_schedule a start_year and an end_year",
                "Donnez à year_schedule un start_year et un end_year",
            ),
            invalid_fields=("year_schedule",),
        ) from None
    try:
        name, description = (read_written(data.get(key, ""), key) for key in ("name", "description"))
        if cost := data.get("official_cost"):
            losers = read_written(cost.get("losers", ""), "losers")
            cost = OfficialCost(cost["amount"], cost["source"], losers)
    except TypeError as exc:
        why = said(exc)
        raise PolicyError(
            _unreadable(path),
            why,
            Text("Give a text, or one for en and one for fr", "Donnez un texte, ou un pour en et un pour fr"),
            invalid_fields=("name", "description"),
        ) from None
    return Scenario(name, years, policy, description, cost or None)


def dump_scenario_template(scenario: Scenario, path: str | Path) -> None:
    """Write a scenario so that ``load_scenario_template`` reads the same one."""
    data = {
        "name": plain(scenario.name),
        "description": plain(scenario.description),
        "policy_type": scenario.policy.policy_type,
        "year_schedule": {
            "start_year": scenario.year_schedule.start_year,
            "end_year": scenario.year_schedule.end_year,
        },
        "policy": policy_to_dict(scenario.policy),
    }
    if scenario.official_cost:
        cost = scenario.official_cost
        data["official_cost"] = {**asdict(cost), "losers": plain(cost.losers)}
    Path(path).write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def read_yaml(path: Path) -> dict[str, Any]:
    """Read a YAML file of names and values."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise PolicyError(
            _unreadable(path),
            Text.same(str(exc)),
            Text("Give an existing YAML file", "Donnez un fichier YAML qui existe"),
        ) from None
    if not isinstance(data, dict):
        raise PolicyError(
            _unreadable(path),
            Text("It does not hold names and values", "Il ne contient pas des noms et des valeurs"),
            Text(
                "Write a YAML mapping, with a name and a policy",
                "Écrivez des noms et des valeurs en YAML, avec un nom et une politique",
            ),
        )
    return data


def _unreadable(path: Path) -> Text:
    return Text(f"Cannot read '{path.name}'", f"« {path.name} » est illisible")
