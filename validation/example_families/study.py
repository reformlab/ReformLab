# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Example families, against the figures printed by the DREES and by service-public.gouv.fr.

``published.csv`` holds the 239 figures, each with its source and its tolerance, set before any calculation.
Nothing to download: the figures were read in the pages, whose addresses are in ``validation/README.md``.
Wages are in times the gross minimum wage of the month for a full-time job. ``taken_off`` is what a published
figure holds and ReformLab leaves out: the Christmas bonus, and the increase for independent living.

A ``measure`` is one of these:

- ``month``: an amount in EUR per month.
- ``by_unit``: a disposable income for each consumption unit of the family.
- ``stops_at``: the first net wage without the benefit, in % of the net minimum wage, by steps of 2.5.
- ``falls_by``: the fall of the disposable income over the next step of 2.5 %.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any

import numpy as np

from reformlab.computation.example_families import Adult, Family, amounts, lasting
from reformlab.templates.benefits import LINES

HERE = Path(__file__).resolve().parent
_STEP = 0.025
_FAMILY_BENEFITS = ("family_allowances", "single_parent_support", "school_start")
_MEASURES = {
    "month": "EUR a month",
    "by_unit": "EUR a month for each consumption unit",
    "stops_at": "stops at, % of the net minimum wage",
    "falls_by": "falls when the RSA stops by, EUR a month",
}

Row = dict[str, str]


def published() -> list[Row]:
    """Return the published figures, in the order of the file."""
    with (HERE / "published.csv").open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def expected(line: Row) -> float:
    """Return a published figure without what ReformLab leaves out."""
    return float(line["printed"]) - float(line["taken_off"])


def obtained(law: Any) -> list[float]:
    """Return the figure of ReformLab for each line of ``published.csv``, with this law of OpenFisca."""
    lines = published()
    found = [0.0] * len(lines)
    for month, change in dict.fromkeys((line["month"], line["change"]) for line in lines):
        scale = law.get_parameters_at_instant(f"{month}-01")
        full_time = float(scale.marche_travail.salaire_minimum.smic.smic_b_mensuel)
        families, of_line = [Family((Adult(wage=full_time),), home="lodged")], {}  # for the net wage
        for rank, line in enumerate(lines):
            if (line["month"], line["change"]) == (month, change):
                wages = _wages(line)
                of_line[rank] = slice(len(families), len(families) + len(wages))
                families += [_family(line, wage * full_time) for wage in wages]
        values = dict(part.split("=") for part in change.split(";") if part)
        with_change = lasting(law, month, {path: float(value) for path, value in values.items()})
        results = amounts(with_change, families, month)
        results["family_benefits"] = sum(results[name] for name in _FAMILY_BENEFITS)
        for rank, rows in of_line.items():
            shares = results["net_wages"][rows] / results["net_wages"][0] * 100
            found[rank] = _measured(lines[rank], results[lines[rank]["benefit"]][rows], shares)
    return found


def _wages(line: Row) -> list[float]:
    if line["measure"] == "stops_at":
        return [_STEP * step for step in range(121)]
    wage = float(line["wage"])
    return [wage, wage + _STEP] if line["measure"] == "falls_by" else [wage]


def _family(line: Row, wage: float) -> Family:
    first, *others = map(int, line["ages"].split())
    head = Adult(first, wage, float(line["pension"]), line["disabled"] == "1")
    children = tuple(map(int, line["children"].split()))
    home = "tenant" if line["tenure"] == "tenant" else "lodged"
    return Family((head, *map(Adult, others)), children, home, float(line["rent"]))


def _measured(line: Row, amount: np.ndarray, shares: np.ndarray) -> float:
    if line["measure"] == "by_unit":
        adults, children = len(line["ages"].split()), len(line["children"].split())
        return float(amount[0] / (1 + 0.5 * (adults - 1) + 0.3 * children))
    if line["measure"] == "falls_by":
        return float(amount[0] - amount[1])
    if line["measure"] == "stops_at":  # after the last wage with the benefit: at zero, some have not started
        return round(float(shares[np.flatnonzero(amount > 0).max() + 1]), 1)
    return float(amount[0])


def within(line: Row, ours: float) -> bool:
    """Say whether our figure is within the tolerance of a published one."""
    return abs(ours - expected(line)) <= float(line["tolerance"])


def figures(law: Any) -> list[tuple[str, float, float, int, str]]:
    """Return each figure: its name, the published value, ours, the decimals, and its origin."""
    rows = []
    for line, ours in zip(published(), obtained(law), strict=True):
        benefit = LINES[line["benefit"]].label.en if line["benefit"] in LINES else line["benefit"]
        wage = f", {float(line['wage']):g} minimum wage" if float(line["wage"] or 0) else ""
        pension = f", pension {line['pension']}" if float(line["pension"]) else ""
        name = f"{line['case']}, {line['month']}{wage}{pension}{', reform' if line['change'] else ''}"
        how = line["source"]
        if float(line["taken_off"]):
            how += f"; {line['printed']} printed, {line['taken_off']} taken off"
        if not within(line, ours):
            how += f"; **out of** the tolerance of {line['tolerance']}"
        label = f"{name}: {benefit.replace('_', ' ')}, {_MEASURES[line['measure']]}"
        rows.append((label, expected(line), ours, 1 if line["measure"] == "stops_at" else 2, how))
    return rows


if __name__ == "__main__":
    from openfisca_france import FranceTaxBenefitSystem

    from reformlab.computation.openfisca_corrections import corrected
    from reformlab.interfaces.api import create_adapter

    sys.path.insert(0, str(HERE.parent))
    from report import Figure, write

    write(
        HERE / "result.md",
        "Example families: ours against the published figures",
        HERE / "published.csv",
        f"ReformLab, `computation/example_families.py`, with {create_adapter().version()}",
        [Figure(*figure) for figure in figures(corrected(FranceTaxBenefitSystem()))],
    )
