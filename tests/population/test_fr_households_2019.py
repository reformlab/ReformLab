# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""``fr-households-2019``: its readers and its comparisons, on small invented files.

The population itself is not in the repository, and its public files are too large to download here.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import fr_households_tables as tables
import numpy as np
import pyarrow as pa
import pytest
from fr_households_checks import Households
from french_figures import Compared, explained

from reformlab.text import Text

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
