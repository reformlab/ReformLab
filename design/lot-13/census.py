# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Count the families of the census of 2020 with a child under 21, in metropolitan France, and write them.

Run: ``python design/lot-13/census.py fd-indcvi-2020.parquet [families.parquet]``. The first file is that of
``examples/populations/census_2020_tax_households.py`` (532 MB, INSEE). One process, 2.2 GB, half a minute.
Ages are those of 31 December 2019: AGED, less one. A child born in January 2020 is left out.
"""

import resource
import sys

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

WHOLE = {"NUMMI": np.int64, "NUMF": np.int8, "LPRF": np.int8, "TACT": np.int8, "STOCD": np.int8}
MOST_CHILDREN = 6


def persons(path: str) -> dict[str, np.ndarray]:
    """Return the persons who live in a family of metropolitan France, with a key for the family."""
    file, blocks = pq.ParquetFile(path), []
    cantons: dict[str, int] = {}
    for part in range(file.num_row_groups):
        table = file.read_row_group(part, columns=["CANTVILLE", "METRODOM", "AGED", "IPONDI", *WHOLE])
        in_family = pc.is_in(table["LPRF"].cast(pa.string()), pa.array(["1", "2", "3"]))
        table = table.filter(pc.and_(pc.equal(table["METRODOM"].cast(pa.string()), "M"), in_family))
        coded = table["CANTVILLE"].combine_chunks().dictionary_encode()
        code = np.array([cantons.setdefault(c, len(cantons)) for c in coded.dictionary.to_pylist()])
        block = {
            n: pc.cast(table[n].cast(pa.string()), pa.int32()).to_numpy().astype(t) for n, t in WHOLE.items()
        }
        key = (code[coded.indices.to_numpy()] * 10**7 + block.pop("NUMMI")) * 10 + block.pop("NUMF")
        age, weight = table["AGED"].to_numpy() - 1, table["IPONDI"].to_numpy()
        blocks.append({"key": key, "age": age.astype(np.int16), "weight": weight.astype(np.float32), **block})
    return {name: np.concatenate([block[name] for block in blocks]) for name in blocks[0]}


def families(path: str) -> dict[str, np.ndarray]:
    """Return one line for each family that has a child under 21."""
    p = persons(path)
    keys, family = np.unique(p["key"], return_inverse=True)

    def total(values: np.ndarray) -> np.ndarray:
        return np.bincount(family, values, len(keys))

    child, partner = p["LPRF"] == 3, p["LPRF"] == 2
    born, employed = p["age"] >= 0, p["TACT"] == 11
    columns = {
        "weight": total(p["weight"] * (p["LPRF"] == 1)),
        "home": np.where(total(partner) > 0, "couple with children", "one parent"),
        "jobs": total(~child & employed).astype(int),
        "parent_age": total(p["age"] * (p["LPRF"] == 1)).astype(int),
        "tenure": total(p["STOCD"] * (p["LPRF"] == 1)).astype(int),
        "persons": total(born).astype(int),
        "consumption_units": 1 + total(0.5 * partner + child * np.where(p["age"] >= 14, 0.5, 0.3 * born)),
        "children": total(child & born & (p["age"] < 21)).astype(int),
    }
    young = np.flatnonzero(child & born & (p["age"] < 21))
    young = young[np.lexsort((-p["age"][young], family[young]))]
    start = np.cumsum(columns["children"]) - columns["children"]
    place = np.arange(len(young)) - start[family[young]]
    for number in range(MOST_CHILDREN):
        year = np.zeros(len(keys), int)
        mine = young[place == number]
        year[family[mine]] = 2019 - p["age"][mine]
        columns[f"born_{number + 1}"] = year
    kept = columns["children"] > 0
    return {name: values[kept] for name, values in columns.items()}


def main(path: str, target: str | None) -> None:
    f = families(path)
    weight, couple = f["weight"] / 1e3, f["home"] == "couple with children"
    ages = np.column_stack([f[f"born_{n + 1}"] for n in range(MOST_CHILDREN)])
    ages = np.where(ages > 0, 2019 - ages, -1)

    def aged(low: int, high: int) -> np.ndarray:
        return ((ages >= low) & (ages < high)).sum(1)

    def say(name: str, who: np.ndarray, of: np.ndarray | None = None) -> None:
        part = "" if of is None else f", {100 * weight[who].sum() / weight[of].sum():.1f} %"
        print(f"{name}: {weight[who].sum():,.1f} thousand{part}")

    print(f"{len(weight):,} lines for {weight.sum():,.1f} thousand families with a child under 21")
    two = aged(0, 20) >= 2
    say("two children or more under 20", two)
    for name, who in (("couple", couple), ("one parent", ~couple)):
        say(f"  {name}, 2 children", two & who & (aged(0, 20) == 2), two)
        say(f"  {name}, 3 children or more", two & who & (aged(0, 20) > 2), two)
    increase = (aged(14, 20) >= 2) | ((aged(0, 20) >= 3) & (aged(14, 20) == 1))
    say("  an increase for age, 14 or more", two & increase, two)
    say("three children or more from 3 to 20", aged(3, 21) >= 3)
    say("a child from 6 to 17", aged(6, 18) > 0)
    say("a child under 3", aged(0, 3) > 0)
    say("more than six children", f["children"] > MOST_CHILDREN)
    same_year = (np.diff(np.sort(ages, 1), axis=1) == 0) & (np.sort(ages, 1)[:, 1:] >= 0)
    say("two children born in the same year", same_year.any(1))
    for name, who in (("couple", couple), ("one parent", ~couple)):
        for jobs in range(3 if name == "couple" else 2):
            say(f"  {name}, parents with a job: {jobs}", who & (f["jobs"] == jobs), who)
    kinds = np.unique(np.column_stack([couple, f["jobs"], ages[:, :4]]), axis=0)
    print(f"different cases of type, jobs and ages of four children: {len(kinds):,}")
    print(f"memory: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.1f} GB")
    if target:
        pq.write_table(pa.table(f), target)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
