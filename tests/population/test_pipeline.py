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


def test_a_table_by_group_of_an_amount_shows_what_the_amount_is_made_of(tmp_path: Path) -> None:
    """The income of the home is computed from an income by person: a table by half of one shows the other."""

    def change(description: dict[str, Any], tables: dict[str, str]) -> None:
        tables["garage.csv"] = "half,garage,share\n1,yes,20\n1,no,80\n2,yes,60\n2,no,40\n"
        description["sources"][0]["tables"] = list(tables)
        description["steps"] += [
            {"amount": "income_of_home", "multiply": ["income", "persons"]},
            {"rank": "half", "of": "income_of_home", "into": 2},
            {"add": "garage", "tables": ["garage.csv"]},
        ]

    pairs = build(read_description(_region(tmp_path, change))).pairs
    known = {frozenset(pair.columns): pair.known for pair in pairs}
    assert known[frozenset(("income", "garage"))] == "seen"
    assert known[frozenset(("heating", "garage"))] == "apart"


def test_an_amount_can_be_linked_with_two_others_at_once(tmp_path: Path) -> None:
    """Rents rise with savings and fall with income, as much as asked, and keep their published limits."""

    def change(description: dict[str, Any], tables: dict[str, str]) -> None:
        for name in ("savings", "rent"):
            tables[f"{name}.csv"] = tables["income.csv"]
            description["sources"][0]["tables"].append(f"{name}.csv")
            description["steps"].append({"add": name, "tables": [f"{name}.csv"], "shape": "logistic"})
        links = {"savings": 0.5, "income": -0.3}
        description["steps"][-1]["link"] = [{"to": to, "strength": f"with_{to}"} for to in links]
        numbers = [{"name": f"with_{to}", "value": value, **_NUMBER} for to, value in links.items()]
        description["assumptions"] += numbers

    built = build(read_description(_region(tmp_path, change)))
    homes = built.table
    found = np.corrcoef(
        [np.argsort(np.argsort(homes[name].to_numpy())) for name in ("rent", "savings", "income")]
    )
    # Three independent amounts, weighed by 0.5, -0.3 and the 0.2 left: 0.5 / 0.62 and -0.3 / 0.62
    assert found[0, 1:] == pytest.approx([0.81, -0.49], abs=0.03)
    assert (homes["rent"].to_numpy() < 15_000).mean() == pytest.approx(0.25, abs=0.001)
    linked = {pair.columns: pair.strength for pair in built.pairs if pair.strength is not None}
    assert {frozenset(columns): strength for columns, strength in linked.items()} == {
        frozenset(("rent", "savings")): 0.5,
        frozenset(("rent", "income")): -0.3,
    }


def test_a_survey_shows_what_it_gives_with_its_keys_but_not_two_keys_together(tmp_path: Path) -> None:
    """Every household had its persons and its heating before: the survey does not link them."""

    def change(description: dict[str, Any], tables: dict[str, str]) -> None:
        lines = [f"{persons},{heating},{persons}" for persons in (1, 2) for heating in ("gas", "electricity")]
        tables["survey.csv"] = "persons,heating,cars,weight\n" + "".join(f"{line},1\n" for line in lines * 5)
        description["sources"][0]["tables"] = list(tables)
        copied = {"match": "survey.csv", "keys": ["persons", "heating"], "copy": ["cars"]}
        description["steps"].append(copied)

    built = build(read_description(_region(tmp_path, change)))
    homes = _columns(built)
    assert (homes["cars"] == homes["persons"]).all()
    known = {frozenset(pair.columns): pair.known for pair in built.pairs}
    assert known[frozenset(("cars", "persons"))] == known[frozenset(("cars", "heating"))] == "seen"
    assert known[frozenset(("persons", "heating"))] == "apart"


@pytest.mark.parametrize("strength", [-1, -0.4, 0, 0.7])
def test_a_table_of_persons_holds_by_person_even_when_large_households_are_poorer(
    strength: float, tmp_path: Path
) -> None:
    """No table tells apart households of one and two persons. The link does, and the table still counts."""
    link = {"link": {"to": "persons", "strength": "together"}, "counted": "persons"}
    change = _both(_step(2, **link), _number("together", strength))
    homes = _columns(build(read_description(_region(tmp_path, change))))
    persons = homes["persons"]
    for limit, share in ((15_000, 0.25), (30_000, 0.75)):
        assert persons[homes["income"] < limit].sum() / persons.sum() == pytest.approx(share, abs=0.001)
    poorest_are_large = (persons[homes["income"] < 15_000] == 2).mean() - (persons == 2).mean()
    assert np.sign(round(poorest_are_large, 2)) == -np.sign(strength)


def test_each_region_has_its_own_limits(tmp_path: Path) -> None:
    """The median of the north is 20,000, that of the south 30,000: no line is common to the two tables."""

    def change(description: dict[str, Any], tables: dict[str, str]) -> None:
        tables["region.csv"] = "region,count\nnorth,60\nsouth,40\n"
        tables["income.csv"] = (
            "region,from,to,share\nnorth,,20000,50\nnorth,20000,,50\nsouth,,30000,50\nsouth,30000,,50\n"
        )
        tables["income_tenure.csv"] = (
            "region,tenure,from,to,share\n"
            "north,owner,,20000,40\nnorth,owner,20000,,60\nnorth,tenant,,20000,60\nnorth,tenant,20000,,40\n"
            "south,owner,,30000,45\nsouth,owner,30000,,55\nsouth,tenant,,30000,55\nsouth,tenant,30000,,45\n"
        )
        description["sources"][0]["tables"] = list(tables)
        description["steps"].insert(0, {"add": "region", "tables": ["region.csv"]})
        (income,) = (step for step in description["steps"] if step.get("add") == "income")
        income |= {"separately_by": "region", "tables": ["income.csv", "income_tenure.csv"]}
        income |= {"shape": "even", "highest": "most"}
        description["assumptions"].append({"name": "most", "value": 90_000, **_NUMBER})

    built = build(read_description(_region(tmp_path, change)))
    homes = _columns(built)
    for region, median, owners_below in (("north", 20_000, 0.40), ("south", 30_000, 0.45)):
        there = homes["region"] == region
        assert (homes["income"][there] < median).mean() == pytest.approx(0.5, abs=0.001)
        owners = there & (homes["tenure"] == "owner")
        assert (homes["income"][owners] < median).mean() == pytest.approx(owners_below, abs=0.002)
    # The recipe says how precise the whole is, then the worst region
    said = {count.label.en: count.value for step in built.steps for count in step.counts}
    whole = said["% of households misplaced in income_tenure.csv"]
    assert whole < said["% of households misplaced in income_tenure.csv, largest by 'region'"] < 0.2


def test_a_rule_limits_an_amount_before_it_is_given(tmp_path: Path) -> None:
    """Nobody under 9,000: the quarter under 15,000 is spread from 9,000, and the table still holds."""
    change = _rule(must={"income": {"min": 9_000}})
    income = build(read_description(_region(tmp_path, change))).table["income"].to_numpy()
    assert income.min() >= 9_000
    assert (income < 15_000).mean() == pytest.approx(0.25, abs=0.001)


def test_the_highest_amounts_have_the_published_mean(tmp_path: Path) -> None:
    """The limits say nothing of those above the last one: their mean is a table like the others."""
    change = _both(_step(2, mean_at_top="top"), _number("top", 52_000))
    built = build(read_description(_region(tmp_path, change)))
    income = built.table["income"].to_numpy()
    assert income[income >= 30_000].mean() == pytest.approx(52_000, rel=1e-6)
    assert (income < 30_000).mean() == pytest.approx(0.75, abs=0.001)
    assert np.quantile(income, 0.99) > 100_000
    said = next(step for step in built.steps if "income.csv" in step.description.en)
    assert "Pareto curve that gives 'Made up'" in said.description.en
    # The curve between two limits is supposed, and the recipe has it with the other assumptions
    assert "logistic_between_limits" in {one.name for one in built.assumptions}


def test_an_open_interval_ends_where_the_assumption_says(tmp_path: Path) -> None:
    change = _both(_step(2, highest="end", shape="even"), _number("end", 50_000))
    income = build(read_description(_region(tmp_path, change))).table["income"].to_numpy()
    assert 49_900 < income.max() <= 50_000
    assert income[income >= 30_000].mean() == pytest.approx(40_000, rel=0.001)


def test_the_curve_between_limits_takes_the_range_that_the_description_gives(tmp_path: Path) -> None:
    built = build(read_description(_region(tmp_path, _number("logistic_between_limits", 1))))
    (curve,) = (one for one in built.assumptions if one.name == "logistic_between_limits")
    assert curve.range.en == "Made up"


def test_a_threshold_moved_a_little_concerns_the_right_number_of_households(tmp_path: Path) -> None:
    """An amount that no table gives: income times one of 40 sizes. Against a table 25 times finer."""

    def taxed(rows: int, threshold_by: str | None) -> tuple[np.ndarray, np.ndarray]:
        def change(description: dict[str, Any], tables: dict[str, str]) -> None:
            tables["size.csv"] = "size,count\n" + "".join(f"{1 + size / 40},1\n" for size in range(40))
            description["sources"][0]["tables"].append("size.csv")
            amount = {"amount": "taxed", "multiply": ["income", "size"], "threshold_by": threshold_by}
            description["steps"] += [{"add": "size", "tables": ["size.csv"]}, amount]
            description["start"]["rows"] = rows

        homes = build(read_description(_region(tmp_path, change))).table
        return homes["taxed"].to_numpy(), homes["persons"].to_numpy()

    finer = taxed(200_000, "persons")

    def most_missed(homes: tuple[np.ndarray, np.ndarray]) -> float:
        """In households out of 8,000, for the worst of 96 moves."""

        def passing(persons: int, threshold: int, move: int, of: tuple[np.ndarray, np.ndarray]) -> float:
            amounts, by = of
            return 8_000 * np.mean((by == persons) & (amounts >= threshold) & (amounts < threshold + move))

        moves = [(p, t, move) for p in (1, 2) for t in range(16_000, 40_000, 1_000) for move in (200, 500)]
        return max(abs(passing(*one, homes) - passing(*one, finer)) for one in moves)

    assert most_missed(taxed(8_000, None)) > 10
    assert most_missed(taxed(8_000, "persons")) < 2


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


def _number(name: str, value: float) -> Callable[..., None]:
    return lambda description, tables: description["assumptions"].append(
        {"name": name, "value": value, **_NUMBER}
    )


def _also(step: int, name: str, text: str) -> Callable[..., None]:
    """One more table for a step, with its source."""

    def change(description: dict[str, Any], tables: dict[str, str]) -> None:
        tables[name] = text
        description["sources"][0]["tables"].append(name)
        description["steps"][step]["tables"].append(name)

    return change


_HEATING, _LINE = _TABLES["tenure_heating.csv"], "tenant,electricity,70\n"
REFUSED = {
    "a word of a step": (
        lambda description, tables: description["steps"].insert(0, {"draw": "persons"}),
        ("A step starts with 'draw'", "Start each step with add, match, amount, rank, band, mix and check"),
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
        _table("tenure_heating.csv", _HEATING.replace("tenure", "tenur", 1)),
        ("tenur", "did you mean 'tenure'"),
    ),
    "a semicolon": (_table("persons.csv", "persons;count\n1;40\n2;60\n"), ("persons.csv", "comma")),
    "an empty cell": (_table("persons.csv", "persons,count\n1,40\n2,\n"), ("persons.csv", "line 3")),
    "a negative number": (_table("persons.csv", "persons,count\n1,40\n2,-6\n"), ("persons.csv", "line 3")),
    "a case written twice": (
        _table("tenure_heating.csv", _HEATING + _LINE),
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
        _also(3, "national.csv", "heating,count\ngas,80\nelectricity,20\n"),
        (
            "national.csv",
            "contradicts national.csv: 32.8% of the households",
            "30% here, 67.7% with the rest",
            "keep the best one only",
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
        _both(_step(3, link={"to": "income", "strength": "strength"}), _number("strength", 0.2)),
        ("order", "gas", "electricity"),
    ),
    "a link stronger than 1": (
        _both(
            _step(3, link={"to": "income", "strength": "strength", "order": ["gas", "electricity"]}),
            _number("strength", 4),
        ),
        ("The strengths of its links add up to 4", "from -1 to 1"),
    ),
    "two links too strong together": (
        _both(
            _step(
                3,
                link=[
                    {"to": "income", "strength": "strength", "order": ["gas", "electricity"]},
                    {"to": "persons", "strength": "strength"},
                ],
            ),
            _number("strength", -0.6),
        ),
        ("The strengths of its links add up to 1.2", "add up to 1 at most"),
    ),
    "a share in % among fractions": (
        _table("income.csv", _TABLES["income.csv"].replace("0.5", "50")),
        ("income.csv", "line 3", "in %"),
    ),
    "shares that miss a case": (
        _table("tenure_heating.csv", _HEATING.replace("city,70", "city,60")),
        ("tenure_heating.csv", "add up to 90", "tenure = tenant", "lines 4 and 5", "proportion"),
    ),
    "a line of totals": (
        _table("persons_tenure.csv", _TABLES["persons_tenure.csv"] + "1,Total,40\n2,Total,60\n"),
        ("persons_tenure.csv", "'Total'", "lines 6 and 7", "Remove these lines"),
    ),
    "a word written in two ways": (
        _table("tenure_heating.csv", _HEATING.replace("tenant,gas", "tenant,Gas")),
        ("tenure_heating.csv", "'Gas' and 'gas'", "lines 2 and 4", "in one way only"),
    ),
    "a word written in two ways in two tables": (
        _also(3, "national.csv", "heating,count\nGas,45\nelectricity,55\n"),
        ("national.csv", "Gas"),
    ),
    "too few rows": (
        lambda description, tables: description["start"].update(rows=5),
        ("With 5 rows", "are not in the case that", "Give more 'rows'"),
    ),
    "groups larger than those already made": (
        _table(
            "tenure_heating.csv", "tenure,heating,count\nowner,gas,60\ntenant,gas,10\ntenant,electricity,30\n"
        ),
        ("tenure_heating.csv", "groups are not as large", "10% of the households"),
    ),
    "a mean at the top under the last limit": (
        _both(_step(2, mean_at_top="top"), _number("top", 29_000)),
        ("No curve gives a mean of 29000 above 30000",),
    ),
    "an end under the last limit": (
        _both(_step(2, highest="end"), _number("end", 20_000)),
        ("income.csv", "20000", "30000"),
    ),
    "a count that is not one": (
        _step(2, counted="tenure"),
        ("'counted' needs a number above 0", "tenure"),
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
