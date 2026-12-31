# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Read the public files of ``fr-households-2019``, and write the tables that its description reads.

Nothing is downloaded: a person puts the files in a folder, under the names of ``FILES``. There is one
function for each file.
"""

from __future__ import annotations

import csv
import io
import sys
import zipfile
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import IO, Any
from xml.etree import ElementTree

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
from census_2020_tax_households import EQUIPMENT, FAMILIES, TENURES, read_homes, read_persons

from reformlab.governance.hashing import hash_file
from reformlab.population.synthesis import Source

# The name to give to each file, and its source in the description: the page to take it from, its SHA-256
FILES = {
    "fd-indcvi-2020.parquet": "G",
    "emp_2019.zip": "A",
    "indic-struct-distrib-revenu-2019-SUPRA_csv.zip": "H",
    "labels_2024.xlsx": "T",
    "bdf2017fm_csv.zip": "Q",
    "RPM2024-F26.xlsx": "W",
    "rents_2018_flats.csv": "V",
    "rents_2018_houses.csv": "V2",
    "social_housing_2025.zip": "X",
}
CENSUS, SURVEY, INCOMES, LABELS, BUDGET, WEALTH, FLATS, HOUSES, SOCIAL_HOUSING = FILES
AGES = {"under 30": 0, "30 to 39": 30, "40 to 49": 40, "50 to 59": 50, "60 to 74": 60, "75 or more": 75}
# What INSEE calls each group of households in its files on incomes
GROUPS: Mapping[str, Mapping[Any, str]] = {
    "age_band": {name: f"AGE{place}" for place, name in enumerate(AGES, start=1)},
    "size": {persons: f"TME{persons}" for persons in range(1, 6)},
    "tenure": {"owner": "TOL1", "social tenant": "TLD2", "private tenant": "TLD3"},
    "family": {name: f"TYM{place}" for place, name in enumerate(FAMILIES, start=1)},
}
PARIS_REGION = ("75", "77", "78", "91", "92", "93", "94", "95")
LETTERS = "ABCDEFG"

Rows = list[tuple[Any, ...]]
Table = tuple[str, list[str], Rows]  # its name, its columns and its lines


def check_files(folder: Path, sources: Mapping[str, Source]) -> None:
    """Stop if files are not there, or are not those that this script was written for. Name them all."""
    wrong = []
    for name, letter in FILES.items():
        source, path = sources[letter], folder / name
        if not path.is_file():
            wrong.append(
                f"{name} is missing. It is {source.title}. Take it from {source.url} ({source.file})"
            )
        elif hash_file(path) != source.sha256:
            wrong.append(
                f"{name} is not the file read on {source.downloaded}: the publisher may have replaced it. "
                f"Compare them, then write its SHA-256 in the description, source {letter}"
            )
    if wrong:
        sys.exit("\n- ".join([f"The files in {folder} are not enough:", *wrong]))


def write_inputs(files: Path, inputs: Path) -> None:
    """Write the homes, the cars to copy and the published tables next to the description."""
    homes = census_homes(files / CENSUS)
    pq.write_table(homes, inputs / "homes.parquet", compression="zstd")
    pq.write_table(donors(files / SURVEY), inputs / "donors.parquet", compression="zstd")
    tables = (
        *living_standards(files / INCOMES),
        *construction(homes),
        *labels(files / LABELS),
        *spending(files / BUDGET),
        *wealth(files / WEALTH),
        *rents(files),
    )
    for name, columns, rows in tables:
        table = pa.table(dict(zip(columns, map(list, zip(*rows, strict=True)), strict=True)))
        pa_csv.write_csv(table, inputs / f"{name}.csv", pa_csv.WriteOptions(quoting_style="needed"))


# --- Homes and cars, one by one ---------------------------------------------------------------------------

OCCUPATIONS = {
    1: "farmer", 2: "shopkeeper or craftsman", 3: "manager", 4: "intermediate", 5: "employee", 6: "worker",
    7: "retired", 8: "other",
}  # fmt: skip
PERIODS = {
    1: "before 1919", 2: "1919 to 1945", 3: "1946 to 1970", 4: "1971 to 1990", 5: "1991 to 2005",
    6: "2006 to 2017", 7: "since 2018",
}  # fmt: skip
_FIRST_YEARS = (1850, 1919, 1946, 1971, 1991, 2006, 2018, 2021)  # of these periods, and the end of the last
_OF_THE_HOME = {
    **EQUIPMENT,
    "occupation": ("CS1", OCCUPATIONS),
    "period": ("ACHLR", PERIODS),
    "parking": ("GARL", {1: "yes", 2: "no"}),
    "tenure_in_detail": (
        "STOCD",
        {10: "owner", 21: "private unfurnished", 22: "social tenant", 23: "private furnished",
         30: "free of charge"},
    ),
}  # fmt: skip


def census_homes(path: Path) -> pa.Table:
    """Return every main home of mainland France in the census, with all that it says of it together."""
    homes = read_homes(path, read_persons(path))
    columns: dict[str, Any] = {}
    for name, (code, meaning) in _OF_THE_HOME.items():
        words, place = homes.words(path, code, meaning)
        if name == "tenure_in_detail":  # a home of a social landlord, whatever its tenant answered
            place = np.where(homes.columns["tenure"] == 1, words.tolist().index("social tenant"), place)
        columns[name] = _in_words(words, place) if words.dtype.kind == "U" else words[place]
    for name, code in (("department", "DEPT"), ("region", "REGION")):
        column = pq.read_table(path, columns=[code])[code].cast(pa.string())
        columns[name] = pc.dictionary_encode(column.take(pa.array(homes.row)).combine_chunks())
    # Only the municipalities that INSEE divides into districts, called IRIS, have more than Zs here
    in_town = pc.invert(pc.starts_with(pq.read_table(path, columns=["IRIS"])["IRIS"], "Z"))
    in_town = in_town.combine_chunks().to_numpy(zero_copy_only=False)[homes.row]
    columns["municipality"] = _in_words(np.array(["village", "town"]), in_town)
    of_homes = homes.columns
    columns["family"] = _in_words(np.array(FAMILIES), of_homes["family"])
    columns["tenure"] = _in_words(np.array(TENURES), of_homes["tenure"])
    columns |= {name: of_homes[name].astype(np.int64) for name in ("age", "persons", "dependent_children")}
    for name, times in (
        ("consumption_units", 10),
        ("tax_units", 10),
        ("home_parts", 2),
        ("others_part", 100),
    ):
        columns[name] = of_homes[name] / times
    return pa.table({**columns, "weight": homes.weight})


def _in_words(words: np.ndarray, place: np.ndarray) -> pa.DictionaryArray:
    """Return a column of words that takes one byte by home: there are 8 million of them."""
    return pa.DictionaryArray.from_arrays(pa.array(place.astype(np.int8)), pa.array(words))


_CAR_ENERGIES = {"1": "petrol", "2": "diesel", "3": "LPG or natural gas", "4": "hybrid", "5": "electric"}
# A declared consumption outside these litres per 100 km is a code ("does not know") or an error
_PLAUSIBLE_LITRES = (3.0, 15.0)


def donors(path: Path) -> pa.Table:
    """Return the households of the mobility survey that have a car, with the litres of all their cars.

    A missing answer is replaced by the mean of the cars with the same energy, and a car of unknown energy
    counts as part petrol, part diesel, like the others.
    """
    with zipfile.ZipFile(path) as archive:
        of_homes = "ident_men pond_menC decile_rev_uc NPERS DEP_RES AGEPR DENSITECOM_RES"
        of_cars = "IDENT_MEN pond_veh energie_agrege energie_fin KVROUL KVKM1ANV KVCONS ANNEE_acq"
        homes = _read(archive, "tcm_men_public_V3.csv", ",", of_homes.split())
        cars = _read(archive, "q_voitvul_public_V3.csv", ";", of_cars.split())
    cars = cars.filter(pc.not_equal(cars["pond_veh"], ""))
    owner = pc.index_in(cars["IDENT_MEN"], value_set=homes["ident_men"]).to_numpy()
    energy, detail = _text(cars["energie_agrege"]), _text(cars["energie_fin"])
    burnt = {
        "energy_transport_diesel": (energy == "2") | (detail == "GH"),
        "energy_transport_fuel": np.isin(energy, ["1", "4"]) & (detail != "GH"),
    }
    unknown = ~np.isin(energy, list(_CAR_ENERGIES))
    driven = _text(cars["KVROUL"]) != "2"
    weights, km, litres = (_numbers(cars[name]) for name in ("pond_veh", "KVKM1ANV", "KVCONS"))
    low, high = _PLAUSIBLE_LITRES
    litres[~((litres >= low) & (litres <= high))] = np.nan
    known = {fuel: float(weights[cars_of].sum()) for fuel, cars_of in burnt.items()}
    amounts = {}
    for fuel, cars_of in burnt.items():
        filled = []
        for values in (km, litres):
            answered = cars_of & ~np.isnan(values)
            mean = np.average(values[answered], weights=weights[answered])
            filled.append(np.where(np.isnan(values), mean, values))
        part = np.where(cars_of, 1.0, np.where(unknown, known[fuel] / sum(known.values()), 0.0))
        amounts[fuel] = np.bincount(owner, part * driven * filled[0] * filled[1] / 100, homes.num_rows)

    # The car that drives most: the one that a purchase would replace first
    order = np.lexsort((np.arange(len(owner)), -np.nan_to_num(km), owner))
    with_car, first = np.unique(owner[order], return_index=True)
    main_car, age = order[first], _numbers(homes["AGEPR"])[with_car]
    return pa.table(
        {
            "weight": _numbers(homes["pond_menC"])[with_car],
            "cars": np.minimum(np.bincount(owner)[with_car], 3),
            "income_decile": _numbers(homes["decile_rev_uc"])[with_car].astype(np.int64),
            # 1 is dense and 2 intermediate: see the assumption 'towns'
            "municipality": np.where(_text(homes["DENSITECOM_RES"])[with_car] < "3", "town", "village"),
            "age_of_driver": np.select([age >= 65, age >= 40], ["65 or more", "40 to 64"], "under 40"),
            "size": np.minimum(_numbers(homes["NPERS"])[with_car], 5).astype(np.int64),
            "paris_region": np.where(np.isin(_text(homes["DEP_RES"])[with_car], PARIS_REGION), "yes", "no"),
            **{fuel: of_all[with_car] for fuel, of_all in amounts.items()},
            "main_car_energy": [_CAR_ENERGIES.get(code, "unknown") for code in energy[main_car]],
            "main_car_acquired": np.nan_to_num(_numbers(cars["ANNEE_acq"])[main_car]).astype(np.int64),
        }
    )


def _read(archive: zipfile.ZipFile, name: str, delimiter: str, columns: list[str]) -> pa.Table:
    """Read some columns of a file of the archive as text."""
    with archive.open(name) as file:
        return pa_csv.read_csv(
            file,
            read_options=pa_csv.ReadOptions(encoding="latin-1"),
            parse_options=pa_csv.ParseOptions(delimiter=delimiter),
            convert_options=pa_csv.ConvertOptions(
                include_columns=columns, column_types=dict.fromkeys(columns, pa.string())
            ),
        )


def _text(column: pa.ChunkedArray) -> np.ndarray:
    return np.array(column.to_pylist())


def _numbers(column: pa.ChunkedArray) -> np.ndarray:
    """Return the numbers of a text column, NaN for the rest."""
    is_number = pc.match_substring_regex(column, r"^\d+(\.\d+)?$")
    return np.array(pc.cast(pc.if_else(is_number, column, None), pa.float64()), dtype=float)


# --- Published tables -------------------------------------------------------------------------------------


def living_standards(path: Path) -> Iterator[Table]:
    """Give the deciles of the living standard in each department, for all households and by group."""
    departments = [
        line for line in lines(path, "FILO2019_DISP_DEP.csv") if not line["CODGEO"].startswith("97")
    ]
    yield (
        "living_all",
        ["department", *_LIMITS],
        [(line["CODGEO"], *one) for line in departments for one in _tenths(deciles(line, ""))],
    )
    for name, groups in GROUPS.items():
        yield (
            f"living_{name}",
            ["department", name, *_LIMITS],
            [
                (line["CODGEO"], group, *one)
                for line in departments
                for group, prefix in groups.items()
                for one in _tenths(deciles(line, prefix))
            ],
        )


_LIMITS = ("from", "to", "share")


def deciles(line: Mapping[str, str], prefix: str) -> list[float]:
    """Return the nine deciles of a group in a line of Filosofi."""
    return [float(line[f"{prefix}{'Q2' if tenth == 5 else f'D{tenth}'}19"]) for tenth in range(1, 10)]


def _tenths(limits: Sequence[float]) -> Rows:
    return _between(limits, [0.1] * 10)


def _between(limits: Sequence[float], shares: Sequence[float]) -> Rows:
    return list(zip([None, *limits], [*limits, None], shares, strict=True))


def construction(homes: pa.Table) -> Iterator[Table]:
    """Give the years between which each home was built: the energy labels use other periods."""
    counts = homes.group_by("period").aggregate([("weight", "sum")])
    counted = dict(zip(counts["period"].to_pylist(), counts["weight_sum"].to_pylist(), strict=True))
    years = list(zip(PERIODS.values(), _FIRST_YEARS[:-1], _FIRST_YEARS[1:], strict=True))
    yield (
        "year_all",
        list(_LIMITS),
        [(first, last, counted[period] / sum(counted.values())) for period, first, last in years],
    )
    yield (
        "year_period",
        ["period", *_LIMITS],
        [(period, first, last, float(period == other)) for period in counted for other, first, last in years],
    )


# The words of the ministry for each group of homes, and ours
_LABELLED = {
    "dwelling": {"Appartement": "flat", "Maison individuelle": "house"},
    "surface_of_label": {
        "Moins de 30 m²": "under 30", "De 30 à moins de 60 m²": "30 to 59",
        "De 60 à moins de 100 m²": "60 to 99", "Plus de 100 m²": "100 or more",
    },
    "built": {
        "Avant 1948": "before 1948", "De 1948 à 1974": "1948 to 1974", "De 1975 à 1988": "1975 to 1988",
        "De 1989 à 2000": "1989 to 2000", "De 2001 à 2005": "2001 to 2005", "De 2006 à 2012": "2006 to 2012",
        "De 2013 à 2022": "2013 or after",
    },
    "energy_of_label": {
        "Électricité": "electricity", "Gaz": "gas", "Fioul et autres produits pétroliers": "oil",
        "Bois et réseau de chaleur": "wood or district",
    },
}  # fmt: skip
_REGIONS = {
    "Île-de-France": "11", "Centre-Val de Loire": "24", "Bourgogne-Franche-Comté": "27", "Normandie": "28",
    "Hauts-de-France": "32", "Grand Est": "44", "Pays de la Loire": "52", "Bretagne": "53",
    "Nouvelle-Aquitaine": "75", "Occitanie": "76", "Auvergne-Rhône-Alpes": "84",
    "Provence-Alpes-Côte d'Azur": "93", "Corse": "94",
}  # fmt: skip


def labels(path: Path) -> Iterator[Table]:
    """Give the share of the main homes with each energy label, on 1 January 2024, by group of homes."""

    def table(keys: list[str], found: list[tuple[tuple[Any, ...], list[Any]]], expected: int) -> Table:
        if len(found) != expected:
            raise ValueError(f"{len(found)} groups of homes by {keys} instead of {expected} in {path.name}")
        rows = []
        for key, line in found:
            counts = [float(count or 0) for count in line[1:8]]
            rows += [(*key, letter, n / sum(counts)) for letter, n in zip(LETTERS, counts, strict=True)]
        return "label_" + "_".join(keys), [*keys, "energy_label", "share"], rows

    named = {str(line[0]): line for line in sheet(path, "LogementsRésidencesPrincipales") if line}
    for key, words in _LABELLED.items():
        yield table([key], [((ours,), named[theirs]) for theirs, ours in words.items()], len(words))
    lines_of_regions = [
        line for line in sheet(path, "RégionRésidencesPrincipales") if line and line[0] in _REGIONS
    ]
    yield table(["region"], [((_REGIONS[line[0]],), line) for line in lines_of_regions], 13)

    # In the last two sheets, a group is followed by its parts, whose names start with "dont"
    found, tenure = [], ""
    for line in sheet(path, "OccupantsRésidencesPrincipales"):
        name = str(line[0]) if line and line[0] else ""
        if name.startswith("dont") and tenure:
            found.append(((tenure, "flat" if "appartement" in name else "house"), line))
        tenure = _tenure_of(name) or tenure
    yield table(["tenure_of_label", "dwelling"], found, 6)
    found, fifth = [], 0
    for line in sheet(path, "RevenusRésidencesPrincipales"):
        name = str(line[0]) if line and line[0] else ""
        if name.startswith("dont") and 1 <= fifth <= 5:
            found.append(((fifth, _tenure_of(name)), line))
        elif name:
            fifth = (
                fifth + 1 if "quintile" in name else 6 if fifth else 0
            )  # after them, those who did not answer
    yield table(["income_fifth", "tenure_of_label"], found, 15)


def _tenure_of(name: str) -> str:
    words = {"parc privé": "private tenant", "parc social": "social tenant", "ropriétaire": "owner"}
    return next((ours for theirs, ours in words.items() if theirs in name), "")


def budget(path: Path, number: int, product: str = "CTOTALE") -> dict[str, float]:
    """Return the mean spending of each group on a product, in table TM10x of the budget survey of 2017."""
    found = lines(path, f"tm10{number}.csv", "latin-1")
    of_product, group, amount = list(found[0])[:3]
    return {line[group]: float(line[amount]) for line in found if line[of_product] == product}


FAMILIES_OF_BUDGET = ("alone", "one parent", "couple", "couple with children", "other")
AGES_OF_BUDGET = ("under 25", "25 to 34", "35 to 44", "45 to 54", "55 to 64", "65 to 74", "75 or more")


def spending(path: Path) -> Iterator[Table]:
    """Give the mean spending of households in 2017, by group."""
    for key, names, number in (
        ("family_of_budget", FAMILIES_OF_BUDGET, 5),
        ("age_of_budget", AGES_OF_BUDGET, 2),
        ("income_decile", range(1, 11), 6),
    ):
        means = budget(path, number)
        yield (
            f"spending_{key}",
            [key, "mean"],
            [(name, means[str(n)]) for n, name in enumerate(names, start=1)],
        )
    means = budget(path, 7)
    yield (
        "spending_owns",
        ["income_fifth", "owns", "mean"],
        [
            (fifth, owns, means[f"{letter}{fifth}"])
            for letter, owns in (("P", "yes"), ("L", "no"))
            for fifth in range(1, 6)
        ],
    )


AGES_OF_WEALTH = {
    "Moins de 30 ans": "under 30", "30 à 39 ans": "30 to 39", "40 à 49 ans": "40 to 49",
    "50 à 59 ans": "50 to 59", "60 à 69 ans": "60 to 69", "70 ans ou plus": "70 or more",
}  # fmt: skip
OF_WEALTH = {
    "occupation": ("Tableau complémentaire 1", {
        "Agriculteur": "farmer", "Artisan, commerçant, chef d'entreprise": "shopkeeper or craftsman",
        "Cadre": "manager", "Profession intermédiaire": "intermediate", "Employé": "employee",
        "Ouvrier (qualifié et non qualifié)": "worker",
    }),
    "age_of_wealth": ("Figure 2a", AGES_OF_WEALTH),
    "income_quarter": ("Figure 2b", {
        "Inférieur au 1er quartile": 1, "Du 1er au 2e quartile": 2, "Du 2e au 3e quartile": 3,
        "Supérieur au 3e quartile": 4,
    }),
}  # fmt: skip


def wealth(path: Path) -> Iterator[Table]:
    """Give the gross wealth of households at the start of 2021: for all, and by group.

    The census puts doctors, lawyers and other professionals with managers. The source gives them apart, and
    they are left out: see the assumption 'wealth_of_professionals'.
    """
    limits = [float(line[1]) for line in sheet(path, "Figure 1")[3:14]]  # nine deciles, then 95 and 99 %
    yield "wealth_all", list(_LIMITS), _between(limits, [0.1] * 9 + [0.05, 0.04, 0.01])
    for key, (name, groups) in OF_WEALTH.items():
        named = {str(line[0]): line for line in sheet(path, name) if line}
        yield (
            f"wealth_{key}",
            [key, *_LIMITS],
            [
                (ours, *one)
                for theirs, ours in groups.items()  # first decile, median and last decile
                for one in _between([float(limit) for limit in named[theirs][2:5]], [0.1, 0.4, 0.4, 0.1])
            ],
        )


# Middle of each band of the census. The last one, 120 m2 or more, has no middle
SURFACES = {
    "under 30 m2": 25, "30 to 39 m2": 35, "40 to 59 m2": 50, "60 to 79 m2": 70, "80 to 99 m2": 90,
    "100 to 119 m2": 110, "120 m2 or more": 140,
}  # fmt: skip
_OF_THE_MAPS = {"flat": (FLATS, 49), "house": (HOUSES, 92)}  # and the surface of the home that they are about
LARGER_IS_CHEAPER = -0.41  # by square metre: see 'rent_and_surface' in the description


def rents(folder: Path) -> Iterator[Table]:
    """Give the rents by square metre and by year: those asked in advertisements, those of social housing."""
    yield "surface", ["surface_band", "mean"], list(SURFACES.items())
    asked = {}
    for dwelling, (name, _) in _OF_THE_MAPS.items():
        for line in lines(folder / name, encoding="latin-1"):
            key = (line["DEP"].zfill(2), dwelling)
            ads, rent = float(line["NBobs_commune"] or 0), float(line["loypredm2"].replace(",", "."))
            total, number = asked.get(key, (0.0, 0.0))
            asked[key] = (total + ads * rent, number + ads)
    yield (
        "rent_asked",
        ["department", "dwelling", "mean"],
        [
            (*key, round(12 * total / number, 2))
            for key, (total, number) in sorted(asked.items())
            if len(key[0]) == 2
        ],
    )
    yield (
        "rent_by_surface",
        ["dwelling", "surface_band", "mean"],
        [
            (dwelling, band, round((surface / usual) ** LARGER_IS_CHEAPER, 4))
            for dwelling, (_, usual) in _OF_THE_MAPS.items()
            for band, surface in SURFACES.items()
        ],
    )
    found = sheet(folder / SOCIAL_HOUSING, "DEPARTEMENT")
    head = next(line for line in found if "loymoy_2019" in line)  # under a few lines of titles
    code, mean = head.index("DEP"), head.index("loymoy_2019")
    yield (
        "rent_of_social_housing",
        ["department", "mean"],
        [
            (line[code], round(12 * float(line[mean]), 2))
            for line in found
            if line and line[code] and len(line[code]) == 2
        ],
    )


# --- Files ------------------------------------------------------------------------------------------------


def lines(path: Path, name: str | None = None, encoding: str = "utf-8-sig") -> list[dict[str, str]]:
    """Read a CSV with semicolons, alone or in an archive."""
    if name is None:
        return _lines(path.open("rb"), encoding)
    with zipfile.ZipFile(path) as archive:
        return _lines(archive.open(name), encoding)


def _lines(raw: IO[bytes], encoding: str) -> list[dict[str, str]]:
    with io.TextIOWrapper(raw, encoding=encoding, newline="") as file:
        return list(csv.DictReader(file, delimiter=";"))


_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_LINK = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def sheet(file: Path | IO[bytes], name: str) -> list[list[Any]]:
    """Read a sheet of a workbook: the text of each cell, or None. The workbook can be alone in an archive."""
    with zipfile.ZipFile(file) as archive:
        if inner := next((one for one in archive.namelist() if one.endswith(".xlsx")), None):
            return sheet(io.BytesIO(archive.read(inner)), name)

        def read(part: str) -> ElementTree.Element:
            return ElementTree.fromstring(archive.read(part))

        links = {link.get("Id"): str(link.get("Target")) for link in read("xl/_rels/workbook.xml.rels")}
        sheets = {
            one.get("name"): links[one.get(_LINK)] for one in read("xl/workbook.xml").iter(f"{_MAIN}sheet")
        }
        texts = [
            "".join(part.text or "" for part in one.iter(f"{_MAIN}t"))
            for one in read("xl/sharedStrings.xml").iter(f"{_MAIN}si")
        ]
        rows = []
        for row in read("xl/" + sheets[name].removeprefix("/xl/")).iter(f"{_MAIN}row"):
            cells: dict[int, str] = {}
            for cell in row.iter(f"{_MAIN}c"):
                value, place = cell.find(f"{_MAIN}v"), 0
                for letter in str(cell.get("r")).rstrip("0123456789"):
                    place = place * 26 + ord(letter) - 64
                if value is not None and value.text:
                    text = texts[int(value.text)] if cell.get("t") == "s" else value.text
                    cells[place - 1] = text.replace("\xa0", " ").replace("’", "'").strip()
            rows.append([cells.get(place) for place in range(max(cells, default=-1) + 1)])
    return rows
