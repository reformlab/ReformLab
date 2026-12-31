# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a population says of itself, line by line, the range of its numbers, and the command line."""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from reformlab.population.pipeline import Built, Compared, build, closeness, read_description, write_ranges
from reformlab.population.table import PopulationError
from tests.population.test_pipeline import _NUMBER, _region, _step, _table

Change = Callable[[dict[str, Any], dict[str, str]], None]


def _built(folder: Path, *changes: Change) -> Built:
    def change(description: dict[str, Any], tables: dict[str, str]) -> None:
        for one in changes:
            one(description, tables)

    return build(read_description(_region(folder, change)), each_line=True)


def _compared(built: Built, file: str) -> Compared:
    (found,) = [table for table in built.tables if table.table == file]
    return found


def _with(name: str, text: str, step: dict[str, Any]) -> Change:
    """Give one more table, and the step that reads it."""

    def change(description: dict[str, Any], tables: dict[str, str]) -> None:
        tables[name] = text
        description["sources"][0]["tables"].append(name)
        description["steps"].append(step)

    return change


def test_each_line_of_each_table_is_next_to_what_the_households_give(tmp_path: Path) -> None:
    built = _built(tmp_path)
    assert [table.table for table in built.tables] == [
        "persons.csv",
        "persons_tenure.csv",
        "income.csv",
        "tenure_heating.csv",
        "gas.csv",
    ]
    counted = _compared(built, "persons_tenure.csv")
    assert (counted.gives, [line.published for line in counted.lines]) == ("count", [10, 30, 40, 20])
    split = _compared(built, "tenure_heating.csv")
    assert (split.gives, [line.published for line in split.lines]) == ("share", [60, 40, 30, 70])
    means = _compared(built, "gas.csv")
    assert (means.gives, [line.published for line in means.lines]) == ("mean", [1000, 0])
    # Nothing can be a % of 0
    assert [line.gap for line in means.lines] == [pytest.approx(0), None]
    assert closeness(built.tables)[0].close == closeness(built.tables)[0].compared == 2 + 4 + 3 + 4 + 1


def test_a_table_kept_aside_changes_no_household_and_tells_the_gaps(tmp_path: Path) -> None:
    (tmp_path / "without").mkdir()
    (tmp_path / "with").mkdir()
    aside = "persons,heating,share\n1,gas,37.5\n1,electricity,62.5\n2,gas,90\n2,electricity,10\n"
    without = _built(tmp_path / "without")
    kept = _built(tmp_path / "with", _with("aside.csv", aside, {"check": "heating", "tables": ["aside.csv"]}))
    assert kept.table == without.table
    # 1 person: 1/4 own. 2 persons: 2/3 own. Gas: 60 % of owners, 30 % of tenants
    gaps = [line.gap for line in _compared(kept, "aside.csv").lines]
    assert gaps == pytest.approx([0, 0, 50 - 90, 90 - 50], abs=0.5)
    used, checked = closeness(kept.tables)
    assert (used.used, checked.used, checked.close, checked.compared) == (True, False, 2, 4)
    assert kept.steps[-3].method.en == "Check 'heating'"


def test_a_table_with_a_case_missing_shows_its_own_figures_and_the_same_brought_to_100(
    tmp_path: Path,
) -> None:
    """Cars in Brittany: the publication leaves out the 11.8 % without a car."""
    aside = "persons,count\n1,48.0\n2,40.2\n"
    built = _built(tmp_path, _with("aside.csv", aside, {"check": "persons", "tables": ["aside.csv"]}))
    lines = _compared(built, "aside.csv").lines
    assert [line.published for line in lines] == [48.0, 40.2]
    assert [line.in_percent for line in lines] == pytest.approx([100 * 48 / 88.2, 100 * 40.2 / 88.2])
    assert [line.gap for line in lines] == pytest.approx([line.obtained - line.in_percent for line in lines])


def test_a_table_with_other_words_says_which_ones_no_household_has(tmp_path: Path) -> None:
    aside = "persons,heating,share\n1,mains gas,40\n1,electricity,60\n"
    built = _built(tmp_path, _with("aside.csv", aside, {"check": "heating", "tables": ["aside.csv"]}))
    table = _compared(built, "aside.csv")
    assert [case.en for case in table.absent] == ["heating: mains gas"]
    assert table.lines[0].obtained == 0
    assert _compared(built, "tenure_heating.csv").absent == ()


def test_one_table_that_counts_gives_each_of_its_columns_in_turn(tmp_path: Path) -> None:
    """Homes by type, size and income: the types alone, then the sizes of each, then the incomes of both."""

    def only(description: dict[str, Any], tables: dict[str, str]) -> None:
        tables.clear()
        tables["homes.csv"] = (
            "home,size,from,to,count\nflat,small,,20000,40\nflat,small,20000,,20\nflat,large,,20000,10\n"
            "flat,large,20000,40000,20\nflat,large,40000,,10\nhouse,small,,20000,10\nhouse,small,20000,,10\n"
            "house,large,,20000,20\nhouse,large,20000,,60\n"
        ).replace("20000,40000,20\nflat,large,40000,,10", "20000,,30")
        description["sources"][0]["tables"] = ["homes.csv"]
        given = [{"add": name, "tables": ["homes.csv"]} for name in ("home", "size", "income")]
        description["assumptions"].append({"name": "end", "value": 60_000, **_NUMBER})
        description["steps"] = [*given[:2], {**given[2], "highest": "end"}]

    built = _built(tmp_path, only)
    (homes,) = built.tables  # compared once, with all its columns
    assert [line.published for line in homes.lines] == [40, 20, 10, 30, 10, 10, 20, 60]
    assert [line.in_percent for line in homes.lines] == [20, 10, 5, 15, 5, 5, 10, 30]
    assert all(line.is_close for line in homes.lines)
    assert {pair.known for pair in built.pairs} == {"seen"} and len(built.pairs) == 3


def test_a_table_of_shares_cannot_give_a_column_that_comes_later(tmp_path: Path) -> None:
    """A share says nothing of how large its group is."""
    shares = "persons,tenure,share\n1,owner,25\n1,tenant,75\n2,owner,67\n2,tenant,33\n"
    with pytest.raises(PopulationError) as refused:
        _built(
            tmp_path,
            _table("persons_tenure.csv", shares),
            _step(0, add="tenure", tables=["persons_tenure.csv"]),
            _step(1, add="persons", tables=["persons_tenure.csv"]),
        )
    assert "'persons'" in refused.value.why.en


def _litres(**words: Any) -> Change:
    return lambda description, tables: (
        description["assumptions"].append({"name": "litres", "value": 100, **_NUMBER, **words}),
        description["steps"].append(
            {"amount": "energy_transport_fuel", "multiply": ["persons"], "by": "litres"}
        ),
    )


def test_a_range_of_two_numbers_reaches_the_energy_of_each_tenth(tmp_path: Path) -> None:
    built = _built(tmp_path, _litres(range=[80, 150]))
    built.write(tmp_path / "region")
    write_ranges(built, tmp_path / "region")
    found = json.loads((tmp_path / "region/sensitivity.json").read_text(encoding="utf-8"))
    ends = {one["name"]: one["scale"] for one in found}
    assert ends.keys() == {"litres_80", "litres_150"}
    assert ends["litres_80"]["energy_transport_fuel"] == pytest.approx([0.8] * 10)
    assert ends["litres_150"]["energy_transport_fuel"] == pytest.approx([1.5] * 10)
    assert ends["litres_80"].get("energy_natural_gas", [1.0] * 10) == pytest.approx([1.0] * 10)
    (litres,) = [one for one in built.assumptions if one.name == "litres"]
    assert (litres.range.en, litres.range.fr) == ("80 to 150", "80 à 150")


def test_a_range_in_words_changes_no_result(tmp_path: Path) -> None:
    built = _built(tmp_path, _litres())
    built.write(tmp_path / "region")
    write_ranges(built, tmp_path / "region")
    assert not (tmp_path / "region/sensitivity.json").exists()


def _command(*words: str | Path) -> subprocess.CompletedProcess[str]:
    module = [sys.executable, "-m", "reformlab.population.pipeline", *map(str, words)]
    return subprocess.run(module, capture_output=True, text=True, check=False)


def test_the_command_line_makes_the_population_and_says_how_good_it_is(tmp_path: Path) -> None:
    made = _command(_region(tmp_path), tmp_path / "region")
    assert made.returncode == 0, made.stderr
    assert "14 of 14 figures" in made.stdout
    recipe = json.loads((tmp_path / "region/recipe.json").read_text(encoding="utf-8"))
    assert recipe["closeness"] == [{"used": True, "close": 14, "compared": 14, "within": 2.0}]


def test_the_command_line_refuses_in_words(tmp_path: Path) -> None:
    wrong = _region(tmp_path, _table("persons.csv", "persons,count\n1,40\n2,-6\n"))
    refused = _command(wrong, tmp_path / "region")
    assert refused.returncode == 2 and "line 3" in refused.stderr and "Traceback" not in refused.stderr
    assert not (tmp_path / "region").exists()
    in_json = json.loads(_command(wrong, tmp_path / "region", "--json").stderr)
    assert in_json.keys() == {"what", "why", "fix"} and "ligne 3" in in_json["why"]["fr"]
