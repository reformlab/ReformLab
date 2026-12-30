# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Households made from tables: found again in Spain, where the truth is known, then what is refused.

``tests/fixtures/spain-2019/`` holds 20 tables given to the pipeline, and in ``never_given/`` what the survey
behind them also says. ``validation/spain_households/study.py`` writes both. The small region is made up.
"""

from __future__ import annotations

import json
import runpy
from collections.abc import Callable
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest
import yaml

from reformlab.interfaces.api import run_scenario
from reformlab.population.pipeline import Built, build, read_description
from reformlab.population.table import PopulationError

_ROOT = Path(__file__).resolve().parents[2]
_SPAIN = _ROOT / "tests" / "fixtures" / "spain-2019"


@cache
def _spain(strength: float = 0.4, rows: int = 40_000) -> Built:
    description = read_description(_SPAIN / "description.yaml")
    description = replace(description, start=replace(description.start, rows=rows))
    return build(description, {"income_and_heating": strength})


def _columns(built: Built) -> dict[str, np.ndarray]:
    return {
        name: built.table[name].to_numpy(zero_copy_only=False).astype(str)
        if pa.types.is_string(built.table[name].type)
        else built.table[name].to_numpy()
        for name in built.table.column_names
    }


# --- The truth is found again -----------------------------------------------------------------------------


@pytest.mark.parametrize("file", sorted(path.name for path in _SPAIN.glob("*.csv")))
def test_each_table_given_is_found_again_in_the_households(file: str) -> None:
    """Counted here from the households alone: less than 0.2 % of them are in the wrong case."""
    codes = pa_csv.ConvertOptions(column_types={"community": pa.string()})
    homes = _columns(_spain())
    lines = pa_csv.read_csv(_SPAIN / file, convert_options=codes).to_pylist()
    keys = [name for name in lines[0] if name not in ("count", "share", "mean", "from", "to")]
    amount = file.split("_")[0].replace("motor", "motor_spending").replace("units", "consumption_units")
    counts = homes["people"] if amount == "living" else np.ones(len(homes["people"]))
    drives = homes["motor"] != "none" if amount == "motor_spending" else np.ones(len(counts), dtype=bool)
    groups: dict[tuple[Any, ...], list[tuple[float, float]]] = {}
    for line in lines:
        rows = np.logical_and.reduce([drives, *(homes[key] == line[key] for key in keys)])
        if "mean" in line:
            assert homes[amount][rows].mean() == pytest.approx(line["mean"], rel=1e-3)
        elif "from" in line:
            inside = (homes[amount] >= (line["from"] or 0)) & (homes[amount] < (line["to"] or np.inf))
            group = tuple(line[key] for key in keys)
            groups.setdefault(group, []).append(
                (line["share"], counts[rows & inside].sum() / counts[rows].sum())
            )
        else:
            groups.setdefault((), []).append((line["count"], rows.mean()))
    for group, cases in groups.items():
        wanted, found = np.array(cases).T
        misplaced = np.abs(wanted / wanted.sum() - found).sum() / 2
        assert misplaced < (0.002 if not group else 0.005), (group, misplaced)


def test_what_no_table_shows_has_the_documented_gaps() -> None:
    """``result.md`` holds what the pipeline gives today, next to the survey: found or missed."""
    study = _ROOT / "validation" / "spain_households"
    figures = runpy.run_path(str(study / "study.py"))["figures"]()
    row = runpy.run_path(str(_ROOT / "validation" / "report.py"))["Figure"]
    written = (study / "result.md").read_text(encoding="utf-8").splitlines()
    assert [row(*figure).row() for figure in figures] == written[-len(figures) - 1 : -1]

    ours = {label: (survey, found) for label, survey, found, *_ in figures}
    # Without a link, everyone heats the same way. With one, the gap is that of two halves of the survey
    link = "Households misplaced by tenth and heating, strength {}, %"
    assert ours[link.format("0.0")][1] > 12
    assert ours[link.format("0.4")][1] < 4.2
    gas = [pair for label, pair in ours.items() if label.startswith("Gas")]
    assert len(gas) == 10
    assert all(found == pytest.approx(survey, rel=0.15) for survey, found in gas)
    # Missed, and it stays visible: no table says how much fuel a household of one person buys
    survey, found = ours["Motor fuel, EUR a year, persons: 1"]
    assert found > 1.3 * survey


def test_a_small_move_of_a_threshold_changes_the_right_number_of_households() -> None:
    """Against a table ten times finer: within 10 rows, for each threshold and each move."""
    table, finer = _columns(_spain()), _columns(_spain(rows=400_000))

    def passing(homes: dict[str, np.ndarray], threshold: float, move: float, amount: str = "living") -> float:
        amounts = homes[amount]
        return float(((amounts >= threshold) & (amounts < threshold + move)).mean())

    # The income is the living standard times the consumption units: no table gives it
    for amount, thresholds in {
        "living": (6_000, 8_000, 9_500, 11_000, 13_700, 17_300, 24_000),
        "income": (8_000, 12_000, 16_000, 20_000, 30_000, 55_000),
    }.items():
        for threshold in thresholds:
            for move in (20, 50, 100, 250, 1_000):
                rows = [40_000 * passing(homes, threshold, move, amount) for homes in (table, finer)]
                assert abs(rows[0] - rows[1]) <= 10, (amount, threshold, move)
    # The recipe says from which move the change is right within 10 %
    steps = {step.method.en: step for step in _spain().steps}
    (smallest,) = (
        figure.value for figure in steps["Add 'Living standard'"].counts if "smallest move" in figure.label.en
    )
    assert 100 < smallest < 250
    for threshold in (7_000, 10_000, 13_700, 17_300, 25_000):
        assert passing(table, threshold, smallest) == pytest.approx(
            passing(finer, threshold, smallest), rel=0.1
        )


def test_two_builds_give_the_same_households() -> None:
    again = build(read_description(_SPAIN / "description.yaml"))
    assert again.table.equals(_spain().table)


def test_a_strength_does_not_change_what_the_tables_give() -> None:
    """The extremes move who heats with what, not how many: this is what a range is made of."""
    for strength in (-1.0, 1.0):
        homes, central = _columns(_spain(strength)), _columns(_spain())
        for value in np.unique(central["heating"]):
            assert (homes["heating"] == value).mean() == pytest.approx(
                (central["heating"] == value).mean(), abs=1e-3
            )
        moved, before = (some["living"][some["heating"] == "gas"].mean() for some in (homes, central))
        assert (moved > before) == (strength > 0)


def test_the_recipe_says_each_step_and_each_pair_in_both_languages() -> None:
    built = _spain()
    for step in built.steps:
        for text in (step.method, step.description, *(figure.label for figure in step.counts)):
            assert text.en.strip() and text.fr.strip() and "None" not in text.en + text.fr
    heating = next(step for step in built.steps if step.method.en == "Add 'Heating'")
    assert heating.method.fr == "Ajouter « Chauffage »"
    assert "Lien avec « Niveau de vie » : force 0,4, sur une échelle de -1 à 1." in heating.description.fr
    known = {frozenset(pair.columns): pair for pair in built.pairs}
    assert known[frozenset(("living", "heating"))].known == "estimated"
    assert known[frozenset(("living", "heating"))].strength == 0.4
    assert known[frozenset(("living", "motor"))].known == "seen"  # by tenth of living standard
    assert known[frozenset(("community", "living"))].known == "apart"
    assert len(known) == 9 * 8 / 2


# --- A made-up region, with five tables ---

_TABLES = {
    "persons.csv": "persons,count\n1,40\n2,60\n",
    "persons_tenure.csv": "persons,tenure,count\n1,owner,10\n1,tenant,30\n2,owner,40\n2,tenant,20\n",
    "income.csv": "from,to,share\n,15000,0.25\n15000,30000,0.5\n30000,,0.25\n",
    "tenure_heating.csv": "tenure,heating,share\nowner,gas,60\nowner,electricity,40\ntenant,gas,30\n"
    "tenant,electricity,70\n",
    "gas.csv": "heating,mean\ngas,1000\nelectricity,0\n",
}
_SAID = {"en": "Made up", "fr": "Inventé"}
_NUMBER = {"label": _SAID, "unit": _SAID, "range": _SAID, "assumption": _SAID}


def _region(folder: Path, change: Callable[[dict[str, Any], dict[str, str]], None] | None = None) -> Path:
    """Write the description and the tables of the region, once ``change`` has made its mistake."""
    tables = dict(_TABLES)
    description: dict[str, Any] = {
        "id": "region",
        "title": _SAID,
        "description": _SAID,
        "years": [2025],
        "sources": [
            {"id": "A", "title": "A", "url": "https://example.org", "published": "2025"}
            | {"downloaded": "2025", "licence": "CC0", "tables": list(tables)}
        ],
        "assumptions": [{"name": "homes", "value": 1_000_000, **_NUMBER}],
        "start": {"households": "homes", "rows": 2_000},
        "steps": [
            {"add": "persons", "tables": ["persons.csv"]},
            {"add": "tenure", "tables": ["persons_tenure.csv"]},
            {"add": "income", "tables": ["income.csv"], "shape": "logistic"},
            {"add": "heating", "tables": ["tenure_heating.csv"]},
            {"amount": "energy_natural_gas", "means": ["gas.csv"]},
        ],
        "rules": [],
    }
    if change:
        change(description, tables)
    for name, text in tables.items():
        (folder / name).write_text(text, encoding="utf-8")
    path = folder / "description.yaml"
    path.write_text(yaml.safe_dump(description, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


def test_five_tables_make_a_population_that_can_be_simulated(tmp_path: Path) -> None:
    build(read_description(_region(tmp_path))).write(tmp_path / "region")

    homes = pq.read_table(tmp_path / "region" / "data.parquet")
    assert homes["household_weight"].to_pylist() == [500.0] * 2_000
    recipe = json.loads((tmp_path / "region" / "recipe.json").read_text(encoding="utf-8"))
    assert recipe["output"]["households"] == 1_000_000
    assert [step["method"]["en"] for step in recipe["steps"]][1:3] == ["Add 'persons'", "Add 'tenure'"]
    assert recipe["assumptions"][0]["value"] == 1_000_000

    # Half own their home, so 0.5 x 60 % + 0.5 x 30 % = 45 % burn gas: 1,000 m3 each, 2.086 kgCO2 per m3
    policy = {"rate_schedule": {2025: 100}, "covered_categories": ["natural_gas"]}
    scenario = {"template_name": "carbon-tax-flat-no-redistribution", "policy": policy}
    result = run_scenario(
        scenario | {"start_year": 2025, "end_year": 2025}, population=tmp_path / "region" / "data.parquet"
    )
    assert result.panel_output is not None
    paid = result.panel_output.table.sort_by("household_id")["carbon_tax"].to_numpy()
    assert (paid > 0).mean() == pytest.approx(0.45, abs=0.001)
    assert paid[paid > 0] == pytest.approx(208.6)


def test_an_amount_given_by_limits_is_spread_between_them(tmp_path: Path) -> None:
    """A quarter of the households under 15,000: they are everywhere below, never all in the middle."""
    income = build(read_description(_region(tmp_path))).table["income"].to_numpy()
    assert len(np.unique(income)) == 2_000
    assert (income < 15_000).mean() == pytest.approx(0.25, abs=0.001)
    assert (income < 30_000).mean() == pytest.approx(0.75, abs=0.001)
    # From 15,000 to 30,000: each step of 1,000 holds households, and not only the one of the middle
    shares = np.histogram(income, bins=np.arange(15_000, 31_000, 1_000))[0] / 2_000
    assert shares.min() > 0.02
    assert shares.max() < 0.05


@pytest.mark.parametrize(("strength", "correlation"), [(0, 0), (0.5, 0.71), (1, 1), (-1, -1)])
def test_amounts_added_in_a_row_go_together_only_as_the_link_says(
    strength: float, correlation: float, tmp_path: Path
) -> None:
    """The same households, sorted in the same way, three times: the places must not be the same."""

    def change(description: dict[str, Any], tables: dict[str, str]) -> None:
        steps, about = description["steps"], description["sources"][0]["tables"]
        for name in ("savings", "rent"):
            tables[f"{name}.csv"] = tables["income.csv"]
            about.append(f"{name}.csv")
            steps.append({"add": name, "tables": [f"{name}.csv"], "shape": "logistic"})
        steps[-1]["link"] = {"to": "savings", "strength": "together"}
        description["assumptions"].append({"name": "together", "value": strength, **_NUMBER})

    homes = build(read_description(_region(tmp_path, change))).table
    ranks = [np.argsort(np.argsort(homes[name].to_numpy())) for name in ("savings", "rent", "income")]
    found = np.corrcoef(ranks)
    assert found[0, 1] == pytest.approx(correlation, abs=0.02)
    assert found[0, 2] == pytest.approx(0, abs=0.05)


def test_a_rule_limits_an_amount_before_it_is_given(tmp_path: Path) -> None:
    """Nobody under 9,000: the quarter under 15,000 is spread from 9,000, and the table still holds."""
    change = _rule(must={"income": {"min": 9_000}})
    income = build(read_description(_region(tmp_path, change))).table["income"].to_numpy()
    assert income.min() >= 9_000
    assert (income < 15_000).mean() == pytest.approx(0.25, abs=0.001)


# --- What is refused, and what the person reads ---


def _table(name: str, text: str) -> Callable[..., None]:
    return lambda description, tables: tables.update({name: text})


def _step(number: int, **words: Any) -> Callable[..., None]:
    return lambda description, tables: description["steps"][number].update(words)


def _rule(**words: Any) -> Callable[..., None]:
    return lambda description, tables: description["rules"].append({"name": _SAID, **words})


def _both(*changes: Callable[..., None]) -> Callable[..., None]:
    def change(description: dict[str, Any], tables: dict[str, str]) -> None:
        for one in changes:
            one(description, tables)

    return change


_LINE = "tenant,electricity,70\n"
REFUSED = {
    "a word of a step": (
        lambda description, tables: description["steps"].insert(0, {"draw": "persons"}),
        ("A step starts with 'draw'", "Start each step with add, match, amount, rank, band and mix"),
    ),
    "an option of a step": (
        _step(0, table="persons.csv"),
        ("The word 'table' is not known in 'add persons'",),
    ),
    "a column missing in the description": (
        lambda description, tables: description.pop("title"),
        ("title is missing",),
    ),
    "a number without an assumption": (
        lambda description, tables: description["start"].update(households=1_000_000),
        ("1000000", "assumptions"),
    ),
    "an assumption without a range": (
        lambda description, tables: description["assumptions"][0].pop("range"),
        ("range is missing in 'assumptions'",),
    ),
    "a table without a source": (
        lambda description, tables: description["sources"][0]["tables"].remove("gas.csv"),
        ("No source gives gas.csv", "under 'tables' of the source"),
    ),
    "a table that is not there": (_step(0, tables=["person.csv"]), ("No source gives person.csv",)),
    "a file that is not there": (
        lambda description, tables: tables.pop("gas.csv"),
        ("gas.csv", "next to the description"),
    ),
    "a column that nothing gave": (
        _table("tenure_heating.csv", _TABLES["tenure_heating.csv"].replace("tenure", "tenur", 1)),
        ("tenur", "did you mean 'tenure'"),
    ),
    "a semicolon": (_table("persons.csv", "persons;count\n1;40\n2;60\n"), ("persons.csv", "comma")),
    "an empty cell": (_table("persons.csv", "persons,count\n1,40\n2,\n"), ("persons.csv", "line 3")),
    "a negative number": (_table("persons.csv", "persons,count\n1,40\n2,-6\n"), ("persons.csv", "line 3")),
    "a case written twice": (
        _table("tenure_heating.csv", _TABLES["tenure_heating.csv"] + _LINE),
        ("tenure_heating.csv", "on several lines: tenure = tenant, heating = electricity (lines 5 and 6)"),
    ),
    "a hole between limits": (
        _table("income.csv", _TABLES["income.csv"].replace("15000,30000", "16000,30000")),
        ("income.csv", "hole or overlap on line 3"),
    ),
    "a table that lacks a case": (
        _table("tenure_heating.csv", "tenure,heating,share\nowner,gas,60\nowner,electricity,40\n"),
        ("tenure_heating.csv", "tenure = tenant"),
    ),
    "a mean that lacks a case": (
        _table("gas.csv", "heating,mean\ngas,1000\n"),
        ("gas.csv", "heating = electricity"),
    ),
    "tables that contradict each other": (
        _both(
            _table("national.csv", "heating,count\ngas,80\nelectricity,20\n"),
            _step(3, tables=["tenure_heating.csv", "national.csv"]),
            lambda description, tables: description["sources"][0]["tables"].append("national.csv"),
        ),
        (
            "national.csv",
            "contradicts national.csv: 32.8 % of the households",
            "30 % here, 67.7 % with the rest",
            "'tolerated'",
        ),
    ),
    "a rule that leaves no case": (
        _rule(when={"tenure": "tenant"}, must={"heating": "wood"}),
        ("tenure = tenant", "Made up"),
    ),
    "a rule that a household breaks": (
        _rule(when={"persons": 1}, must={"energy_natural_gas": {"max": 900}}),
        ("not possible: 'Made up'", "rows of 2,000", "such as households", "energy_natural_gas = 1000"),
    ),
    "households tolerated without a reason": (
        _rule(must={"income": {"min": 9_000}}, tolerated=20),
        ("why",),
    ),
    "a link without the order of the words": (
        _both(
            _step(3, link={"to": "income", "strength": "strength"}),
            lambda description, tables: description["assumptions"].append(
                {"name": "strength", "value": 0.2, **_NUMBER}
            ),
        ),
        ("order", "gas", "electricity"),
    ),
    "a condition that nobody meets": (
        _step(4, when={"heating": "coal"}),
        ("No household meets its condition", "heating = electricity; heating = gas"),
    ),
}


@pytest.mark.parametrize("mistake", REFUSED)
def test_a_mistake_is_refused_with_what_to_correct(mistake: str, tmp_path: Path) -> None:
    change, expected = REFUSED[mistake]
    with pytest.raises(PopulationError) as refused:
        build(read_description(_region(tmp_path, change)))
    error = refused.value
    english = " | ".join(part.en for part in (error.what, error.why, error.fix))
    assert not [words for words in expected if words.lower() not in english.lower()], english
    for part in (error.what, error.why, error.fix):
        assert part.en.strip() and part.fr.strip()
        assert part.en != part.fr


def test_a_gap_accepted_by_the_author_stays_written_in_the_recipe(tmp_path: Path) -> None:
    accepted = {"tolerated": 40, "why": {"en": "Two surveys, two dates", "fr": "Deux enquêtes, deux dates"}}
    change, _ = REFUSED["tables that contradict each other"]
    built = build(read_description(_region(tmp_path, _both(change, _step(3, **accepted)))))
    step = next(step for step in built.steps if step.method.en.startswith("Add 'heating"))
    assert "Two surveys, two dates" in step.description.en
    assert "Deux enquêtes, deux dates" in step.description.fr
    assert max(figure.value for figure in step.counts) == pytest.approx(32.8, abs=0.1)
