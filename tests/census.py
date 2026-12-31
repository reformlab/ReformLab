# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Invented persons, in the columns and codes of the census file of INSEE: nobody real is in the tests."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

# Family, place in it, year of birth, activity, full or part time, contract, union, sex.
# The codes: fr_families_2019_inputs.py
Person = tuple[int, int, int, str, str, str, str, str]
_NAMES = ("NUMMI", "LPRF", "AGED", "TACT", "TP", "EMPL", "STAT_CONJ", "SEXE")
_SAME = {"CANTVILLE": "0101", "METRODOM": "M", "NUMF": "1", "STOCD": "22", "HLML": "1", "IPONDI": 10.0}


def write_census(path: Path, persons: list[Person]) -> Path:
    """Write these persons as INSEE does. Each family is alone in its home."""
    columns: dict[str, list[Any]] = {name: [] for name in _NAMES}
    for family, place, born, *codes in persons:
        values = (str(family), str(place), 2020 - born, *codes)
        for name, value in zip(_NAMES, values, strict=True):
            columns[name].append(value)
    same = {name: [value] * len(persons) for name, value in _SAME.items()}
    pq.write_table(pa.table(columns | same), path)
    return path


def _contract(activity: str) -> str:
    return "16" if activity == "11" else "ZZ"


def made_up_persons(families: int) -> list[Person]:
    """Return families of every sort: couples and lone parents, with 1 to 7 children, with a job or not."""
    draw, persons = random.Random(2026), []
    for family in range(1, families + 1):
        two = draw.random() < 0.75
        union = draw.choice("1123") if two else "6"
        mother, father = draw.randint(1965, 1995), draw.randint(1960, 1995)
        works = [draw.choices(("11", "12", "21"), (6, 1, 1))[0] for _ in range(2)]
        times = [
            draw.choices("12", odds)[0] if job == "11" else "Z" for job, odds in zip(works, ((2, 1), (12, 1)))
        ]
        persons.append((family, 1, mother, works[0], times[0], _contract(works[0]), union, "2"))
        if two:
            persons.append((family, 2, father, works[1], times[1], _contract(works[1]), union, "1"))
        born = draw.randint(1998, 2019)
        for _ in range(draw.choices(range(1, 8), (38, 41, 14, 4, 1, 1, 1))[0]):
            grown = born <= 2003
            works_too = grown and draw.random() < 0.15
            job = ("11", draw.choice("112"), draw.choice(("11", "15"))) if works_too else ("22", "Z", "ZZ")
            persons.append((family, 3, born, *job, "6", draw.choice("12")))
            born = min(born + draw.choice((0, 1, 2, 2, 3, 4)), 2019)
    return persons
