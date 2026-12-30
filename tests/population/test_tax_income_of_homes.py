# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Who is entitled to the energy voucher in ``fr-types-2019``: from the census to the table."""

from __future__ import annotations

import json
from pathlib import Path

import fr_types_2019
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from census_2020_tax_households import homes, read_persons
from tax_income_of_homes import (
    CEILINGS_2021,
    LIMITS,
    UNITS,
    Choices,
    homes_by_tax_income,
    incomes_between,
    limits_every,
    split_by_tax_income,
)

from reformlab.data.weights import household_tenths
from reformlab.templates.energy_voucher import AMOUNTS, CEILINGS

FOLDER = Path(__file__).resolve().parents[2] / "data" / "populations" / "fr-types-2019"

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


def test_the_contract_is_that_of_the_tax_household_of_the_reference_person(tmp_path: Path) -> None:
    columns = ("CANTVILLE", "NUMMI", "LPRF", "STAT_CONJ", "TACT", "AGEREV", "SEXE", "LPRM")
    persons = pa.table(dict(zip(columns, map(list, zip(*_PERSONS, strict=True)), strict=True)))
    same = {"IPONDI": 100.0, "NUMF": "1", "STOCD": "10", "HLML": "2", "METRODOM": "M"}
    for name, value in same.items():
        persons = persons.append_column(name, pa.array([value] * len(_PERSONS)))
    pq.write_table(persons, tmp_path / "census.parquet")

    read = homes(tmp_path / "census.parquet", read_persons(tmp_path / "census.parquet")).to_pylist()

    found = {line["age"]: line for line in read}
    assert sorted(found) == ["30 to 39", "40 to 49", "65 to 74"]
    names = (
        "family",
        "consumption_units",
        "tax_households",
        "persons_declared",
        "earners",
        "earners_declared",
    )
    assert [found["40 to 49"][name] for name in names] == ["couple with children", 1.8, 1, 3, 2, 2]
    assert [found["30 to 39"][name] for name in names] == ["couple with children", 1.8, 2, 2, 2, 1]
    assert [found["65 to 74"][name] for name in names] == ["other", 1.5, 2, 1, 2, 1]
    assert all(line["homes"] == 100 and line["tenure"] == "owner" for line in read)


def test_the_homes_with_a_voucher_are_those_of_the_study() -> None:
    """The figures written in design/lot-10.md, found with another program before the product code."""

    def with_voucher(choices: Choices, ceilings: tuple[float, ...]) -> list[float]:
        number = homes_by_tax_income(choices)[0]
        entitled, spending = _totals(number, LIMITS, np.array(ceilings))
        return [entitled / 1e3, spending / 1e6]

    rule_of_2021 = {"contract_holder": False, "incomes_of_2023": False}
    assert with_voucher(Choices(**rule_of_2021), CEILINGS_2021) == pytest.approx([5197, 783.5], abs=0.5)
    assert with_voucher(Choices(**rule_of_2021, taxed=0.85), CEILINGS_2021)[0] == pytest.approx(5676, abs=1)
    assert with_voucher(Choices(), CEILINGS) == pytest.approx([5048, 754.0], abs=0.5)
    assert with_voucher(Choices(holder=1.0), CEILINGS) == pytest.approx([4233, 646.6], abs=0.5)
    assert with_voucher(Choices(taxed=0.85), CEILINGS) == pytest.approx([5442, 805.7], abs=0.5)
    # How ranks are linked changes who has a voucher, not how many
    assert with_voucher(Choices(same_rank=0.9), CEILINGS) == pytest.approx([5048, 754.0], abs=0.5)


def test_moving_the_ceilings_gives_the_result_of_a_finer_table() -> None:
    """What chose the size of the table: 1.4 % at worst, when the four ceilings move together."""
    table = pq.read_table(FOLDER / "data.parquet")
    weights, units = (table[name].to_numpy() for name in ("household_weight", "tax_units"))
    size, income = np.searchsorted(UNITS, units), table["tax_income"].to_numpy() / units
    fine = limits_every(25)
    exact = homes_by_tax_income(limits=fine)[0]
    # The tenths of the census are not quite even, those of the table are
    exact *= weights.sum() / 10 / exact.sum(axis=(1, 2), keepdims=True)

    gaps = []
    for shift in range(-2000, 9001, 250):
        ceilings = np.array(CEILINGS) + shift
        voucher = np.c_[AMOUNTS, np.zeros(3)][size, np.digitize(income, ceilings)]
        ours = np.array([weights @ (voucher > 0), weights @ voucher])
        gaps.append(ours / _totals(exact, fine, ceilings) - 1)
    assert np.abs(gaps).max() < 0.02
    assert np.abs(gaps[8]).max() < 0.001  # the ceilings of the law


def test_splitting_a_type_changes_neither_its_households_nor_what_they_burn() -> None:
    types, *_ = fr_types_2019.build()
    table = split_by_tax_income(types)

    key = ["income_decile", "cars", "dwelling", "heating", "surface_band"]
    same = [
        "income",
        "consumption_units",
        *(name for name in types.column_names if name.startswith("energy_")),
    ]
    lines = table.group_by(key).aggregate([("household_weight", "sum"), *((name, "min") for name in same)])
    lines, types = (rows.sort_by([(name, "ascending") for name in key]) for rows in (lines, types))
    assert lines["household_weight_sum"].to_numpy() == pytest.approx(
        types["household_weight"].to_numpy(), rel=1e-9
    )
    for name in same:
        assert lines[f"{name}_min"].to_pylist() == types[name].to_pylist()
    for file in ("data.parquet", *_variants()):
        shipped = pq.read_table(FOLDER / file)
        assert household_tenths(shipped).tolist() == shipped["income_decile"].to_pylist(), file


def test_the_checks_that_fail_are_known_with_their_value() -> None:
    """A check that starts or stops failing must be said: here, in _sources.md and in design/lot-10.md."""
    recipe = json.loads((FOLDER / "recipe.json").read_text(encoding="utf-8"))
    checks = [check for check in recipe["checks"] if check.get("policy") == "energy_voucher"]
    failed = {check["name"]["en"]: check for check in checks if not check["passed"]}

    assert {name: (check["obtained"], check["published"]) for name, check in failed.items()} == {
        "Households of tenth 2 entitled to the energy voucher in 2021": (73.4, 59.9),
        "Households of tenth 3 entitled to the energy voucher in 2021": (6.8, 19.6),
        "Losers in tenth 1 with a carbon tax of 100 EUR/tCO2 and every voucher doubled": (28.6, 24.6),
    }
    assert len(checks) == 8
    for check in failed.values():
        assert check["explanation"]["en"].startswith("Known error, not corrected")
        assert check["explanation"]["fr"].startswith("Erreur connue, non corrigée")


def _totals(homes: np.ndarray, limits: np.ndarray, ceilings: np.ndarray) -> np.ndarray:
    """Return the homes entitled and the spending: ``homes`` by tenth, size and cell of tax income."""
    amounts = np.c_[AMOUNTS, np.zeros(3)][:, np.digitize(incomes_between(limits), ceilings)]
    return np.array([(homes * (amounts > 0)).sum(), (homes * amounts).sum()])


def _variants() -> list[str]:
    variants = json.loads((FOLDER / "sensitivity.json").read_text(encoding="utf-8"))
    return [variant["data"] for variant in variants if "data" in variant]
