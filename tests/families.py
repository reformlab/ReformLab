# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Families written by hand, as a table of families gives them."""

from __future__ import annotations

from typing import Any

import pyarrow as pa

from reformlab.population.table import MOST_CHILDREN


def families(*rows: dict[str, Any]) -> pa.Table:
    """Return one row per family. ``born`` lists the children, as ("2010-05", "2013-02"), ``jobs`` theirs."""
    lines = []
    for number, row in enumerate(rows, 1):
        given = {"family_type": "married or PACS", "income_2017": 10_000.0, "part_1": 0.6} | row
        born = [tuple(map(int, date.split("-"))) for date in given.pop("born")]
        jobs = [*given.pop("jobs", ()), *[0] * MOST_CHILDREN]
        two = given["family_type"] != "one parent"
        dates = born + [(0, 0)] * (MOST_CHILDREN - len(born))
        lines.append(
            {
                "household_id": number,
                "household_weight": 1.0,
                "income": given["income_2017"],
                "consumption_units": 1.0 + 0.5 * two + 0.3 * len(born),
                "age_1": 40,
                "age_2": 40 * two,
                "children": len(born),
                **{f"born_{child}": year for child, (year, _) in enumerate(dates, 1)},
                **{f"month_{child}": month for child, (_, month) in enumerate(dates, 1)},
                **{f"child_work_{child}": jobs[child - 1] for child in range(1, MOST_CHILDREN + 1)},
            }
            | given
            | ({} if two else {"part_1": 1.0})
        )
    return pa.Table.from_pylist(lines)
