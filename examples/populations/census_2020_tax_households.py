# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Read the French census of 2020 once, for the populations that need to know who declares with whom.

- ``fr-foyers-2019/census_2020.csv`` counts the tax households, by type;
- ``fr-households-2019`` starts from the homes one by one, see ``read_homes``;
- ``fr-types-2019/inputs/homes_2020.parquet`` counts the homes, with the tax household that holds the
  electricity contract: the energy voucher depends on it. The tables next to it count the same homes two
  columns at a time: ``size_cars.csv``, ``dwelling_heating.csv``...

The census says who lives with whom, not who declares with whom. It is deduced here:

- a married couple, or one with a PACS, living together makes one tax household. Two other
  partners make two, and the children go with the first;
- a child of the family aged 18 or less in January 2020 is on the declaration of the parents, and
  so is one without a spouse, aged 19 to 21, or a student aged 19 to 25. They may choose otherwise;
- every other adult is a tax household.

Run: ``uv run python examples/populations/census_2020_tax_households.py``. It downloads 532 MB the
first time, into ``~/.reformlab/downloads``, needs 4 GB of memory and takes one minute.
"""

from __future__ import annotations

import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, NamedTuple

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
_JOINT = (1, 2)  # married or with a PACS

HOMES_FILE = "homes_2020.parquet"


def _codes(path: Path, name: str) -> pa.ChunkedArray:
    column = pq.read_table(path, columns=[name])[name]
    return column.cast(pa.string()) if pa.types.is_dictionary(column.type) else column


def _numbers(path: Path, name: str) -> np.ndarray:
    """Return a column of codes as numbers. X and Z, not concerned, become 9."""
    return pc.cast(pc.replace_substring_regex(_codes(path, name), "[XZ]", "9"), pa.int8()).to_numpy()


def _count(columns: dict[str, np.ndarray], weights: np.ndarray) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Return each combination of values once, in order, and the sum of its weights.

    A combination is written as one number: comparing whole lines would take twice the memory.
    """
    sizes = [int(values.max()) + 1 for values in columns.values()]
    codes = np.zeros(len(weights), dtype=np.int64)
    for size, values in zip(sizes, columns.values(), strict=True):
        codes = codes * size + values.astype(np.int64)
    combinations, inverse = np.unique(codes, return_inverse=True)
    found = {}
    for name, size in reversed(list(zip(columns, sizes, strict=True))):
        combinations, found[name] = np.divmod(combinations, size)
    return {name: found[name] for name in columns}, np.bincount(inverse, weights).round(1)


class Persons(NamedTuple):
    """The persons of the census. Those of a dwelling follow each other."""

    household: np.ndarray  # number of the dwelling
    outside: np.ndarray  # in an institution or a mobile home
    age: np.ndarray
    weight: np.ndarray
    link: np.ndarray  # 1 and 2 for the partners of a family, or its only parent, 3 for a child
    status: np.ndarray  # 1 married, 2 with a PACS, 4 widowed
    activity: np.ndarray  # 11 works, 12 unemployed, 21 on a pension, 22 student
    family: np.ndarray  # 1 or 2 in the dwelling
    sex: np.ndarray

    def attached(self) -> np.ndarray:
        """Return the children aged 19 or more who are on the declaration of their parents."""
        student = self.activity == 22
        single = ~np.isin(self.status, _JOINT)
        young = (self.age <= 21) | (student & (self.age <= 25))
        return np.asarray((self.link == 3) & single & (self.age >= 19) & young)


def read_persons(path: Path) -> Persons:
    """Read the persons of the census and put those of a dwelling together."""
    canton = _codes(path, "CANTVILLE").combine_chunks().dictionary_encode().indices.to_numpy()
    dwelling = _codes(path, "NUMMI").combine_chunks()
    outside = pc.equal(dwelling, "Z").to_numpy(zero_copy_only=False)  # institutions, mobile homes
    number = pc.cast(pc.replace_with_mask(dwelling, pa.array(outside), "0"), pa.int64()).to_numpy()
    key = canton.astype(np.int64) * 10**8 + number
    household = np.cumsum(np.r_[True, (key[1:] != key[:-1]) | outside[1:]]) - 1
    if len(np.unique(key[~outside])) != len(np.unique(household[~outside])):
        raise ValueError("the persons of a dwelling do not follow each other in this file")
    age, weight = (_codes(path, name).to_numpy() for name in ("AGEREV", "IPONDI"))
    codes = (_numbers(path, name) for name in ("LPRF", "STAT_CONJ", "TACT", "NUMF", "SEXE"))
    return Persons(household, outside, age, weight, *codes)


def tax_households(persons: Persons) -> pa.Table:
    """Return one line per type of tax household, with their number."""
    household, outside, age, weight, link, status, activity, family_number, sex = persons
    in_family = np.isin(link, (1, 2, 3)) & ~outside
    families, family = np.unique(
        household[in_family] * 2 + (family_number[in_family] == 2), return_inverse=True
    )

    def by_family(who: np.ndarray) -> np.ndarray:
        return np.bincount(family, who[in_family], len(families))

    def place(who: np.ndarray) -> np.ndarray:
        """Return the row of this person in each family, -1 without one."""
        rows, places = np.flatnonzero(in_family & who), np.full(len(families), -1)
        places[family[np.cumsum(in_family)[rows] - 1]] = rows
        return places

    first, partner, child = link == 1, link == 2, link == 3
    minor = child & (age <= 18)
    attached = persons.attached()
    independent = child & ~minor & ~attached
    head, spouse = place(first), place(partner)
    two = spouse >= 0
    joint = two & np.isin(status[head], _JOINT)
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

        def either(person: np.ndarray) -> np.ndarray:
            return person[who] | (has_spouse & person[others])

        situation = np.where(has_spouse, 1, np.where(status[who] == 4, 2, 0))
        over_65 = (age[who] >= 65).astype(int) + (has_spouse & (age[others] >= 65))
        activities = (either(age >= 75), either(activity == 21), either(np.isin(activity, (11, 12))))
        keys = (situation, home, *under, over_65, *activities, share * 10)
        blocks.append((np.stack([np.round(key).astype(np.int16) for key in keys]), weight[who]))

    none = np.zeros(len(families))
    add(head, homes, shared, np.where(joint, spouse, -1), np.minimum(children, 4), np.minimum(adults, 2))
    apart = two & ~joint
    add(spouse[apart], homes[apart], shared[apart], none[apart].astype(int) - 1, none[apart], none[apart])
    size = np.bincount(household)
    adult = age >= 19
    for declaring, home in (
        (independent & in_family, 6), (~in_family & ~outside & adult, 5), (outside & adult, 7)
    ):  # fmt: skip
        who = np.flatnonzero(declaring)
        alone = (home == 5) & (size[household[who]] == 1)
        zero = np.zeros(len(who))
        add(who, np.where(alone, sex[who] - 1, home), zero + 1, zero.astype(int) - 1, zero, zero)

    keys, weights = (np.concatenate(parts, axis=-1) for parts in zip(*blocks, strict=True))
    columns, number = _count(dict(zip(KEYS, keys, strict=True)), weights)
    return pa.table(
        {
            **columns,
            "situation": SITUATIONS[columns["situation"]],
            "home": HOMES[columns["home"]],
            "consumption_units": columns["consumption_units"] / 10,
            "tax_households": number,
        }
    )


# What homes_2020.parquet says of a home, with the value of each code
FAMILIES = ("man alone", "woman alone", "couple", "couple with children", "one parent", "other")
AGES = {"under 30": 0, "30 to 39": 30, "40 to 49": 40, "50 to 59": 50, "60 to 64": 60, "65 to 74": 65,
        "75 or more": 75}  # fmt: skip
TENURES = ("owner", "social tenant", "private tenant", "free of charge")
# What the census says of the home itself: column of the census, words of its codes
EQUIPMENT = {
    "cars": ("VOIT", {0: 0, 1: 1, 2: 2, 3: 3}),  # 3 or more
    "dwelling": ("TYPL", {1: "house"} | dict.fromkeys(range(2, 7), "flat")),
    "surface_band": (
        "SURF",
        {1: "under 30 m2", 2: "30 to 39 m2", 3: "40 to 59 m2", 4: "60 to 79 m2", 5: "80 to 99 m2",
         6: "100 to 119 m2", 7: "120 m2 or more"},
    ),
    # 3 is heating oil and 5 bottled gas
    "heating": (
        "CMBL", {1: "district", 2: "gas", 3: "oil", 4: "electricity", 5: "oil", 6: "wood or other"}
    ),
}  # fmt: skip
PAIRS = (
    ("size", "cars"), ("tenure", "cars"),
    ("size", "dwelling"), ("tenure", "dwelling"), ("cars", "dwelling"),
    ("size", "surface_band"), ("tenure", "surface_band"), ("dwelling", "surface_band"),
    ("tenure", "heating"), ("dwelling", "heating"), ("surface_band", "heating"),
)  # fmt: skip


class Homes(NamedTuple):
    """The main homes of mainland France, one by one."""

    row: np.ndarray  # line of the reference person in the census
    weight: np.ndarray
    columns: dict[str, np.ndarray]  # whole numbers, or places in FAMILIES and TENURES

    def words(self, path: Path, column: str, meaning: Mapping[int, Any]) -> tuple[np.ndarray, np.ndarray]:
        """Return the words of a column of the census, and which one each home has."""
        words, place = np.unique(list(meaning.values()), return_inverse=True)
        of_code = np.full(max(meaning) + 1, -1)
        of_code[list(meaning)] = place
        found = of_code[_numbers(path, column)[self.row]]
        if found.min() < 0:
            raise ValueError(f"{column} has codes without a word")
        return words, found


def read_homes(path: Path, persons: Persons) -> Homes:
    """Read each main home, with what decides who is entitled to an energy voucher.

    The contract is supposed to be held by the reference person of the census. A home where only
    students of 25 or less live is left out: they are on the declaration of their parents.

    The columns are the family, the age, the tenure and the persons, then the tax units of the holder of the
    contract, the tax parts of all the tax households of the home, and the part of the income that the others
    have.
    """
    household, outside, age, weight, link, status, activity, family_number, sex = persons
    count = int(household[-1]) + 1

    def by_home(who: np.ndarray) -> np.ndarray:
        return np.bincount(household, who, count)

    # Without a reference person of the family 1 or 2, the family is 0
    family = household * 3 + np.where(family_number <= 2, family_number, 0)
    joint_family = np.zeros(3 * count, dtype=bool)
    joint_family[family[(link == 1) & np.isin(status, _JOINT)]] = True
    with_spouse = joint_family[family] & np.isin(link, (1, 2))  # and declares with him or her
    on_a_declaration = ((link == 3) & (age <= 18)) | persons.attached()
    declares = ~on_a_declaration & ~(with_spouse & (link == 2)) & (age >= 19)
    earns = np.isin(activity, (11, 12, 21)) & (age >= 19)

    reference = _numbers(path, "LPRM") == 1
    row = np.zeros(count, dtype=np.int64)
    row[household[reference]] = np.flatnonzero(reference)
    # On the declaration of the reference person: a spouse and the children, when he or she heads a family
    same_family = (family == family[row][household]) & np.isin(link[row][household], (1, 2))
    declared_with = reference | (same_family & (on_a_declaration | with_spouse))

    # Tax parts of the whole home: 1 by adult, 0.5 by child, 1 from the third of a family, and 0.5 more for a
    # lone parent. The children of a family are on one declaration
    children = np.bincount(family, on_a_declaration, 3 * count)
    lone_parent = (children > 0) & (np.bincount(family, link == 2, 3 * count) == 0)
    of_children = 0.5 * children + 0.5 * np.maximum(children - 2, 0) + 0.5 * lone_parent
    parts = by_home(~on_a_declaration & (age >= 19)) + of_children.reshape(count, 3).sum(axis=1)

    size, families, couples = (by_home(who) for who in (household >= 0, link == 1, link == 2))
    nobody_else = by_home(np.isin(link, (1, 2)) | on_a_declaration) == size
    kinds = [size == 1, (families != 1) | ~nobody_else, couples != 1, size == 2]
    kind = np.select(kinds, [sex[row] - 1, 5, 4, 2], 3)
    status_of_home, social = _numbers(path, "STOCD")[row], _numbers(path, "HLML")[row] == 1
    tenure = np.select(
        [status_of_home == 10, (status_of_home == 22) | social, np.isin(status_of_home, (21, 23))],
        [0, 1, 2],
        3,
    )
    units = 1 + 0.5 * np.maximum(by_home(age >= 14) - 1, 0) + 0.3 * by_home(age < 14)
    students = by_home((activity == 22) & (age <= 25) & (link != 3)) == size
    declarations = by_home(declares)
    # Who else has an income in the home: by the number of persons who work, are unemployed or retired
    earners = by_home(earns)
    others = 1 - np.where(
        earners > 0, by_home(earns & declared_with) / np.maximum(earners, 1), 1 / np.maximum(declarations, 1)
    )
    mainland = pc.equal(_codes(path, "METRODOM"), "M").to_numpy(zero_copy_only=False)[row]
    known = by_home(reference) == 1
    kept = known & ~outside[row] & mainland & ~students & (declarations > 0)

    row, weight = row[kept], weight[row[kept]]
    columns = {
        "family": kind,
        "age": age[row],
        "tenure": tenure,
        "persons": np.minimum(size, 8),
        "dependent_children": np.minimum(by_home((link == 3) & (age <= 20)), 6),
        "consumption_units": np.round(units * 10),
        "tax_units": np.round(tax_units(np.minimum(by_home(declared_with), 8)) * 10),
        "home_parts": np.round(parts * 2),
        "others_part": np.round(np.where(declarations > 1, others, 0) * 100),
    }
    columns = {name: values if len(values) == len(row) else values[kept] for name, values in columns.items()}
    return Homes(row, weight, columns)


def count_homes(path: Path, homes: Homes) -> tuple[pa.Table, dict[str, pa.Table]]:
    """Return the homes counted by type, and two columns at a time, by the name of the table."""
    _, weight, columns = homes
    columns = {name: values for name, values in columns.items() if name != "dependent_children"}
    columns["age"] = np.digitize(columns["age"], list(AGES.values())) - 1
    found, number = _count(columns, weight)
    counted = pa.table(
        {
            "family": np.array(FAMILIES)[found["family"]],
            "age": np.array(list(AGES))[found["age"]],
            "tenure": np.array(TENURES)[found["tenure"]],
            "persons": found["persons"],
            "consumption_units": found["consumption_units"] / 10,
            "tax_units": found["tax_units"] / 10,
            "home_parts": found["home_parts"] / 2,
            "others_part": found["others_part"] / 100,
            "homes": number,
        }
    )
    words = {"size": np.arange(6), "tenure": np.array(TENURES)}
    codes = {"size": np.minimum(columns["persons"], 5), "tenure": columns["tenure"]}
    for name, (column, meaning) in EQUIPMENT.items():
        words[name], codes[name] = homes.words(path, column, meaning)
    tables = {}
    for pair in PAIRS:
        of_pair, number = _count({name: codes[name] for name in pair}, weight)
        tables["_".join(pair)] = pa.table(
            {name: words[name][of_pair[name]] for name in pair} | {"count": number}
        )
    return counted, tables


def tax_units(persons: np.ndarray) -> np.ndarray:
    """Return the units of a tax household: 1, then 0.5 for the second person and 0.3 for each other."""
    return np.where(persons == 1, 1.0, 1.5 + 0.3 * (persons - 2))


def main(
    census: Path = FILE,
    foyers: Path = POPULATIONS / "fr-foyers-2019",
    types: Path = POPULATIONS / "fr-types-2019" / "inputs",
) -> None:
    source = download(URL, census)
    persons = read_persons(source.path)
    counted = tax_households(persons)
    target = foyers / "census_2020.csv"
    pa_csv.write_csv(counted, target, pa_csv.WriteOptions(quoting_style="none"))
    print(f"{counted.num_rows} types of tax households written to {target}")
    counted, tables = count_homes(source.path, read_homes(source.path, persons))
    types.mkdir(parents=True, exist_ok=True)
    pq.write_table(counted, types / HOMES_FILE, compression="zstd")
    for name, table in tables.items():
        pa_csv.write_csv(table, types / f"{name}.csv", pa_csv.WriteOptions(quoting_style="needed"))
    print(f"{counted.num_rows} types of homes and {len(tables)} tables written to {types}")
    print(f"SHA-256 of the census: {source.sha256}")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:4]))
