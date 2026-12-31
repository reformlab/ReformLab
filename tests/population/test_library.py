# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""One folder for each population: which ones are found, and what is said of the others."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from reformlab.governance.hashing import hash_file
from reformlab.population.library import BEST_DOCUMENTED, PopulationLibrary, recipe_of
from reformlab.population.table import PopulationError
from reformlab.templates.energy_voucher import POPULATION
from reformlab.text import Text
from tests.populations import HOUSEHOLDS, make_population


@pytest.fixture
def library(tmp_path: Path) -> PopulationLibrary:
    return PopulationLibrary(shipped=tmp_path / "shipped", uploaded=tmp_path / "uploaded")


def _refusal(library: PopulationLibrary, population_id: str) -> PopulationError:
    with pytest.raises(PopulationError) as error:
        library.find(population_id)
    assert error.value.what.en and error.value.why.en and error.value.fix.en
    return error.value


def test_an_empty_computer_has_no_population(library: PopulationLibrary) -> None:
    assert library.ids() == []


def test_shipped_and_uploaded_populations_are_found(library: PopulationLibrary, tmp_path: Path) -> None:
    data = make_population(tmp_path / "shipped" / "france", title="France")
    make_population(tmp_path / "uploaded" / "mine")
    make_population(tmp_path / "uploaded" / "france", title="Not this one")

    assert library.ids() == ["france", "mine"]
    france = library.find("france")
    assert (france.origin, france.data_path, france.recipe["title"]) == ("bundled", data, "France")
    assert library.find("mine").origin == "uploaded"


@pytest.mark.parametrize(
    ("name", "advised"), [("fr-deciles-2017", BEST_DOCUMENTED), ("fr-types-2019", POPULATION)]
)
def test_the_populations_that_refusals_advise_have_this_name(name: str, advised: Text) -> None:
    shipped = Path(__file__).resolve().parents[2] / "data" / "populations" / name
    title = json.loads((shipped / "recipe.json").read_text(encoding="utf-8"))["title"]
    assert advised == Text(f"'{title['en']}' ({name})", f"« {title['fr']} » ({name})")


def test_another_table_in_the_folder_changes_nothing(library: PopulationLibrary, tmp_path: Path) -> None:
    """``persons.parquet`` will come beside the households."""
    data = make_population(tmp_path / "shipped" / "france")
    (data.parent / "persons.parquet").write_bytes(b"not read")
    assert library.find("france").data_path == data


_PATHS = ["", ".", "..", "../shipped/france", "france/", "/etc", "a\\b", ".x"]


@pytest.mark.parametrize("population_id", _PATHS)
def test_an_id_never_leaves_its_folder(
    library: PopulationLibrary, tmp_path: Path, population_id: str
) -> None:
    make_population(tmp_path / "shipped" / "france")
    make_population(tmp_path / "uploaded" / ".x")
    assert _refusal(library, population_id).status_code == 404
    with pytest.raises(PopulationError):
        library.delete(population_id)
    assert (tmp_path / "shipped" / "france").is_dir()


def test_the_file_of_a_recipe_never_leaves_its_folder(library: PopulationLibrary, tmp_path: Path) -> None:
    outside = tmp_path / "secret.csv"
    outside.write_text(HOUSEHOLDS, encoding="utf-8")
    output = {"file": "../../secret.csv", "sha256": "", "rows": 1, "households": 1}
    make_population(tmp_path / "shipped" / "france", output=output)
    assert "missing" in _refusal(library, "france").what.en


@pytest.mark.parametrize(
    ("recipe", "words"),
    [
        (None, "no recipe.json"),
        ("{", "recipe.json"),
        ("[]", "recipe.json"),
        ('{"id": "france"}', "does not give title and output"),
        ('{"id": "france", "title": "France", "output": {"file": "data.csv"}}', "rows and households"),
        ('{"id": "france", "title": "France", "output": 3}', "recipe.json"),
    ],
)
def test_a_folder_that_cannot_be_used_is_listed_and_says_why(
    library: PopulationLibrary, tmp_path: Path, recipe: str | None, words: str
) -> None:
    data = make_population(tmp_path / "shipped" / "france")
    path = data.parent / "recipe.json"
    if recipe is None:
        path.unlink()
    else:
        path.write_text(recipe, encoding="utf-8")
    assert library.ids() == ["france"]
    assert words in _refusal(library, "france").why.en


def test_households_that_are_not_here_are_missed(library: PopulationLibrary, tmp_path: Path) -> None:
    make_population(tmp_path / "shipped" / "france").unlink()
    assert "no file data.csv" in _refusal(library, "france").why.en


def test_a_table_is_added_then_deleted(library: PopulationLibrary, tmp_path: Path) -> None:
    sent = tmp_path / "table.csv"
    sent.write_text(HOUSEHOLDS, encoding="utf-8")

    added = library.add(sent, "my table.csv")

    assert library.ids() == [added.id]
    assert added.data_path.read_text(encoding="utf-8") == HOUSEHOLDS
    assert json.loads((added.data_path.parent / "recipe.json").read_text(encoding="utf-8")) == {
        "id": added.id,
        "title": "my table.csv",
        "warnings": [],
        "output": {
            "file": "data.csv",
            "sha256": hash_file(sent),
            "rows": 2,
            "households": 40,
            "unit": "household",
        },
    }
    library.delete(added.id)
    assert library.ids() == []
    assert not list((tmp_path / "uploaded").iterdir())


def test_a_refused_table_leaves_nothing(library: PopulationLibrary, tmp_path: Path) -> None:
    sent = tmp_path / "table.csv"
    sent.write_text("household_id\n1\n", encoding="utf-8")
    with pytest.raises(PopulationError):
        library.add(sent, "mine.csv")
    assert library.ids() == []


def test_a_shipped_population_is_never_deleted(library: PopulationLibrary, tmp_path: Path) -> None:
    data = make_population(tmp_path / "shipped" / "france")
    with pytest.raises(PopulationError) as error:
        library.delete("france")
    assert error.value.status_code == 403
    assert data.exists()


def test_a_recipe_belongs_to_one_file(tmp_path: Path) -> None:
    data = make_population(tmp_path / "france", title="France")
    assert (recipe_of(data, hash_file(data)) or {})["title"] == "France"

    alone = tmp_path / "data.csv"
    alone.write_text(HOUSEHOLDS, encoding="utf-8")
    beside = data.parent / "persons.csv"
    assert recipe_of(alone, hash_file(alone)) is None
    assert recipe_of(beside, "") is None
    with pytest.raises(PopulationError, match="changed after"):
        recipe_of(data, "another hash")
