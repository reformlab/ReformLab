# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The populations on this machine: one folder each, with ``data.*`` and ``recipe.json``.

Shipped and uploaded populations have the same form, in two places. A folder that cannot be
used is not left out of the list: ``find`` says what is wrong with it.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import pyarrow as pa

from reformlab.data.weights import household_weights, unit_of
from reformlab.governance.hashing import hash_file
from reformlab.population.table import EXTENSIONS, PopulationError, read_table
from reformlab.text import Text, listed, number, said

RECIPE_FILE = "recipe.json"
DATA_FILES = tuple(f"data{extension}" for extension in EXTENSIONS)
_OUTPUT = ("file", "sha256", "rows", "households")
BUILD_AGAIN = Text(
    "Build this population again, or upload its table on the screen",
    "Reconstruisez cette population, ou envoyez son tableau depuis l'écran",
)
# Advised by the refusals of what few populations document. Its id is for those who have no screen
BEST_DOCUMENTED = Text(
    "'French households by standard of living, 2017' (fr-deciles-2017)",
    "« Ménages français par niveau de vie, 2017 » (fr-deciles-2017)",
)
Origin = Literal["bundled", "uploaded"]

# An id is the name of a folder, and never a path to another one
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


@dataclass(frozen=True)
class Population:
    """A population that can be opened. ``recipe`` is the content of its ``recipe.json``."""

    id: str
    origin: Origin
    data_path: Path
    recipe: dict[str, Any]


class PopulationLibrary:
    """Finds, lists, adds and deletes populations."""

    def __init__(self, shipped: Path, uploaded: Path) -> None:
        self._shipped = shipped
        self._uploaded = uploaded

    def ids(self) -> list[str]:
        """Return the id of every folder, including those that cannot be used."""
        found = [
            sorted(path.name for path in place.iterdir() if path.is_dir() and _ID.fullmatch(path.name))
            for place in (self._shipped, self._uploaded)
            if place.is_dir()
        ]
        return list(dict.fromkeys(name for names in found for name in names))

    def origin(self, population_id: str) -> Origin:
        """Say where a population comes from. A shipped one hides an uploaded one of the same name.

        Raises:
            PopulationError: If there is no such population.
        """
        if _ID.fullmatch(population_id):
            if (self._shipped / population_id).is_dir():
                return "bundled"
            if (self._uploaded / population_id).is_dir():
                return "uploaded"
        known = ", ".join(self.ids())
        raise PopulationError(
            Text(
                f"There is no population called '{population_id}'",
                f"Il n'y a pas de population appelée « {population_id} »",
            ),
            Text(
                "This population was deleted, or it was never on this server",
                "Cette population a été supprimée, ou n'a jamais été sur ce serveur",
            ),
            Text(
                f"Choose a population of the library ({known}), or upload your table",
                f"Choisissez une population de la liste ({known}), ou envoyez votre tableau",
            ),
            status_code=404,
        )

    def find(self, population_id: str) -> Population:
        """Return a population.

        Raises:
            PopulationError: If there is no such population, or if its folder cannot be used.
        """
        origin = self.origin(population_id)
        folder = self._folder(population_id, origin)
        recipe = read_recipe(folder)
        data = folder / recipe["output"]["file"]
        if data.name not in DATA_FILES or not data.is_file():
            raise PopulationError(
                Text(
                    f"The table of '{population_id}' is missing",
                    f"Le tableau de « {population_id} » est absent",
                ),
                Text(f"Its folder has no file {data.name}", f"Son dossier n'a pas de fichier {data.name}"),
                BUILD_AGAIN,
            )
        return Population(population_id, origin, data, recipe)

    def add(
        self, file: Path, name: str, check: Callable[[pa.Table], None] = lambda households: None
    ) -> Population:
        """Check the table that a user sends, and keep it under its file name.

        ``check`` can refuse the households for a reason that needs the engine.

        Raises:
            PopulationError: If the table is refused. Nothing is kept then.
        """
        table = read_table(file)
        check(table.households)
        population_id = f"uploaded-{uuid.uuid4()}"
        # Hidden until it is complete
        folder = self._uploaded / f".{population_id}"
        folder.mkdir(parents=True)
        try:
            data = folder / f"data{file.suffix.lower()}"
            shutil.copyfile(file, data)
            recipe = {
                "id": population_id,
                "title": name,
                "warnings": [asdict(warning) for warning in table.warnings],
                "output": output_of(data, table.households),
            }
            text = json.dumps(recipe, indent=2, ensure_ascii=False)
            (folder / RECIPE_FILE).write_text(text + "\n", encoding="utf-8")
            folder.rename(self._uploaded / population_id)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return self.find(population_id)

    def delete(self, population_id: str) -> None:
        """Delete a population that a user sent.

        Raises:
            PopulationError: If there is no such population, or if it comes with ReformLab.
        """
        if self.origin(population_id) == "bundled":
            raise PopulationError(
                Text(
                    f"'{population_id}' cannot be deleted", f"« {population_id} » ne peut pas être supprimée"
                ),
                Text("It comes with ReformLab", "Elle est fournie avec ReformLab"),
                Text(
                    "Delete only the tables that you uploaded",
                    "Ne supprimez que les tableaux que vous avez envoyés",
                ),
                status_code=403,
            )
        shutil.rmtree(self._folder(population_id, "uploaded"))

    def _folder(self, population_id: str, origin: Origin) -> Path:
        return (self._shipped if origin == "bundled" else self._uploaded) / population_id


def output_of(data: Path, households: pa.Table) -> dict[str, Any]:
    """Return what a recipe says of its data file. ``unit`` says what ``households`` counts."""
    return {
        "file": data.name,
        "sha256": hash_file(data),
        "rows": households.num_rows,
        "households": round(math.fsum(household_weights(households))),
        "unit": unit_of(households.column_names),
    }


def read_recipe(folder: Path) -> dict[str, Any]:
    """Return what the ``recipe.json`` of a folder says.

    Raises:
        PopulationError: If there is none, or if it lacks what every recipe has.
    """
    try:
        recipe: dict[str, Any] = json.loads((folder / RECIPE_FILE).read_text(encoding="utf-8"))
        absent = [name for name in ("id", "title", "output") if name not in recipe]
        absent = absent or [name for name in _OUTPUT if name not in recipe["output"]]
        if absent:
            names = listed(absent)
            raise ValueError(Text(f"it does not give {names.en}", f"il ne donne pas {names.fr}"))
    except FileNotFoundError as exc:
        raise PopulationError(
            Text(
                f"Nothing describes the population '{folder.name}'",
                f"Rien ne décrit la population « {folder.name} »",
            ),
            Text(f"Its folder has no {RECIPE_FILE}", f"Son dossier n'a pas de fichier {RECIPE_FILE}"),
            BUILD_AGAIN,
        ) from exc
    except (OSError, ValueError, TypeError) as exc:
        why = said(exc)
        raise PopulationError(
            Text(
                f"The description of the population '{folder.name}' cannot be read",
                f"La description de la population « {folder.name} » est illisible",
            ),
            Text(f"{RECIPE_FILE}: {why.en}", f"{RECIPE_FILE} : {why.fr}"),
            BUILD_AGAIN,
        ) from exc
    return recipe


def refuse_policy(recipe: dict[str, Any], policy_type: str, policy: Text) -> None:
    """Refuse a policy on a population that is too far from its published figures, whatever the reform.

    Raises:
        PopulationError: With each figure that decides and is out of tolerance, and its gap.
    """
    gaps = [
        (check["name"], number(100 * (check["obtained"] / check["published"] - 1), "+.0f"))
        for check in recipe.get("checks", [])
        if check.get("policy") == policy_type and check.get("decides") and not check["passed"]
    ]
    if not gaps:
        return
    raise PopulationError(
        Text(
            f"This population is too far from the published figures: {policy.en}",
            f"Cette population est trop loin des chiffres publiés : {policy.fr}",
        ),
        Text(
            "With the law in force, before any reform, it gives: "
            + "; ".join(f"{name['en']}, {gap.en}%" for name, gap in gaps),
            "Avec la loi en vigueur, avant toute réforme, elle donne : "
            + " ; ".join(f"{name['fr']}, {gap.fr} %" for name, gap in gaps),
        ),
        Text(
            "Use your own table, or another population. This one says each gap under Sources and checks",
            "Prenez votre propre tableau, ou une autre population. Celle-ci donne chaque écart dans "
            "Sources et vérifications",
        ),
    )


def recipe_of(data_path: Path, sha256: str) -> dict[str, Any] | None:
    """Return the recipe of a data file, or None when no recipe is about it.

    Raises:
        PopulationError: If the file changed since its recipe was written.
    """
    if data_path.name not in DATA_FILES or not (data_path.parent / RECIPE_FILE).is_file():
        return None
    recipe = read_recipe(data_path.parent)
    if recipe["output"]["file"] != data_path.name:
        return None
    if recipe["output"]["sha256"] != sha256:
        raise PopulationError(
            Text(
                f"The table of '{data_path.parent.name}' is not the one that its description gives",
                f"Le tableau de « {data_path.parent.name} » n'est pas celui que sa description annonce",
            ),
            Text(
                f"{data_path.name} changed after {RECIPE_FILE} was written",
                f"{data_path.name} a changé après l'écriture de {RECIPE_FILE}",
            ),
            BUILD_AGAIN,
        )
    return recipe
