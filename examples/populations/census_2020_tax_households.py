# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Count the tax households of the French census of 2020, by type: ``fr-foyers-2019/census_2020.csv``.

The census says who lives with whom, not who declares with whom. It is deduced here:

- a married couple, or one with a PACS, living together makes one tax household. Two other
  partners make two, and the children go with the first;
- a child of the family aged 18 or less in January 2020 is on the declaration of the parents, and
  so is one without a spouse, aged 19 to 21, or a student aged 19 to 25. They may choose otherwise;
- every other adult is a tax household.

Run: ``uv run python examples/populations/census_2020_tax_households.py``. It downloads 532 MB the
first time, into ``~/.reformlab/downloads``, needs 5 GB of memory and takes two minutes.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
from french_figures import POPULATIONS

from reformlab.population.download import download

URL = (
    "https://static.data.gouv.fr/resources/recensement-de-la-population-fichiers-detail-individus-"
    "localises-au-canton-ou-ville-2020-1/20231023-122841/fd-indcvi-2020.parquet"
)
FILE = Path.home() / ".reformlab" / "downloads" / "fd-indcvi-2020.parquet"
KEYS = (
    "situation", "home", "children", "adult_children", "over_65", "over_75", "pension", "works",
    "consumption_units",
)  # fmt: skip
SITUATIONS = np.array(["single", "couple", "widowed"])
HOMES = np.array(
    ["man alone", "woman alone", "couple", "couple with children", "one parent", "other",
     "with parents", "institution"]
)  # fmt: skip


def _codes(path: Path, name: str) -> pa.ChunkedArray:
    column = pq.read_table(path, columns=[name])[name]
    return column.cast(pa.string()) if pa.types.is_dictionary(column.type) else column


def _numbers(path: Path, name: str) -> np.ndarray:
    """Return a column of codes as numbers. Z, not concerned, becomes 9."""
    return pc.cast(pc.replace_substring(_codes(path, name), "Z", "9"), pa.int8()).to_numpy()


def count(path: Path) -> pa.Table:
    """Return one line per type of tax household, with their number."""
    canton = _codes(path, "CANTVILLE").combine_chunks().dictionary_encode().indices.to_numpy()
    dwelling = _codes(path, "NUMMI").combine_chunks()
    outside = pc.equal(dwelling, "Z").to_numpy(zero_copy_only=False)  # institutions, mobile homes
    number = pc.cast(pc.replace_with_mask(dwelling, pa.array(outside), "0"), pa.int64()).to_numpy()
    age, weight = _codes(path, "AGEREV").to_numpy(), _codes(path, "IPONDI").to_numpy()
    link, status, activity, family_number, sex = (
        _numbers(path, name) for name in ("LPRF", "STAT_CONJ", "TACT", "NUMF", "SEXE")
    )

    # The persons of a dwelling follow each other in the file
    key = canton.astype(np.int64) * 10**8 + number
    household = np.cumsum(np.r_[True, (key[1:] != key[:-1]) | outside[1:]]) - 1
    if len(np.unique(key[~outside])) != len(np.unique(household[~outside])):
        raise ValueError("the persons of a dwelling do not follow each other in this file")

    in_family = np.isin(link, (1, 2, 3)) & ~outside
    families, family = np.unique(
        household[in_family] * 2 + (family_number[in_family] == 2), return_inverse=True
    )

    def by_family(persons: np.ndarray) -> np.ndarray:
        return np.bincount(family, persons[in_family], len(families))

    def place(persons: np.ndarray) -> np.ndarray:
        """Return the row of this person in each family, -1 without one."""
        rows, places = np.flatnonzero(in_family & persons), np.full(len(families), -1)
        places[family[np.cumsum(in_family)[rows] - 1]] = rows
        return places

    first, partner, child = link == 1, link == 2, link == 3
    minor = child & (age <= 18)
    student = activity == 22
    attached = child & ~np.isin(status, (1, 2)) & (age >= 19) & ((age <= 21) | (student & (age <= 25)))
    independent = child & ~minor & ~attached
    head, spouse = place(first), place(partner)
    two = spouse >= 0
    joint = two & np.isin(status[head], (1, 2))  # married or PACS
    children, adults = by_family(minor), by_family(attached)
    with_children = children + adults + by_family(independent) > 0
    homes = np.where(two, np.where(with_children, 3, 2), 4)
    units = 1 + 0.5 * two + 0.5 * by_family(child & (age >= 14)) + 0.3 * by_family(child & (age < 14))
    shared = np.where(two & ~joint, units / 2, units)  # two declarations share the units of the home

    blocks = []

    def add(
        who: np.ndarray, home: np.ndarray, share: np.ndarray, others: np.ndarray, *under: np.ndarray
    ) -> None:
        """Add tax households: who declares, their spouse or -1, children and adult children."""
        has_spouse = others >= 0

        def either(persons: np.ndarray) -> np.ndarray:
            return persons[who] | (has_spouse & persons[others])

        situation = np.where(has_spouse, 1, np.where(status[who] == 4, 2, 0))
        over_65 = (age[who] >= 65).astype(int) + (has_spouse & (age[others] >= 65))
        activities = (either(age >= 75), either(activity == 21), either(np.isin(activity, (11, 12))))
        keys = (situation, home, *under, over_65, *activities, share * 10)
        blocks.append(np.column_stack([*keys, weight[who]]))

    none = np.zeros(len(families))
    add(head, homes, shared, np.where(joint, spouse, -1), np.minimum(children, 4), np.minimum(adults, 2))
    apart = two & ~joint
    add(spouse[apart], homes[apart], shared[apart], none[apart].astype(int) - 1, none[apart], none[apart])
    size = np.bincount(household)
    adult = age >= 19
    for persons, home in (
        (independent & in_family, 6), (~in_family & ~outside & adult, 5), (outside & adult, 7)
    ):  # fmt: skip
        who = np.flatnonzero(persons)
        alone = (home == 5) & (size[household[who]] == 1)
        zero = np.zeros(len(who))
        add(who, np.where(alone, sex[who] - 1, home), zero + 1, zero.astype(int) - 1, zero, zero)

    lines = np.concatenate(blocks)
    types, inverse = np.unique(np.round(lines[:, :-1]).astype(int), axis=0, return_inverse=True)
    columns = dict(zip(KEYS, types.T, strict=True))
    return pa.table(
        {
            **columns,
            "situation": SITUATIONS[columns["situation"]],
            "home": HOMES[columns["home"]],
            "consumption_units": columns["consumption_units"] / 10,
            "tax_households": np.bincount(inverse.ravel(), lines[:, -1]).round(1),
        }
    )


if __name__ == "__main__":
    source = download(URL, FILE)
    types = count(source.path)
    target = Path(*sys.argv[1:2] or [POPULATIONS / "fr-foyers-2019"]) / "census_2020.csv"
    pa_csv.write_csv(types, target, pa_csv.WriteOptions(quoting_style="none"))
    print(f"{types.num_rows} types written to {target}. SHA-256 of the census: {source.sha256}")
