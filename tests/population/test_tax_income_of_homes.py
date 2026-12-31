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
from energy_voucher_recipe import VARIANTS
from tax_income_of_homes import (
    CEILINGS_2021,
    LIMITS,
    TAX_INCOME_PER_PART,
    UNITS,
    Choices,
    homes_below,
    homes_by_tax_income,
    incomes_between,
    limits_every,
    split_by_tax_income,
    tax_parts,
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


_TABLES = {"data.parquet": Choices(), **{f"{name}.parquet": choice for name, (choice, _) in VARIANTS.items()}}


@pytest.mark.parametrize("file", _TABLES)
def test_a_small_move_of_the_ceilings_gives_the_change_of_a_finer_table(file: str) -> None:
    """The results show a change, not a level: both are compared with cells of 10 EUR, in every table."""
    assert sorted(_variants()) == sorted(_TABLES)[1:]
    table = pq.read_table(FOLDER / file)
    fine = limits_every(10)
    homes = homes_by_tax_income(_TABLES[file], limits=fine)[0]
    # The tenths of the census are not quite even, those of the table are
    homes *= table["household_weight"].to_numpy().sum() / 10 / homes.sum(axis=(1, 2), keepdims=True)

    def both(ceilings: np.ndarray) -> np.ndarray:
        return np.array([entitled_and_spending(table, ceilings), _totals(homes, fine, ceilings)])

    law = np.array(CEILINGS)
    in_force = both(law)
    for moved in (law + [0, 0, 0, 50], law + [0, 0, 0, 100], law - [0, 0, 0, 100], 1.01 * law, 1.1 * law):
        ours, exact = both(moved) - in_force
        assert ours == pytest.approx(exact, rel=0.05), moved

    # The four ceilings together, by steps of 50 EUR: what the warning of the recipe says
    levels = np.array([both(law + shift) for shift in range(-2000, 9001, 50)])
    assert np.abs(levels[:, 0] / levels[:, 1] - 1).max() < 0.005
    for steps in (1, 2, 5):  # 50, 100 and 250 EUR
        changes = levels[steps:] - levels[:-steps]
        households, spending = np.abs(changes[:, 0] - changes[:, 1]).max(axis=0)
        assert households < 20_000 and spending < 1.3e6


def entitled_and_spending(table: pa.Table, ceilings: np.ndarray) -> np.ndarray:
    """Return the households entitled to a voucher with these ceilings, and what it costs."""
    weights, units = (table[name].to_numpy() for name in ("household_weight", "tax_units"))
    band = np.digitize(table["tax_income"].to_numpy() / units, ceilings)
    voucher = np.c_[AMOUNTS, np.zeros(3)][np.searchsorted(UNITS, units), band]
    return np.array([weights @ (voucher > 0), weights @ voucher])


def test_the_parts_of_a_home_are_those_of_all_its_tax_households() -> None:
    """By hand, with the rule of the aid to buy a car: a parent alone counts 2 parts with one child."""
    homes = {
        # family, persons on the declaration of the reference person, those who work, tax households: parts
        ("man alone", 1, 1, 1): 1,
        ("couple", 2, 1, 1): 2,
        ("couple", 1, 1, 2): 2,  # two declarations
        ("couple with children", 4, 1, 1): 3,
        ("couple with children", 5, 2, 1): 4,  # the third child counts for one part
        ("couple with children", 2, 1, 2): 2.5,  # not married: the child is with the first
        ("couple with children", 3, 2, 2): 3.5,  # married, a child, and one more who declares alone
        ("one parent", 2, 1, 1): 2,
        ("one parent", 1, 1, 2): 2,  # the child declares alone
        ("other", 1, 1, 3): 3,
    }
    names = ("family", "persons_declared", "earners_declared", "tax_households")
    lines = dict(zip(names, map(np.array, zip(*homes, strict=True)), strict=True))

    assert tax_parts(lines).tolist() == list(homes.values())


def test_a_ceiling_on_the_income_by_part_moves_as_in_the_census() -> None:
    """The aid to buy a car: the share of each tenth under a ceiling, and its change when the ceiling moves."""
    table = pq.read_table(FOLDER / "data.parquet")
    income, weights, tenths = (
        table[name].to_numpy() for name in (TAX_INCOME_PER_PART, "household_weight", "income_decile")
    )
    ceilings = np.arange(2_000, 60_001, 100)

    def under(rows: np.ndarray) -> np.ndarray:
        order = np.argsort(income[rows])
        reached = np.r_[0, np.cumsum(weights[rows][order])] / weights[rows].sum()
        return np.asarray(reached[np.searchsorted(income[rows][order], ceilings, side="right")])

    ours = np.array([under(tenths == tenth) for tenth in range(1, 11)])
    exact = np.array([np.interp(ceilings, limits, below) for below, limits in homes_below()])
    assert np.abs(ours - exact).max() < 0.012
    for steps in (5, 10, 20):  # 500, 1,000 and 2,000 EUR: up to a third of a tenth
        changes = (ours[:, steps:] - ours[:, :-steps]) - (exact[:, steps:] - exact[:, :-steps])
        assert np.abs(changes).max() < 0.02
    # Homes and flats of a tenth, with or without a car, have the same incomes
    dwelling = np.array(table["dwelling"].to_pylist())
    for tenth in range(1, 11):
        kinds = [under((tenths == tenth) & (dwelling == kind)) for kind in ("flat", "house")]
        assert np.abs(kinds[0] - kinds[1]).max() < 0.03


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
    assert len(checks) == 9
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
