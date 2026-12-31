# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""``fr-types-2019``: from the census to the households, and who is entitled to the energy voucher."""

from __future__ import annotations

import json
from pathlib import Path

import fr_types_2019
import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest
from census_2020_tax_households import homes, read_persons
from energy_voucher_recipe import RANGE

from reformlab.data.weights import household_tenths
from reformlab.templates.energy_voucher import AMOUNTS, CEILINGS

FOLDER = fr_types_2019.FOLDER
_RANGES = [f"{name}.parquet" for name in RANGE]

# canton, dwelling, link, status, activity, age, sex, reference person of the home
_PERSONS = [
    # Married, both at work, a child of 10: one tax household of three persons
    ("0101", "1", "1", "1", "11", 40, "1", "1"),
    ("0101", "1", "2", "1", "11", 38, "2", "2"),
    ("0101", "1", "3", "6", "23", 10, "1", "3"),
    # Not married, both at work, a child of 8: two tax households, the child is with the first
    ("0101", "2", "1", "3", "11", 35, "2", "1"),
    ("0101", "2", "2", "3", "11", 36, "1", "2"),
    ("0101", "2", "3", "6", "23", 8, "2", "3"),
    # A widow of 70 with a pension and her son of 30 at work: two tax households
    ("0102", "1", "1", "4", "21", 70, "2", "1"),
    ("0102", "1", "3", "6", "11", 30, "1", "3"),
    # A student of 20 alone: on the declaration of the parents, so there is no voucher
    ("0102", "2", "Z", "6", "22", 20, "1", "1"),
    # An institution
    ("0102", "Z", "Z", "4", "21", 85, "2", "Z"),
]


def test_the_census_says_which_tax_household_has_the_contract_and_what_homes_are_like(tmp_path: Path) -> None:
    columns = ("CANTVILLE", "NUMMI", "LPRF", "STAT_CONJ", "TACT", "AGEREV", "SEXE", "LPRM")
    persons = pa.table(dict(zip(columns, map(list, zip(*_PERSONS, strict=True)), strict=True)))
    same = {"IPONDI": 100.0, "NUMF": "1", "STOCD": "10", "HLML": "2", "METRODOM": "M"}
    equipment = {"VOIT": "2", "TYPL": "1", "SURF": "7", "CMBL": "3"}
    for name, value in (same | equipment).items():
        persons = persons.append_column(name, pa.array([value] * len(_PERSONS)))
    pq.write_table(persons, tmp_path / "census.parquet")

    counted, tables = homes(tmp_path / "census.parquet", read_persons(tmp_path / "census.parquet"))

    found = {line["age"]: line for line in counted.to_pylist()}
    assert sorted(found) == ["30 to 39", "40 to 49", "65 to 74"]
    names = ("family", "consumption_units", "tax_units", "home_parts", "others_part")
    assert [found["40 to 49"][name] for name in names] == ["couple with children", 1.8, 1.8, 2.5, 0]
    assert [found["30 to 39"][name] for name in names] == ["couple with children", 1.8, 1.5, 2.5, 0.5]
    assert [found["65 to 74"][name] for name in names] == ["other", 1.5, 1, 2, 0.5]
    assert all(line["homes"] == 100 and line["tenure"] == "owner" for line in found.values())
    # The same three homes, without that of the student
    assert tables["size_cars"].to_pylist() == [
        {"size": 2, "cars": 2, "count": 100},
        {"size": 3, "cars": 2, "count": 200},
    ]
    assert tables["dwelling_heating"].to_pylist() == [{"dwelling": "house", "heating": "oil", "count": 300}]
    assert tables["dwelling_surface_band"]["surface_band"].to_pylist() == ["120 m2 or more"]


def test_the_tables_are_those_that_the_script_writes(tmp_path: Path) -> None:
    fr_types_2019.write_tables(tmp_path)

    written = sorted(path.name for path in tmp_path.iterdir())
    assert len(written) == 20
    for name in written:
        assert (tmp_path / name).read_bytes() == (fr_types_2019.INPUTS / name).read_bytes(), name
    # By hand: 3,770 EUR for the first decile of men alone in 2019, a growth of 91.9 / 92.7 with prices
    # up by 117.4725 / 104.2325 for the lowest incomes
    (line, *_) = pa_csv.read_csv(tmp_path / "declared_2023_family.csv").to_pylist()
    assert line == {
        "family": "man alone",
        "from": None,
        "to": round(3_770 * 91.9 / 92.7 * 1.127024),
        "share": 0.1,
    }


@pytest.mark.parametrize("file", ["data", "voucher_other_ranks"])
def test_a_small_move_of_the_ceilings_gives_the_change_of_a_larger_table(file: str) -> None:
    """The results show a change, not a level. Tested on the table and the least precise file of its range."""
    change = {} if file == "data" else RANGE[file][0]
    table = pq.read_table(FOLDER / "data.parquet", columns=["household_weight", "tax_units"])
    table = table.append_column("tax_income", pq.read_table(FOLDER / f"{file}.parquet")["tax_income"])
    larger = fr_types_2019.made_again_up_to("tax_income", change, 800_000)

    law = np.array(CEILINGS)
    last = [[0, 0, 0, move] for move in (50, -50, 100, -100, 150, 500)]
    rises = [*last, 0.01 * law, 0.1 * law]
    in_force, *moved = both(table, larger, [law, *(law + rise for rise in rises)])
    for rise, (ours, exact) in zip(rises, moved - in_force, strict=True):
        assert ours == pytest.approx(exact, rel=0.05), rise

    # The four ceilings together, by steps of 50 EUR
    levels = both(table, larger, [law + shift for shift in range(-2000, 9001, 50)])
    assert np.abs(levels[:, 0] / levels[:, 1] - 1).max() < 0.005
    for steps in (1, 2, 5):  # 50, 100 and 250 EUR
        changes = levels[steps:] - levels[:-steps]
        households, spending = np.abs(changes[:, 0] - changes[:, 1]).max(axis=0)
        assert households < 20_000 and spending < 1.3e6


def both(table: pa.Table, larger: pa.Table, scales: list[np.ndarray]) -> np.ndarray:
    """Return, for each scale of ceilings and each table, the households with a voucher and what it costs."""
    return np.stack([entitled_and_spending(homes, scales) for homes in (table, larger)], axis=1)


def entitled_and_spending(table: pa.Table, scales: list[np.ndarray]) -> np.ndarray:
    units = table["tax_units"].to_numpy()
    incomes = table["tax_income"].to_numpy() / units
    size = np.digitize(units, (1 + 1e-9, 2 - 1e-9))  # 1 unit, less than 2, 2 or more
    sizes = [np.sort(incomes[size == number]) for number in range(3)]
    rows = np.array(
        [[np.diff(np.searchsorted(line, scale), prepend=0) for line in sizes] for scale in scales]
    )
    found = np.c_[rows.sum(axis=(1, 2)), (rows * np.array(AMOUNTS)).sum(axis=(1, 2))]
    return np.asarray(found * table["household_weight"][0].as_py())  # the same for every row


def test_the_living_standards_have_the_published_deciles_and_inequality() -> None:
    """H gives the deciles and the Gini index: the mean of the top tenth is the only number chosen."""
    table = pq.read_table(FOLDER / "data.parquet")
    living = table["income"].to_numpy() / table["consumption_units"].to_numpy()
    order = np.argsort(living)
    living, persons = living[order], table["persons"].to_numpy()[order].astype(float)
    share, below = persons / persons.sum(), np.cumsum(persons) / persons.sum()

    limits = pa_csv.read_csv(fr_types_2019.INPUTS / "living_2019_all.csv")["from"].to_pylist()[1:]
    assert below[np.searchsorted(living, limits) - 1] == pytest.approx(np.arange(1, 10) / 10, abs=0.001)
    received = np.cumsum(share * living) / np.sum(share * living)
    gini = 1 - np.sum(share * (received + np.r_[0, received[:-1]]))
    assert gini == pytest.approx(fr_types_2019.NATIONAL["gini_living_standard"], abs=0.0005)


def test_the_files_are_those_that_the_script_writes(tmp_path: Path) -> None:
    fr_types_2019.main(tmp_path)

    written = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    assert sorted(written) == sorted(["data.parquet", "recipe.json", "sensitivity.json", *_RANGES])
    for name, content in written.items():
        assert content == (FOLDER / name).read_bytes(), name
    for name in _RANGES:
        range_of_incomes = pq.read_table(FOLDER / name)
        assert (range_of_incomes.column_names, range_of_incomes.num_rows) == (["tax_income"], 200_000)


def test_the_tenths_of_the_table_are_those_of_the_results() -> None:
    table = pq.read_table(FOLDER / "data.parquet")
    # A few rows at the limit of two tenths can change side: the incomes are written with five digits
    away = np.abs(household_tenths(table) - table["income_decile"].to_numpy())
    assert away.max() <= 1 and away.sum() < 40


def test_the_checks_that_fail_are_known_with_their_value() -> None:
    """A check that starts or stops failing must be said: here, in _sources.md and in design/lot-10.md."""
    recipe = json.loads((FOLDER / "recipe.json").read_text(encoding="utf-8"))
    checks = recipe["checks"]
    failed = {check["name"]["en"]: check for check in checks if not check["passed"]}

    assert {name: (check["obtained"], check["published"]) for name, check in failed.items()} == {
        "Tax paid on energy at home": (1.8848, 2.1),
        "Tax paid by tenth 10": (207.1704, 250.3),
        "Households of tenth 2 entitled to the energy voucher in 2021": (74.5, 59.9),
        "Households of tenth 3 entitled to the energy voucher in 2021": (6.7, 19.6),
        "Losers in tenth 1 with a carbon tax of 100 EUR/tCO2 and every voucher doubled": (21.2, 24.6),
    }
    assert len(checks) == 27
    for check in failed.values():
        assert check["explanation"]["en"].startswith(("Not explained", "Known error", "Known gap"))
        assert check["explanation"]["fr"].startswith(("Écart", "Erreur connue"))
