# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Build ``fr-households-2019``: 300,000 homes of the census, each with its incomes, energy, rent and wealth.

``examples/populations/fr-households-2019/description.yaml`` says how, with every source and assumption. What
it shares with ``fr-types-2019`` is written there only, and copied. This script writes the tables that it
reads, builds the households, compares them with published figures, and makes them again for the range of the
results.

The result is not in the repository, nor the tables: they follow a survey and a census line by line.
The choice of a heating system, in ``fr-households-2019/decisions``, goes with it.

Run: ``uv run python examples/populations/fr_households_2019.py FOLDER FILES``

FILES is a folder where you put the public files. Nothing is downloaded: the script says which ones are
missing, and the pages to take them from. It needs about 4 GB of memory and 20 minutes.

``check_sources.py`` says each week if a file changed. It cannot read those of www.insee.fr and
static.data.gouv.fr, which refuse automated readers: open their pages from time to time.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any

import fr_types_2019 as types
import yaml
from fr_households_checks import checks_of
from fr_households_tables import check_files, write_inputs

from reformlab.population.pipeline import build, read_description

DESCRIPTION = Path(__file__).with_name("fr-households-2019") / "description.yaml"
SAYS_LITTLE = {
    # No table gives them with the tax income, which decides who is entitled to the voucher
    "energy_voucher": (*types.SAYS_LITTLE["energy_voucher"],
                       "occupation", "built", "energy_label", "main_car_energy", "parking", "municipality"),
    # The energy burnt was given without them: no insulation, no climate, no distance to work. A flat and a
    # house of the same surface burn the same
    "carbon_tax": ("energy_label", "built", "dwelling", "occupation", "department", "region"),
}  # fmt: skip


def complete_description() -> dict[str, Any]:
    """Return the description, with what is written in that of ``fr-types-2019``: sources, numbers, words."""
    ours, theirs = (
        yaml.safe_load(path.read_text(encoding="utf-8"))
        for path in (DESCRIPTION, types.INPUTS / "description.yaml")
    )
    copied = ours.pop("from_types")
    sources = {one["id"]: one for one in theirs["sources"]}
    assumptions = {one["name"]: one for one in theirs["assumptions"]}
    return ours | {
        "sources": [
            *(sources[name] | {"tables": tables} for name, tables in copied["sources"].items()),
            *ours["sources"],
        ],
        "assumptions": [*(assumptions[name] for name in copied["assumptions"]), *ours["assumptions"]],
        "names": theirs["names"] | ours["names"],
        "values": theirs["values"] | ours["values"],
    }


def write_description(inputs: Path) -> None:
    """Write the complete description, with the tables that ``fr-types-2019`` already has."""
    text = yaml.safe_dump(complete_description(), allow_unicode=True, sort_keys=False, width=110)
    (inputs / "description.yaml").write_text(text, encoding="utf-8")
    for table in (*types.INPUTS.glob("declared_*.csv"), types.INPUTS / "heating_2019.csv"):
        shutil.copy(table, inputs)


def main(folder: Path, files: Path) -> None:
    inputs = folder / "inputs"
    inputs.mkdir(parents=True, exist_ok=True)
    write_description(inputs)
    description = read_description(inputs / "description.yaml")
    check_files(files, {source.id: source for source in description.sources})
    write_inputs(files, inputs)
    built = build(description)
    checks = checks_of(built.table, files)
    types.write_all(folder, inputs, built, checks, SAYS_LITTLE, "E F S3 S5 S6 S7 S9 S10 S12")
    shutil.copytree(DESCRIPTION.parent / "decisions", folder / "decisions", dirs_exist_ok=True)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: fr_households_2019.py FOLDER FILES")
    main(*map(Path, sys.argv[1:]))
