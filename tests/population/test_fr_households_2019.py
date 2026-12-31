# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""``fr-households-2019``: its description, its readers and its comparisons, on small invented files.

The population is not in the repository. The last test makes it, on a computer that has its public files in
the folder ``PUBLIC_FILES``: the script says which ones. A test never downloads them.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import fr_households_2019
import fr_households_tables as tables
import numpy as np
import pyarrow as pa
import pytest
from fr_households_checks import EXPLANATIONS, Households
from french_figures import Compared, explained

from reformlab.population.pipeline import read_description
from reformlab.text import Text
from tests.population.test_synthesis import compare_with_published_amounts

PUBLIC_FILES = Path.home() / ".reformlab" / "public-files"
# A new gap fails the test, and so does one that closes. The other checks are named in EXPLANATIONS
TAX_OUT_OF_TOLERANCE = {"energy at home"}
_NAME = Text("Cars", "Voitures")
_UNIT, _SOURCE = Text("%", "%"), Text("a table", "un tableau")


def test_a_sheet_is_read_by_the_place_of_its_cells_even_in_an_archive(tmp_path: Path) -> None:
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    links = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    parts = {
        "xl/_rels/workbook.xml.rels": '<R><Relationship Id="r7" Target="worksheets/sheet3.xml"/></R>',
        "xl/workbook.xml": f'<w xmlns="{main}" xmlns:r="{links}"><sheets><sheet name="Loyers" r:id="r7"/>'
        "</sheets></w>",
        "xl/sharedStrings.xml": f'<s xmlns="{main}"><si><t>DEP</t></si>'
        "<si><r><t>prix </t></r><r><t>d’un\xa0m²</t></r></si></s>",
        # The second cell is missing, and AB is the 28th column
        "xl/worksheets/sheet3.xml": f'<w xmlns="{main}"><sheetData><row><c r="A1" t="s"><v>0</v></c>'
        '<c r="C1" t="s"><v>1</v></c></row><row/><row><c r="AB3"><v>12.5</v></c></row></sheetData></w>',
    }
    with zipfile.ZipFile(tmp_path / "rents.xlsx", "w") as archive:
        for name, text in parts.items():
            archive.writestr(name, text)
    with zipfile.ZipFile(tmp_path / "rents.zip", "w") as archive:
        archive.write(tmp_path / "rents.xlsx", "rents.xlsx")

    for file in ("rents.xlsx", "rents.zip"):
        assert tables.sheet(tmp_path / file, "Loyers") == [
            ["DEP", None, "prix d'un m²"],
            [],
            [*[None] * 27, "12.5"],
        ]


def test_the_part_of_an_amount_in_the_right_group_and_the_gap_allowed() -> None:
    """Two groups of 100 households, with means of 1 and 3: a quarter of the total is in the first."""
    homes = Households(pa.table({"household_weight": [50.0] * 4, "persons": [1, 1, 2, 2]}))
    group = np.array(["low", "low", "high", "high"])

    def split(amounts: list[float]) -> Compared:
        return homes.split(_NAME, np.array(amounts), group, {"low": 1.0, "high": 3.0}, _SOURCE)

    # Twice the published amounts, shared in any way within a group: nothing is misplaced
    assert split([0, 4, 6, 6]).obtained == 100
    # 2 of 8 parts are expected in the first group, 3 are there: an eighth is misplaced
    assert split([3, 3, 5, 5]).obtained == 87.5
    # The same amount for all misplaces a quarter: half of it is allowed
    assert split([1, 1, 1, 1])[1:3] == (75, 100)
    assert split([3, 3, 5, 5]).tolerance == 0.125


def test_a_gap_out_of_tolerance_is_never_silent() -> None:
    passes, fails = (Compared(_NAME, value, 100.0, _UNIT, _SOURCE, 0.05) for value in (96.0, 80.0))
    reason, unknown = (
        Text("No table shows it.", "Aucun tableau ne le montre."),
        Text("Not explained.", "Inconnu."),
    )

    assert [check.explanation for check in explained([passes, fails], {}, unknown)] == [None, unknown]
    assert explained([fails], {"Cars": reason}, unknown)[0].explanation == reason
    with pytest.raises(ValueError, match="Cars"):
        explained([fails], {})
    with pytest.raises(ValueError, match="no check is named"):
        explained([fails], {"Car": reason})


def test_the_description_has_what_it_takes_from_the_other_one(tmp_path: Path) -> None:
    """Reading it refuses an unknown word, a table without a source, a number without a range."""
    fr_households_2019.write_description(tmp_path)

    read = read_description(tmp_path / "description.yaml")
    assert read.id == "fr-households-2019"
    assert {source.id for source in read.sources} >= set(tables.FILES.values())
    assert read.number("households_in_2019") == 29_253_120  # written in fr-types-2019 only
    assert read.number("rent_and_surface") == tables.LARGER_IS_CHEAPER
    copied = {path.name for path in tmp_path.iterdir()}
    assert {"heating_2019.csv", "declared_2019_tenure.csv", "declared_2023_size.csv"} <= copied


def test_the_missing_files_are_all_named_with_their_pages(tmp_path: Path) -> None:
    fr_households_2019.write_description(tmp_path)
    sources = {one.id: one for one in read_description(tmp_path / "description.yaml").sources}

    with pytest.raises(SystemExit) as stopped:
        tables.check_files(tmp_path, sources)
    _, *missing = str(stopped.value).split("\n- ")
    assert [line.split(" is missing")[0] for line in missing] == [*tables.FILES]
    assert all(
        sources[letter].url in line for letter, line in zip(tables.FILES.values(), missing, strict=True)
    )

    (tmp_path / tables.CENSUS).write_text("another file")
    with pytest.raises(SystemExit, match=r"fd-indcvi-2020.parquet is not the file read on 2026-12-30"):
        tables.check_files(tmp_path, sources)


@pytest.mark.network()
@pytest.mark.skipif(not PUBLIC_FILES.is_dir(), reason=f"no public files in {PUBLIC_FILES}")
def test_the_households_are_made_from_the_public_files(tmp_path: Path) -> None:
    fr_households_2019.main(tmp_path, PUBLIC_FILES)

    compare_with_published_amounts(tmp_path, TAX_OUT_OF_TOLERANCE)
    recipe = json.loads((tmp_path / "recipe.json").read_text(encoding="utf-8"))
    assert recipe["output"]["rows"] == 300_000
    failed = {check["name"]["en"] for check in recipe["checks"] if not check["passed"]}
    departments = {name for name in failed if "one of the five departments" in name}
    assert len(departments) == 5
    assert failed - departments == set(EXPLANATIONS)
