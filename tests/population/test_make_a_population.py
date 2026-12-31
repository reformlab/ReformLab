# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The page "Make a population" of the documentation: its files make the households that it promises."""

from __future__ import annotations

import re
import shlex
import subprocess
import sys
from dataclasses import fields
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pytest

from reformlab.interfaces.api import run_scenario
from reformlab.population.library import PopulationLibrary
from reformlab.population.pipeline import build, read_description
from reformlab.population.pipeline.description import WORDS
from reformlab.population.table import PopulationError

_ROOT = Path(__file__).resolve().parents[2]
_PACKAGE = _ROOT / "src/reformlab/population/pipeline"
_PAGE = (_ROOT / "docs/src/content/docs/make-a-population.mdx").read_text(encoding="utf-8")
_FILES = dict(re.findall(r'(?s)```\w+ title="([^"]+)"\n(.*?)```', _PAGE))


@pytest.fixture()
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Write every file of the page, as a person who follows it."""
    for name, text in _FILES.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _share(table: pa.Table, **values: object) -> float:
    """Return the % of the households with these values. They all have the same weight."""
    met = [np.array(table[name].to_pylist()) == value for name, value in values.items()]
    return float(100 * np.logical_and.reduce(met).mean())


def test_the_page_shows_the_files_of_the_example_of_the_screen() -> None:
    of_screen = {
        file.name: file.read_text("utf-8") for file in (_PACKAGE / "example").iterdir() if file.is_file()
    }
    assert {
        name.removeprefix("my-region/"): text for name, text in _FILES.items() if "my-region/" in name
    } == of_screen


def test_the_tables_make_a_population_that_the_library_shows_and_a_policy_can_use(folder: Path) -> None:
    command = shlex.split(_FILES["make.sh"].removeprefix("uv run python"))
    subprocess.run([sys.executable, *command], check=True, timeout=100)

    (folder / "uploaded").mkdir()
    library = PopulationLibrary(folder / "data" / "populations", folder / "uploaded")
    data = library.find("my-region").data_path
    table = pq.read_table(data)
    assert table.num_rows == 10_000
    assert table["household_weight"].to_pylist() == [180.0] * 10_000
    assert _share(table, persons=1) == pytest.approx(100 * 620 / 1_800, abs=0.01)
    owners = _share(table, persons=2, tenure="owner") / _share(table, persons=2)
    assert owners == pytest.approx(0.70, abs=0.001)
    # Not one more table: 45 % of the owners, and 50 % of the tenants, heat with gas
    owner = _share(table, tenure="owner")
    assert _share(table, heating="gas") == pytest.approx(0.45 * owner + 0.50 * (100 - owner), abs=0.05)
    recipe = library.find("my-region").recipe
    assert recipe["values"]["tenure"]["owner"] == {"en": "owner", "fr": "propriétaire"}
    # "within 2 points for 8 figures out of 9"
    assert [(one["used"], one["close"], one["compared"]) for one in recipe["closeness"]] == [
        (True, 38, 38),
        (False, 8, 9),
    ]
    assert "Add 'Owner or tenant'" in [step["method"]["en"] for step in recipe["steps"]]
    alone = pc.and_(pc.equal(table["persons"], 1), pc.equal(table["heating"], "gas"))
    assert set(table.filter(alone)["energy_natural_gas"].to_pylist()) == {900}
    burnt = 180 * np.sum(table["energy_natural_gas"].to_numpy())
    policy = {"rate_schedule": {2024: 100}, "covered_categories": ["natural_gas"]}
    scenario = {"template_name": "carbon-tax-flat-no-redistribution", "policy": policy}
    years = {"start_year": 2024, "end_year": 2024}
    result = run_scenario(scenario | years, population=data)
    assert result.panel_output is not None
    paid = 180 * np.sum(result.panel_output.table["carbon_tax"].to_numpy())
    assert paid == pytest.approx(burnt * 2.086e-3 * 100, rel=0.01)

    exec(compile(_FILES["make.py"], "make.py", "exec"), {})
    other = pq.read_table(library.find("my-region-650").data_path)
    assert pc.max(other["energy_transport_fuel"]).as_py() == 2 * 650


def test_a_survey_is_corrected_on_the_published_tables_and_keeps_its_links(folder: Path) -> None:
    built = build(read_description(folder / "my-survey" / "description.yaml"))
    for persons, owners in ((1, 298), (2, 476), (3, 340)):
        assert _share(built.table, persons=persons, tenure="owner") == pytest.approx(
            100 * owners / 1_800, abs=0.01
        )
    assert _share(built.table, heating="gas") == pytest.approx(55, abs=0.01)
    # The households are those of the survey: nobody has the income of one and the heating of another
    names = ("persons", "tenure", "heating", "income", "energy_natural_gas")
    survey = {tuple(line.split(",")[:5]) for line in _FILES["my-survey/survey.csv"].splitlines()[1:]}
    made = {tuple(map(str, line)) for line in zip(*(built.table[name].to_pylist() for name in names))}
    assert {tuple(f"{float(v):g}" if v.replace(".", "").isdigit() else v for v in line) for line in made} == {
        tuple(f"{float(v):g}" if v.isdigit() else v for v in line) for line in survey
    }
    (start, *_) = built.steps
    figures = {figure.label.en: figure.value for figure in start.counts}
    assert figures["% of households misplaced in heating.csv"] < 0.01
    assert 0 < figures["smallest correction of a weight"] < 1 < figures["largest correction of a weight"]
    # Two lone tenants who heat with gas are corrected alike: 1,500 and 1,100 in the survey
    alike = _share(built.table, income=17_000) / _share(built.table, income=22_000)
    assert alike == pytest.approx(1_500 / 1_100, rel=0.01)


def test_a_column_of_the_survey_is_corrected_by_margins_and_not_given_twice(folder: Path) -> None:
    path = folder / "my-survey" / "description.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "steps: []", "steps:\n- {add: heating, tables: [heating.csv]}"
        ),
        encoding="utf-8",
    )
    with pytest.raises(PopulationError) as refused:
        build(read_description(path))
    assert "'margins'" in refused.value.fix.en and "« margins »" in refused.value.fix.fr


@pytest.mark.parametrize(
    ("file", "text", "expected"),
    [
        (
            "persons_tenure.csv",
            "persons,tenure,share\n1,owner,48\n1,tenant,52\n2,owner,70\n2,tenant,30\n3,owner,68\n3,tenant,32\n",
            ("persons_tenure.csv", "the shares of each group", "'count'"),
        ),
        ("heating.csv", "heating,share\ngas,100\n", ("heating.csv", "no line for heating = electricity")),
        ("heating.csv", "heating,share\ngas,55\nelectricity,40\noil,5\n", ("survey.csv", "line 4")),
        # All the tenants of three persons heat with electricity in the survey: 9 % of the households
        ("heating.csv", "heating,share\ngas,99\nelectricity,1\n", ("persons_tenure.csv", "contradict")),
    ],
    ids=["groups without their size", "a case of the survey", "a case of the table", "a contradiction"],
)
def test_a_correction_that_cannot_be_made_is_refused(
    file: str, text: str, expected: tuple[str, ...], folder: Path
) -> None:
    (folder / "my-survey" / file).write_text(text, encoding="utf-8")
    with pytest.raises(PopulationError) as refused:
        build(read_description(folder / "my-survey" / "description.yaml"))
    error = refused.value
    english = " | ".join(part.en for part in (error.what, error.why, error.fix))
    assert not [words for words in expected if words not in english], english
    assert all(part.fr.strip() and part.fr != part.en for part in (error.what, error.why, error.fix))


def test_the_households_of_the_tables_get_their_columns_from_one_household_of_the_survey(
    folder: Path,
) -> None:
    built = build(read_description(folder / "my-survey" / "matched.yaml"))
    assert _share(built.table, persons=3, tenure="tenant") == pytest.approx(100 * 160 / 1_800, abs=0.01)
    survey = [line.split(",") for line in _FILES["my-survey/survey.csv"].splitlines()[1:]]
    of_survey = {(line[1], float(line[3])): (line[2], float(line[4])) for line in survey}
    columns = (
        built.table[name].to_pylist() for name in ("tenure", "income", "heating", "energy_natural_gas")
    )
    for tenure, income, heating, gas in zip(*columns, strict=True):
        assert of_survey[tenure, float(income)] == (heating, gas)
    # Each household of the survey is copied as often as its weight says, among those alike
    tenants = built.table.filter(pa.array(np.array(built.table["tenure"].to_pylist()) == "tenant"))
    weights = {float(line[3]): float(line[5]) for line in survey if line[1] == "tenant"}
    for income, weight in weights.items():
        assert _share(tenants, income=income) == pytest.approx(100 * weight / sum(weights.values()), abs=4)


def test_the_page_names_every_word_and_every_option() -> None:
    rows = dict(re.findall(r"(?m)^\| `(\w+)` \| .* \| (.*) \|$", _PAGE))
    for word, step in WORDS.items():
        options = {field.name for field in fields(step)} - {"name"}
        assert set(re.findall(r"`(\w+)`", rows[word])) == options, word
