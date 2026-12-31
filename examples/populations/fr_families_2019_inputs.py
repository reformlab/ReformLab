# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Read the large files behind ``fr-families-2019``: census of 2020, births of 2019, a table by commune.

The census counts the persons living in France on 1 January 2020, one line per person, with the family that
each one belongs to: its parents, and its children of any age who live with them. This script brings the
persons of a family back together, keeps the families with a child under 21 and sorts them. It then takes
100,000 of them at even distance, so nothing is drawn at random and each row stands for as many families.
These rows are not in the repository: they follow the census line by line, so only the scripts are published.

What it leaves out on purpose: where the family lives, and the exact age of the parents.

The table by commune does not make the families. It judges them: INSEE only gives the children by jobs of the
parents for each of the 35,000 communes, so this script adds them up.

Run: ``uv run python examples/populations/fr_families_2019_inputs.py FOLDER``. It downloads nothing: INSEE
closes its files to programs in its ``robots.txt``. FOLDER holds the three files of ``FILES``, 532, 10 and
11 MB. The script says which one lacks and where a person finds it. One process, 3 GB, one minute.
"""

from __future__ import annotations

import io
import re
import sys
import zipfile
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq

from reformlab.governance.hashing import hash_file
from reformlab.population.table import MOST_CHILDREN

TABLES = Path(__file__).resolve().parent / "fr-families-2019"
FAMILIES_FILE = "families_2020.parquet"  # git ignores it
CENSUS_COUNTS, BIRTHS_COUNTS, CHILDREN_COUNTS = "census_2020.csv", "births_2019.csv", "children_2019.csv"
CENSUS, BIRTHS = "fd-indcvi-2020.parquet", "etatcivil2019_nais2019_csv.zip"
COMMUNES = "BTX_TD_FAM6_2019.zip"
# The page of each file, and its SHA-256: another version of the file would give other families
FILES = {
    CENSUS: (
        "https://www.insee.fr/fr/statistiques/7706119",
        "f6f79f42b3d27b5e2fd94addafd5473354f6260c80e3829780737769a6fddc38",
    ),
    BIRTHS: (
        "https://www.insee.fr/fr/statistiques/4768335?sommaire=4768339",
        "8ad2ddf2f9ce8108b870fb85cb30a049234b245e79081b1592186d4527256ee4",
    ),
    COMMUNES: (
        "https://www.insee.fr/fr/statistiques/6454122?sommaire=6454128",
        "1b4a6189607a391c92f647bdee2e671a1cdb52a64cb716630a6451ca0fed11f1",
    ),
}
ROWS = 100_000

CODES = ("NUMMI", "NUMF", "LPRF", "TACT", "TP", "EMPL", "STAT_CONJ", "SEXE", "STOCD", "HLML")
HEAD, PARTNER, CHILD = 1, 2, 3  # LPRF: place in the family
AT_WORK, STUDENT, PART_TIME, APPRENTICE = 11, 22, 2, 11  # TACT, TACT, TP, EMPL
TYPES = np.array(["married or PACS", "unmarried couple", "one parent"])
TENURES = {10: "owner", 21: "private tenant", 22: "social tenant", 23: "private tenant", 30: "free of charge"}
# Family benefits end at 20, at 21 for the "complément familial"
UNDER = 21
# What sorts the families before one is taken at even distance, the most important first
SORTED_BY = ("family_type", "children", "work_1", "work_2", "born_1", "born_2", "born_3", "age_1")


def read_persons(path: Path) -> dict[str, np.ndarray]:
    """Return the persons who live in a family of mainland France, with a number for each family."""
    file, blocks = pq.ParquetFile(path), []
    cantons: dict[str, int] = {}
    for part in range(file.num_row_groups):
        table = file.read_row_group(part, columns=["CANTVILLE", "METRODOM", "AGED", "IPONDI", *CODES])
        in_family = pc.is_in(table["LPRF"].cast(pa.string()), pa.array(["1", "2", "3"]))
        table = table.filter(pc.and_(pc.equal(table["METRODOM"].cast(pa.string()), "M"), in_family))
        coded = table["CANTVILLE"].combine_chunks().dictionary_encode()
        canton = np.array([cantons.setdefault(code, len(cantons)) for code in coded.dictionary.to_pylist()])
        block = {}
        for name in CODES:
            digits = pc.replace_substring_regex(table[name].cast(pa.string()), "[XZ]", "0")
            block[name] = pc.cast(digits, pa.int32()).to_numpy()
        # A dwelling has a number in its canton, and a family a number in its dwelling
        dwelling = canton[coded.indices.to_numpy()] * 10**7 + block.pop("NUMMI").astype(np.int64)
        family = dwelling * 10 + block.pop("NUMF")
        block = {name: values.astype(np.int8) for name, values in block.items()}
        # AGED is the year of the census less the year of birth
        born = (2020 - table["AGED"].to_numpy()).astype(np.int16)
        weight = table["IPONDI"].to_numpy().astype(np.float32)
        blocks.append({"family": family, "born": born, "weight": weight, **block})
    return {name: np.concatenate([block[name] for block in blocks]) for name in blocks[0]}


def families_of(persons: dict[str, np.ndarray]) -> tuple[dict[str, np.ndarray], list[tuple[str, int]]]:
    """Return the families with a child under 21 on 31 December 2019, one line for each line of the census.

    Parent 1 is the woman in a couple of a woman and a man, and the reference person otherwise. A child born
    in January 2020 is left out. A family with more than six children under 21 keeps the six oldest ones.
    A child at work keeps the right to family benefits at part time or as an apprentice, and loses it
    otherwise: the census gives the contract and not the pay (``design/lot-13.md``, decision 2).

    Also returns how many families are in the cases that the page of the population names.
    """
    keys, family = np.unique(persons["family"], return_inverse=True)

    def total(values: np.ndarray) -> np.ndarray:
        return np.bincount(family, values, len(keys))

    place, born = persons["LPRF"], persons["born"]
    child, in_2019 = place == CHILD, born <= 2019
    head, partner = np.full(len(keys), -1), np.full(len(keys), -1)
    for parent, rows in ((head, np.flatnonzero(place == HEAD)), (partner, np.flatnonzero(place == PARTNER))):
        parent[family[rows]] = rows
    if (head < 0).any() or (np.bincount(family[place == HEAD]) > 1).any():
        raise ValueError("a family of this file has no reference person, or several")
    two = partner >= 0
    swapped = two & (persons["SEXE"][head] == 1) & (persons["SEXE"][partner] == 2)
    first, second = np.where(swapped, partner, head), np.where(swapped, head, partner)

    def age(person: np.ndarray) -> np.ndarray:
        """Return the age in 2019, rounded down to 5 years, from 15 to 70: a rarer age says who it is."""
        return np.clip((2019 - born[person].astype(np.int64)) // 5 * 5, 15, 70)

    def work(person: np.ndarray) -> np.ndarray:
        """Return 0 without a job, 1 at part time, 2 at full time."""
        employed = persons["TACT"][person] == AT_WORK
        return np.where(employed, np.where(persons["TP"][person] == PART_TIME, 1, 2), 0)

    joint = np.isin(persons["STAT_CONJ"][head], (1, 2))
    tenure = np.vectorize(TENURES.get, otypes=[object])(persons["STOCD"][head]).astype(str)
    if (tenure == "None").any():
        raise ValueError("a tenure of this file has no word")
    listed = child & in_2019 & (2019 - born < UNDER)
    children = total(listed).astype(int)
    at_work = child & (persons["TACT"] == AT_WORK)
    small_job = (persons["TP"] == PART_TIME) | (persons["EMPL"] == APPRENTICE)
    child_work = np.where(at_work, np.where(small_job, 1, 2), 0)
    columns = {
        "weight": persons["weight"][head].astype(float),
        "family_type": np.where(two, np.where(joint, TYPES[0], TYPES[1]), TYPES[2]),
        "jobs": (work(first) > 0).astype(int) + (two & (work(second) > 0)),
        "work_1": work(first),
        "work_2": np.where(two, work(second), 0),
        "age_1": age(first),
        "age_2": np.where(two, age(second), 0),
        "tenure": tenure,
        "persons": total(in_2019).astype(int),
        "consumption_units": np.round(
            1 + 0.5 * two + total(child * np.where(2019 - born >= 14, 0.5, 0.3 * in_2019)), 1
        ),
        "children": np.minimum(children, MOST_CHILDREN),
    }
    rows = np.flatnonzero(listed)
    rows = rows[np.lexsort((born[rows], family[rows]))]
    rank = np.arange(len(rows)) - (np.cumsum(children) - children)[family[rows]]
    for number in range(MOST_CHILDREN):
        mine = rows[rank == number]
        for name, values in (("born", born), ("child_work", child_work)):
            columns[f"{name}_{number + 1}"] = np.zeros(len(keys), dtype=int)
            columns[f"{name}_{number + 1}"][family[mine]] = values[mine]
    under_20 = listed & (born > 1999)
    grown = child & in_2019 & ~listed
    cases = {
        "all": children > 0,
        "two children or more under 20": total(under_20) >= 2,
        "the same, without those whose job takes the right away": total(under_20 & (child_work < 2)) >= 2,
        "the same, without those at work": total(under_20 & ~at_work) >= 2,
        "a child under 21 at work": total(listed & at_work) > 0,
        "a child of 21 or more": total(grown) > 0,
        "a child of 21 or more at work": total(grown & at_work) > 0,
        "more than six children": children > MOST_CHILDREN,
    }
    kept, weight = children > 0, columns["weight"]
    counts = [(name, round(float(weight[kept & who].sum()))) for name, who in cases.items()]
    # As INSEE counts families in its table FAM3, whether we keep them or not
    under_25 = total(child & in_2019 & (2019 - born < 25))
    for name, who in (("two", under_25 == 2), ("three", under_25 == 3), ("four or more", under_25 > 3)):
        counts.append((f"{name} children under 25", round(float(weight[who].sum()))))
    return {name: values[kept] for name, values in columns.items()}, counts


def students_away(path: Path) -> int:
    """Count the students of 18 and 19 who live with no parent: a census puts them where they live."""
    file, count = pq.ParquetFile(path), 0.0
    for part in range(file.num_row_groups):
        table = file.read_row_group(part, columns=["METRODOM", "AGED", "LPRF", "TACT", "IPONDI"])
        codes = {name: table[name].cast(pa.string()).to_numpy() for name in ("METRODOM", "LPRF", "TACT")}
        away = (codes["METRODOM"] == "M") & (codes["TACT"] == str(STUDENT)) & (codes["LPRF"] != str(CHILD))
        away &= np.isin(2020 - table["AGED"].to_numpy(), (2000, 2001))
        count += float(table["IPONDI"].to_numpy()[away].sum())
    return round(count)


def take(families: dict[str, np.ndarray], rows: int = ROWS) -> pa.Table:
    """Take families at even distance in the sorted list. Each one stands for as many."""
    order = np.lexsort([np.unique(families[name], return_inverse=True)[1] for name in reversed(SORTED_BY)])
    reached = np.cumsum(families["weight"][order])
    at = (np.arange(rows) + 0.5) / rows * reached[-1]
    taken = order[np.searchsorted(reached, at)]
    kept = {name: values[taken] for name, values in families.items()}
    kept["weight"] = np.full(rows, round(float(reached[-1]) / rows, 4))
    small = {name: pa.int16() for name, values in kept.items() if values.dtype.kind == "i"}
    return pa.table({name: pa.array(values, small.get(name)) for name, values in kept.items()})


def births_by_month(path: Path) -> pa.Table:
    """Count the births of 2019 by month, for the mothers who live in mainland France."""
    with zipfile.ZipFile(path) as archive, archive.open("FD_NAIS_2019.csv") as file:
        kept = pa_csv.ConvertOptions(
            include_columns=["MNAIS", "DEPDOM"], column_types=dict.fromkeys(("MNAIS", "DEPDOM"), pa.string())
        )
        births = pa_csv.read_csv(
            file,
            read_options=pa_csv.ReadOptions(encoding="latin-1"),
            parse_options=pa_csv.ParseOptions(delimiter=";"),
            convert_options=kept,
        )
    # 97 and 98 are overseas, 99 abroad
    elsewhere = pc.is_in(pc.utf8_slice_codeunits(births["DEPDOM"], 0, 2), pa.array(["97", "98", "99"]))
    months = pc.cast(births.filter(pc.invert(elsewhere))["MNAIS"], pa.int64()).to_numpy()
    return pa.table({"month": np.arange(1, 13), "births": np.bincount(months, minlength=13)[1:]})


# A column of the table by commune: AGEFOR503_TF1221 has the children of 3 to 5 of lone mothers who work
_AGE_AND_FAMILY = re.compile(r"AGEFOR5(\d\d)_TF12(\d\d)")
_UNDER_18 = ("00", "03", "06", "11")  # first year of each age: 0, 3, 6 and 11 to 17. The others are 18 and 25
_JOBS_OF_PARENTS = {
    "11": "one parent with 1 job",  # the father
    "21": "one parent with 1 job",  # the mother
    "12": "one parent with 0 jobs",
    "22": "one parent with 0 jobs",
    "41": "couple with 2 jobs",
    "42": "couple with 1 job",
    "43": "couple with 1 job",
    "44": "couple with 0 jobs",
}


def children_by_jobs(path: Path) -> pa.Table:
    """Count the children under 18 of mainland France by jobs of their parents, over all the communes."""
    with zipfile.ZipFile(path) as archive, archive.open("BTX_TD_FAM6_2019.xlsx") as file:
        lines = _sheet(io.BytesIO(file.read()), 1)
    children: Counter[str] = Counter()
    names: dict[str, str] = {}
    for line in lines:
        if line.get("A") == "CODGEO":
            names = {letters: name for letters, name in line.items() if name not in ("CODGEO", "LIBGEO")}
        elif names and not line["A"].startswith("97"):  # overseas
            for letters, name in names.items():
                parts = _AGE_AND_FAMILY.fullmatch(name)
                if parts is None:
                    raise ValueError(f"the column {name} of this file has no known meaning")
                if parts[1] in _UNDER_18:
                    children[_JOBS_OF_PARENTS[parts[2]]] += float(line[letters])
    cases = list(dict.fromkeys(_JOBS_OF_PARENTS.values()))
    return pa.table({"case": cases, "children": [round(children[case]) for case in cases]})


def _sheet(workbook: io.BytesIO, number: int) -> Iterator[dict[str, str]]:
    """Give each line of a sheet of a workbook, by letters of the column. An empty cell is absent."""
    tag = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(workbook) as archive:
        texts = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
        words = ["".join(part.text or "" for part in text.iter(f"{tag}t")) for text in texts]
        for _, row in ElementTree.iterparse(archive.open(f"xl/worksheets/sheet{number}.xml")):
            if row.tag != f"{tag}row":
                continue
            line = {}
            for cell in row:
                value = cell.findtext(f"{tag}v")
                if value is not None:
                    letters = cell.attrib["r"].rstrip("0123456789")
                    line[letters] = words[int(value)] if cell.get("t") == "s" else value
            row.clear()
            yield line


def found(downloads: Path, name: str) -> Path:
    """Return a file that a person downloaded, or say where it is."""
    page, sha256 = FILES[name]
    path = downloads / name
    if not path.exists():
        sys.exit(f"{name} is not in {downloads}. Download it from {page} and put it there")
    if hash_file(path) != sha256:
        sys.exit(f"{path} is not the file that this population was made from: see {page}")
    return path


def _write(table: pa.Table, path: Path) -> None:
    pa_csv.write_csv(table, path, pa_csv.WriteOptions(quoting_style="needed"))


def main(downloads: Path, folder: Path = TABLES) -> None:
    census, births, communes = (found(downloads, name) for name in (CENSUS, BIRTHS, COMMUNES))
    (folder / "inputs").mkdir(parents=True, exist_ok=True)
    _write(births_by_month(births), folder / BIRTHS_COUNTS)
    _write(children_by_jobs(communes), folder / CHILDREN_COUNTS)
    families, counts = families_of(read_persons(census))
    counts.append(("no family: a student of 18 or 19 who lives with no parent", students_away(census)))
    table = pa.table({"case": [name for name, _ in counts], "families": [number for _, number in counts]})
    _write(table, folder / CENSUS_COUNTS)
    pq.write_table(take(families), folder / "inputs" / FAMILIES_FILE, compression="zstd")
    print(f"{len(families['weight']):,} families of the census read, {ROWS:,} kept")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: fr_families_2019_inputs.py FOLDER, which holds the three files of INSEE")
    main(Path(sys.argv[1]))
