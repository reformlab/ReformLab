# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""How a file is read. ``tests/acceptance/test_own_table.py`` sends each refusal through the server."""

from __future__ import annotations

import pickle
import re
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest

from reformlab.data.emission_factors import HOUSEHOLD_FUEL_FACTORS
from reformlab.population.table import (
    COLUMNS,
    TAX_HOUSEHOLD_COLUMNS,
    PopulationError,
    columns_by_name,
    read_table,
)
from reformlab.templates.carbon_tax.compute import EMISSIONS_COLUMN, ENERGY_COLUMN_TO_FACTOR
from tests.tax_households import tax_households

_HEADER = "household_id,household_weight,income,carbon_emissions"


def _csv(tmp_path: Path, text: str, encoding: str = "utf-8") -> Path:
    path = tmp_path / "mine.csv"
    path.write_bytes(text.encode(encoding))
    return path


def _parquet(tmp_path: Path, **columns: Any) -> Path:
    path = tmp_path / "mine.parquet"
    table = {"household_id": ["a", "b"], "household_weight": [1, 1], "income": [20_000, 30_000]}
    pq.write_table(pa.table({**table, "carbon_emissions": [2.0, 3.0], **columns}), path)
    return path


def _refusal(path: Path) -> PopulationError:
    with pytest.raises(PopulationError) as error:
        read_table(path)
    assert error.value.what.en and error.value.why.en and error.value.fix.en
    return error.value


def test_the_columns_are_those_of_the_simulation() -> None:
    fuels = {column.name: column for column in COLUMNS if column.energy}
    assert set(fuels) == set(ENERGY_COLUMN_TO_FACTOR)
    factors = {category: unit for category, _, unit, _ in HOUSEHOLD_FUEL_FACTORS}
    for name, category in ENERGY_COLUMN_TO_FACTOR.items():
        per = {"litres per year": "kgCO2/L", "m³ per year": "kgCO2/m³"}[str(fuels[name].unit)]
        assert factors[category] == per
    assert str(columns_by_name([])[EMISSIONS_COLUMN].unit) == "tCO2 per year"


def test_the_page_about_tables_gives_each_column_and_a_good_example(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    page = (root / "docs/src/content/docs/your-own-table.mdx").read_text(encoding="utf-8")
    parts = page.split("## Tax households, for the income tax\n")
    for part, columns in zip(parts, (COLUMNS, TAX_HOUSEHOLD_COLUMNS), strict=True):
        for column in columns:
            assert f"| `{column.name}` | {column.unit or '—'} |" in part
        table = read_table(_csv(tmp_path, part.split("```csv\n")[1].split("```")[0]))
        assert (table.households.num_rows, table.warnings) == (3, ())


def test_numbers_are_numbers_and_codes_stay_text(tmp_path: Path) -> None:
    text = f"\ufeff{_HEADER},area,size,flat\n007, 1 ,2e4,+2.5,01,3,yes\n008,2,30000.5,.5,2A,,no\n"
    households = read_table(_csv(tmp_path, text)).households

    assert households.to_pylist() == [
        {
            "household_id": "007",
            "household_weight": 1.0,
            "income": 20_000.0,
            "carbon_emissions": 2.5,
            "area": "01",
            "size": 3,
            "flat": "yes",
        },
        {
            "household_id": "008",
            "household_weight": 2.0,
            "income": 30_000.5,
            "carbon_emissions": 0.5,
            "area": "2A",
            "size": None,
            "flat": "no",
        },
    ]


def test_a_text_after_many_numbers_does_not_stop_the_reading(tmp_path: Path) -> None:
    """The type of a column is not guessed from the start of the file."""
    lines = [f"{i},1,20000,2,{i}" for i in range(200_000)]
    path = _csv(tmp_path, "\n".join([f"{_HEADER},code", *lines, "last,1,20000,2,2A"]))
    households = read_table(path).households
    assert households.num_rows == 200_001
    assert households.column("code")[-1].as_py() == "2A"


@pytest.mark.parametrize(
    ("text", "words"),
    [
        (f"{_HEADER}\n".replace(",", ";") + "1;1;2;3\n", "separated by commas"),
        (f"{_HEADER}\n".replace(",", ";") + "1;1,5;20000,50;2\n", "separated by commas"),
        ("household_id,household_weight,income,income,carbon_emissions\n1,1,1,1,1\n", "same name"),
        (f"{_HEADER}\n", "no household"),
        ("", "cannot be read"),
        (f"{_HEADER}\n1,1,20000\n", "cannot be read"),
        (f"{_HEADER}\n1,1,20000,2,5\n", "cannot be read"),
        (f"{_HEADER}\n,1,20000,2\n", "no household_id"),
        (f'{_HEADER}\n1,1,"20 000,50",2\n', "not numbers"),
    ],
)
def test_what_a_spreadsheet_can_get_wrong_is_explained(tmp_path: Path, text: str, words: str) -> None:
    assert words in _refusal(_csv(tmp_path, text)).what.en


def test_letters_in_another_encoding_are_explained(tmp_path: Path) -> None:
    for text in (f"{_HEADER},région\n1,1,20000,2,Nord\n", f"{_HEADER},region\n1,1,20000,2,Rhône\n"):
        assert "not in UTF-8" in _refusal(_csv(tmp_path, text, encoding="latin-1")).why.en


def test_the_first_lines_are_named_as_a_spreadsheet_numbers_them(tmp_path: Path) -> None:
    lines = [f"{i},1,{'' if i % 2 else 20000},2" for i in range(20)]
    why = _refusal(_csv(tmp_path, "\n".join([_HEADER, *lines]))).why.en
    assert "lines 3, 5, 7, 9, 11 and 5 more" in why
    assert "row 2." in _refusal(_parquet(tmp_path, income=[20_000.0, None])).why.en


@pytest.mark.parametrize(
    ("columns", "words"),
    [
        ({"income": [1.0, float("nan")]}, "empty cells"),
        ({"income": [1.0, float("inf")]}, "not numbers"),
        ({"income": [True, False]}, "not numbers"),
        ({"household_weight": pa.array(["1", "one"]).dictionary_encode()}, "not numbers"),
        ({"household_id": pa.array(["a", "a"]).dictionary_encode()}, "same household_id"),
    ],
)
def test_the_rules_are_the_same_in_parquet(tmp_path: Path, columns: dict[str, Any], words: str) -> None:
    assert words in _refusal(_parquet(tmp_path, **columns)).what.en


def test_an_empty_cell_of_another_column_is_kept_empty(tmp_path: Path) -> None:
    households = read_table(_parquet(tmp_path, surface=[50.0, float("nan")])).households
    assert households.column("surface").to_pylist() == [50.0, None]


def test_other_files_are_refused(tmp_path: Path) -> None:
    assert "'.xlsx'" in _refusal(tmp_path / "mine.xlsx").why.en
    damaged = tmp_path / "mine.parquet"
    damaged.write_bytes(b"PAR1 no longer a table")
    assert "cannot be read" in _refusal(damaged).what.en


def test_a_negative_income_is_possible(tmp_path: Path) -> None:
    table = read_table(_csv(tmp_path, f"{_HEADER}\n1,1,-500,2\n2,2,30000,2\n"))
    assert table.households.column("income").to_pylist() == [-500, 30_000]
    assert table.warnings == ()


def test_a_table_of_tax_households_has_its_own_columns(tmp_path: Path) -> None:
    """No energy is asked for, and words stay words."""
    table = tax_households()
    path = tmp_path / "mine.csv"
    pa_csv.write_csv(table, path)
    read = read_table(path)
    assert (read.households["situation"].to_pylist(), read.warnings) == (table["situation"].to_pylist(), ())

    pa_csv.write_csv(table.drop_columns(["wages"]), path)
    assert "wages declared by the couple or the person, in EUR per year" in _refusal(path).why.en
    pa_csv.write_csv(table.drop_columns(["tax_parts"]), path)
    assert _refusal(path).what.en == "The table has no tax_parts"


def test_tax_households_are_never_called_households(tmp_path: Path) -> None:
    table, path = tax_households(), tmp_path / "mine.csv"
    twice = {"household_id": ["1"] * len(table)}
    wrong = [table.slice(0, 0), table.drop_columns(["household_weight"]), tax_households(**twice)]
    for name in ("household_id", "wages"):
        wrong.append(tax_households(**{name: [None, *table[name].to_pylist()[1:]]}))
    said = []
    for one in wrong:
        pa_csv.write_csv(one, path)
        refusal = _refusal(path)
        said += [refusal.what, refusal.why, refusal.fix]
    pa_csv.write_csv(tax_households(income=[1_000.0] * len(table)), path)
    said += read_table(path).warnings
    assert len(said) == 16
    for text in said:
        assert "household" not in re.sub(r"tax households?|household_\w+", "", text.en), text.en
        assert "ménage" not in text.fr, text.fr


@pytest.mark.parametrize(
    ("column", "value", "words"),
    [
        ("situation", "divorced", "'divorced' on line 2"),
        ("situation", None, "empty on line 2"),
        ("half_part_box", "Z", "'Z' on line 2"),
        ("overseas_reduction", 25, "'25.0' on line 2"),
        ("children", 1.5, "1.5 on line 2"),
        ("over_65", 2, "2 on line 2. A couple has two declarants"),
    ],
)
def test_a_wrong_cell_of_a_tax_household_is_refused(
    tmp_path: Path, column: str, value: Any, words: str
) -> None:
    """The first family is a single person. Nothing is rounded, cut or read as zero."""
    table = tax_households()
    others = table[column].to_pylist()[1:] if column in table.column_names else [0] * (len(table) - 1)
    path = tmp_path / "mine.csv"
    pa_csv.write_csv(tax_households(**{column: [value, *others]}), path)
    assert words in _refusal(path).why.en


def test_the_refusal_survives_a_change_of_process() -> None:
    error = PopulationError("what", "why", "fix", 404)
    copy = pickle.loads(pickle.dumps(error))
    assert (copy.what, copy.why, copy.fix, copy.status_code) == ("what", "why", "fix", 404)
    assert str(copy) == str(error)
