# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Example families, against the figures printed by the DREES and other public services.

``published.csv`` holds the 239 figures, each with its source and its tolerance, set before any calculation.
Wages are in times the gross minimum wage of the month, for a full-time job. ``taken_off`` is what the
published figure holds and ReformLab leaves out: the Christmas bonus, the increase for independent living.

- ``month``: an amount in EUR per month.
- ``by_unit``: a disposable income for each consumption unit of the family.
- ``stops_at``: the first net wage without the benefit, in % of the net minimum wage, by steps of 2.5.
- ``falls_by``: the fall of the disposable income over the next step of 2.5 %.
"""

from __future__ import annotations

import csv
import runpy
from pathlib import Path
from typing import Any

import numpy as np

from reformlab.computation.example_families import Adult, Family, amounts, lasting

FOLDER = Path(__file__).parent
_STEPS = np.arange(0, 3.001, 0.025)
_FAMILY = ("family_allowances", "family_supplement", "single_parent_support", "school_start", "young_child")

Row = dict[str, str]


def published() -> list[Row]:
    """Return the published figures, in the order of the file."""
    with (FOLDER / "published.csv").open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def minimum_wage(law: Any, month: str) -> float:
    """Return the gross minimum wage of a month for a full-time job."""
    return float(law.get_parameters_at_instant(f"{month}-01").marche_travail.salaire_minimum.smic.smic_b_mensuel)


def obtained(law: Any) -> list[float]:
    """Return the figure of ReformLab for each line of ``published.csv``."""
    lines = published()
    found = [0.0] * len(lines)
    for month, change in dict.fromkeys((line["month"], line["change"]) for line in lines):
        places = [i for i, line in enumerate(lines) if (line["month"], line["change"]) == (month, change)]
        smic = minimum_wage(law, month)
        families, starts = [_family(law, "1", month)], []
        for i in places:
            starts.append(len(families))
            families += [_family(law, str(wage), month, lines[i]) for wage in _wages(lines[i])]
        values = dict(part.split("=") for part in change.split(";") if part)
        scale = lasting(law, month, {path: float(value) for path, value in values.items()})
        results = amounts(scale, families, month)
        results["family_benefits"] = sum(results[name] for name in _FAMILY)
        results["net_wages %"] = results["net_wages"] / results["net_wages"][0] * 100
        for i, start in zip(places, starts, strict=True):
            of_line = {name: one[start : start + len(_wages(lines[i]))] for name, one in results.items()}
            found[i] = _measured(lines[i], of_line)
        assert smic > 0
    return found


def _wages(line: Row) -> list[float]:
    if line["measure"] == "stops_at":
        return list(_STEPS)
    wage = float(line["wage"])
    return [wage, wage + 0.025] if line["measure"] == "falls_by" else [wage]


def _family(law: Any, wage: str, month: str, line: Row | None = None) -> Family:
    first = {"wage": float(wage) * minimum_wage(law, month)}
    if line is None:  # one person at the minimum wage, to know the net one
        return Family((Adult(**first),), home="lodged")
    ages = [int(age) for age in line["ages"].split()]
    head = Adult(ages[0], first["wage"], float(line["pension"]), line["disabled"] == "1")
    children = tuple(int(age) for age in line["children"].split())
    tenure = "tenant" if line["tenure"] == "tenant" else "lodged"
    return Family((head, *map(Adult, ages[1:])), children, tenure, float(line["rent"]), 2)


def _measured(line: Row, results: dict[str, Any]) -> float:
    amount = results[line["benefit"]]
    if line["measure"] == "by_unit":
        return float(amount[0] / (1 + 0.5 * (len(line["ages"].split()) - 1) + 0.3 * len(line["children"].split())))
    if line["measure"] == "falls_by":
        return float(amount[0] - amount[1])
    if line["measure"] == "stops_at":  # zero without any wage does not count: the benefit has not started
        last = int(np.flatnonzero(amount > 0).max())
        return float(results["net_wages %"][last + 1])
    return float(amount[0])


def compared(law: Any) -> list[tuple[Row, float, bool]]:
    """Return each published line with our figure, and whether it is within the tolerance."""
    return [
        (line, ours, abs(ours - float(line["printed"]) + float(line["taken_off"])) <= float(line["tolerance"]))
        for line, ours in zip(published(), obtained(law), strict=True)
    ]
