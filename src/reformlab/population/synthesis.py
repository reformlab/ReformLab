# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Correct a population on published totals, and write down how it was built.

- ``scale_to_total`` multiplies a column by one factor, so that its total is the published one;
- ``calibrate`` changes the weights as little as possible to give several totals at once;
- ``write_population`` writes the table with its ``recipe.json``: sources, steps, assumptions, comparison with
  published figures.

``pipeline/`` makes the households one by one and writes the same recipe. Nothing is drawn at random: the same
inputs give the same file.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq

from reformlab.population.library import RECIPE_FILE, output_of
from reformlab.text import Text, Written

DATA_FILE = "data.parquet"


@dataclass(frozen=True)
class Source:
    """A public file or page. ``sha256`` is None when the figures were copied by hand.

    ``title`` is a plain string when it is the title of the publication, in its own language.
    """

    id: str
    title: Written
    url: str
    published: Written
    downloaded: Written
    licence: Written
    file: str | None = None
    sha256: str | None = None


@dataclass(frozen=True)
class Figure:
    """One figure among several, with the words that say which one."""

    label: Text
    value: Any


@dataclass(frozen=True)
class Step:
    """One operation. ``counts`` says what it did; ``seed`` is None when nothing is random."""

    method: Text
    description: Text
    counts: Sequence[Figure] = ()
    seed: int | None = None


@dataclass(frozen=True)
class Assumption:
    """A choice that changes the results, with the range of the other plausible choices.

    ``value`` is a number, a list of numbers, a ``Text`` or a list of ``Figure``. ``source`` says
    where it was read, ``assumption`` why it had to be supposed.
    """

    name: str
    label: Text
    value: Any
    unit: Text | None
    range: Text
    source: Text | None = None
    assumption: Text | None = None

    def __post_init__(self) -> None:
        if not self.range.en:
            raise ValueError(f"assumption {self.name!r} needs a range")
        if not (self.source or self.assumption):
            raise ValueError(f"assumption {self.name!r} needs a source or a reason")


@dataclass(frozen=True)
class Check:
    """A result of the population next to the published one.

    ``policy`` is the type of the only policy that it says something about: its results show the check.
    ``ours`` when nobody published the figure to compare with: we calculated it, another way or from published
    ones. It is then never called published.
    """

    name: Text
    obtained: float
    published: float
    unit: Text
    source: Text
    tolerance: float
    explanation: Text | None = None
    policy: str = ""
    ours: bool = False

    def __post_init__(self) -> None:
        if not self.passed and not self.explanation:
            raise ValueError(f"check '{self.name}' is out of tolerance: say why, or that it is not explained")

    @property
    def passed(self) -> bool:
        return bool(abs(self.obtained / self.published - 1) <= self.tolerance)  # numpy has its own true


@dataclass(frozen=True)
class Recipe:
    """All there is to know about a population.

    ``values`` gives the words for the values of a column of the table, by column then by value. A
    value without words, such as a number, is shown as it is.

    ``energy_voucher`` says what cannot be asked about this policy: a ceiling above ``highest_ceiling``, or
    who is entitled to it by one of the columns ``not_by``. ``precision`` says what a small move of a ceiling
    is worth. ``carbon_tax`` has its own ``not_by``: columns that were not used to give the energy burnt.
    ``averages``: each row is the average of many households, not one of them or households all
    alike, so that few rows can stand for a group.

    ``tables``: each line of the tables next to what the households give, ``closeness``: how many are close
    (``pipeline/compare.py``), and ``pairs``: how it is known that two columns go together.
    ``names`` gives the words for the columns that the author named.
    """

    id: str
    title: Text
    description: Text
    years: Sequence[int]
    sources: Sequence[Source]
    steps: Sequence[Step]
    assumptions: Sequence[Assumption]
    checks: Sequence[Check]
    warnings: Sequence[Text] = ()
    values: Mapping[str, Mapping[str, Text]] = field(default_factory=dict)
    energy_voucher: Mapping[str, Any] = field(default_factory=dict)
    carbon_tax: Mapping[str, Any] = field(default_factory=dict)
    averages: bool = False
    tables: Sequence[Any] = ()
    closeness: Sequence[Any] = ()
    pairs: Sequence[Any] = ()
    names: Mapping[str, Text] = field(default_factory=dict)


def scale_to_total(amounts: np.ndarray, weights: np.ndarray, total: float) -> tuple[np.ndarray, float]:
    """Multiply the amounts by one factor, so that their weighted total is ``total``.

    Returns the new amounts and the factor.
    """
    # fsum is exact, so the factor does not depend on the order of the rows or on the machine.
    before = math.fsum(amounts * weights)
    if before <= 0:
        raise ValueError(f"cannot scale to {total:g}: the amounts add up to {before:g}")
    factor = total / before
    return amounts * factor, factor


def calibrate(weights: np.ndarray, amounts: np.ndarray, totals: np.ndarray) -> np.ndarray:
    """Return the weights closest to these whose totals are the published ones.

    ``amounts`` has one line per total: what each row counts for in it. Closest in relative
    entropy, so that a weight stays above 0. Newton's method finds one multiplier per total.

    Raises:
        ValueError: If no weights give all these totals.
    """
    lines = amounts / totals[:, None]
    multipliers = np.zeros(len(totals))

    def scaled(at: np.ndarray) -> np.ndarray:
        changed: np.ndarray = weights * np.exp(np.minimum(at @ lines, 500))
        return changed

    for _ in range(100):
        now = scaled(multipliers)
        gaps = 1 - lines @ now
        if np.abs(gaps).max() < 1e-6:
            return now
        move = np.linalg.lstsq((lines * now) @ lines.T, gaps, rcond=None)[0]
        reached = multipliers.sum() - now.sum()
        # Half the move while it goes too far
        while (at := multipliers + move).sum() - scaled(at).sum() < reached and np.abs(move).max() > 1e-9:
            move = move / 2
        multipliers = at
    raise ValueError(f"no weights give all the totals: the worst gap is {np.abs(gaps).max():.1%}")


def write_population(folder: Path, table: pa.Table, recipe: Recipe) -> None:
    """Write ``data.parquet`` and ``recipe.json`` in a folder."""
    folder.mkdir(parents=True, exist_ok=True)
    pq.write_table(table.replace_schema_metadata(None), folder / DATA_FILE, compression="zstd")
    write_recipe(folder, recipe, DATA_FILE)


def write_numbered(path: Path, table: pa.Table) -> None:
    """Write a table whose rows are numbered from 1: this way, the numbers take no place."""
    others = [name for name in table.column_names if name != "household_id"]
    numbers = {"household_id": "DELTA_BINARY_PACKED"}
    pq.write_table(table, path, compression="zstd", use_dictionary=others, column_encoding=numbers)


def write_recipe(folder: Path, recipe: Recipe, data_file: str) -> None:
    """Write ``recipe.json`` for a data file already in the folder."""
    path = folder / data_file
    table = pa_csv.read_csv(path) if path.suffix == ".csv" else pq.read_table(path)
    content = asdict(recipe)
    for shown, check in zip(content["checks"], recipe.checks, strict=True):
        shown["passed"] = check.passed
        for name in ("policy", "ours"):
            if not shown[name]:
                del shown[name]
    for name in ("energy_voucher", "carbon_tax", "tables", "closeness", "pairs", "names"):
        if not content[name]:
            del content[name]
    content["output"] = output_of(path, table)
    text = json.dumps(content, indent=2, ensure_ascii=False)
    (folder / RECIPE_FILE).write_text(text + "\n", encoding="utf-8")
