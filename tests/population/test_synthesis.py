# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The tools that write a population, on tables small enough to check by hand, then the populations.

``fr-types-2019`` goes through the real engine and is compared with published amounts. The gaps out
of tolerance are named in ``OUT_OF_TOLERANCE``: a new one fails the test, and so does one that closes,
because the page ``_sources.md`` of the population must then be corrected.
"""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from reformlab.data.weights import weighted_deciles
from reformlab.governance.hashing import hash_file
from reformlab.interfaces.api import create_adapter, run_scenario
from reformlab.population.synthesis import (
    Assumption,
    Check,
    Recipe,
    calibrate,
    scale_to_total,
    write_population,
)
from reformlab.text import Text

POPULATIONS = Path(__file__).resolve().parents[2] / "data" / "populations"
_TEXT = Text.same("words")
OUT_OF_TOLERANCE = {"energy at home", "tenth 10"}
TWO_ROWS = pa.table({"household_weight": [40.0, 60.0], "cars": [2, 1]})


def test_a_column_reaches_its_total() -> None:
    amounts, factor = scale_to_total(np.array([1.0, 2.0, 0.0]), np.array([10.0, 20.0, 30.0]), 100.0)
    assert factor == 2.0
    assert amounts.tolist() == [2.0, 4.0, 0.0]
    with pytest.raises(ValueError, match="cannot scale"):
        scale_to_total(np.zeros(2), np.ones(2), 100.0)


def test_calibrated_weights_give_the_totals_and_stay_the_closest() -> None:
    """Four rows, two totals. The first two rows count for the same, so they keep their proportion."""
    start = np.array([1.0, 3.0, 4.0, 2.0])
    amounts = np.array([[1.0, 1.0, 1.0, 1.0], [0.0, 0.0, 1.0, 2.0]])
    weights = calibrate(start, amounts, np.array([20.0, 10.0]))
    assert amounts @ weights == pytest.approx([20.0, 10.0])
    assert weights[1] / weights[0] == pytest.approx(3.0)
    # The closest in relative entropy: each total multiplies the weights by a factor, once per unit
    ratio = weights / start
    assert ratio[3] / ratio[2] == pytest.approx(ratio[2] / ratio[0])
    with pytest.raises(ValueError):
        calibrate(start, amounts, np.array([20.0, 50.0]))


def test_a_gap_out_of_tolerance_is_written_with_its_reason(tmp_path: Path) -> None:
    words = {"name": _TEXT, "unit": _TEXT, "source": _TEXT}
    gap: dict[str, Any] = {**words, "obtained": 80.0, "published": 100.0}
    with pytest.raises(ValueError, match="out of tolerance"):
        Check(**gap, tolerance=0.1)
    checks = [Check(**gap, tolerance=0.2), Check(**gap, tolerance=0.1, explanation=_TEXT)]
    write_population(tmp_path, TWO_ROWS, _recipe(checks))
    written = json.loads((tmp_path / "recipe.json").read_text(encoding="utf-8"))
    assert [(check["passed"], check["explanation"]) for check in written["checks"]] == [
        (True, None),
        (False, asdict(_TEXT)),
    ]


def test_a_check_made_with_numpy_can_be_written() -> None:
    check = Check(_TEXT, np.float64(105), np.float64(100), _TEXT, _TEXT, tolerance=0.1)
    assert json.dumps([check.obtained, check.passed]) == "[105.0, true]"


def test_an_assumption_needs_a_range_and_a_source_or_a_reason() -> None:
    with pytest.raises(ValueError, match="needs a range"):
        Assumption("litres", _TEXT, 6.7, _TEXT, Text("", ""), source=_TEXT)
    with pytest.raises(ValueError, match="a source or a reason"):
        Assumption("litres", _TEXT, 6.7, _TEXT, _TEXT)


def test_same_inputs_give_the_same_files(tmp_path: Path) -> None:
    for name in ("first", "second"):
        write_population(tmp_path / name, TWO_ROWS, _recipe([]))
    for file in ("data.parquet", "recipe.json"):
        assert (tmp_path / "first" / file).read_bytes() == (tmp_path / "second" / file).read_bytes()
    output = json.loads((tmp_path / "first" / "recipe.json").read_text(encoding="utf-8"))["output"]
    assert output == {
        "file": "data.parquet",
        "sha256": hash_file(tmp_path / "first" / "data.parquet"),
        "rows": 2,
        "households": 100,
        "unit": "household",
    }


@pytest.mark.parametrize("population", ["fr-types-2019", "fr-deciles-2017", "fr-foyers-2019"])
def test_a_recipe_describes_the_file_next_to_it(population: str) -> None:
    recipe = _read_recipe(POPULATIONS / population)
    assert recipe["id"] == population
    for step in recipe["steps"]:
        for count in step["counts"]:
            name = count["label"]["en"]
            if name.startswith("SHA-256 of "):
                file = POPULATIONS / population / name.removeprefix("SHA-256 of ")
                assert hash_file(file) == count["value"]
    assert hash_file(POPULATIONS / population / recipe["output"]["file"]) == recipe["output"]["sha256"]
    page = (POPULATIONS / population / "_sources.md").read_text(encoding="utf-8")
    for source in recipe["sources"]:
        assert f"| {source['id']} |" in page
        assert source["url"] in page


def test_the_types_give_the_published_amounts() -> None:
    compare_with_published_amounts(POPULATIONS / "fr-types-2019", OUT_OF_TOLERANCE)


@pytest.mark.parametrize("name", ["fr-deciles-2017", "fr-types-2019", "fr-foyers-2019"])
def test_a_figure_that_we_calculated_is_never_called_published(name: str) -> None:
    for check in _read_recipe(POPULATIONS / name)["checks"]:
        assert check.get("ours", False) == ("our calculation" in check["source"]["en"]), check["name"]["en"]


def compare_with_published_amounts(folder: Path, known: set[str]) -> None:
    """Run the real engine at 44.6 EUR/tCO2 and compare what households pay, VAT excluded.

    ``known`` are the gaps out of tolerance. The recipe must have the same amounts and the same failures.
    """
    table = pq.read_table(folder / "data.parquet")
    weights = table["household_weight"].to_numpy()
    tenths = table["income_decile"].to_numpy()
    living = table["income"].to_numpy() / table["consumption_units"].to_numpy()
    assert (weighted_deciles(living, weights) != tenths).mean() < 1e-3

    motor = _tax_paid(folder, ["transport_fuel"]) * weights
    homes = _tax_paid(folder, ["heating_fuel", "natural_gas"]) * weights
    paid = np.bincount(tenths, motor + homes)[1:] / np.bincount(tenths, weights)[1:]
    # Callonnec et al., March 2019, part 2 and table 3; Malliet, OFCE policy brief 62, page 8.
    national = {
        "motor fuels": (motor.sum(), 3.1313e9),
        "energy at home": (homes.sum(), 2.1e9),
        "total": (motor.sum() + homes.sum(), 5.2e9),
        "household": ((motor.sum() + homes.sum()) / weights.sum(), 176.0),
    }
    with (POPULATIONS / "fr-deciles-2017" / "published_results.csv").open(encoding="utf-8") as file:
        study = [float(row["carbon_component_eur"]) for row in csv.DictReader(file)]
    gaps = {name: abs(obtained / published - 1) / 0.10 for name, (obtained, published) in national.items()}
    for tenth, (obtained, published) in enumerate(zip(paid, study, strict=True), start=1):
        gaps[f"tenth {tenth}"] = abs(obtained / published - 1) / 0.15
    # SDES (source Ceren), sheet parc_residences, 2019: gas, then heating oil and bottled gas.
    heating = np.array(table["heating"].to_pylist())
    for name, energy, published in (("with gas", "gas", 10.58), ("with oil or bottled gas", "oil", 3.42)):
        gaps[name] = abs(weights[heating == energy].sum() / 1e6 / published - 1) / 0.10
    assert {name for name, gap in gaps.items() if gap > 1} == known

    checks = {
        name.split(maxsplit=3)[-1]: check
        for check in _read_recipe(folder)["checks"]
        if (name := check["name"]["en"]).startswith("Tax paid")
    }
    assert set(national) | {f"tenth {tenth}" for tenth in range(1, 11)} <= set(checks)
    assert {name for name, check in checks.items() if not check["passed"]} == known
    assert all(checks[name]["explanation"] for name in known)
    for tenth, obtained in enumerate(paid, start=1):
        assert checks[f"tenth {tenth}"]["obtained"] == pytest.approx(obtained, abs=1e-3)


def _tax_paid(folder: Path, covered: list[str]) -> np.ndarray:
    result = run_scenario(
        {
            "template_name": "carbon-tax-flat-no-redistribution",
            "policy": {"rate_schedule": {2019: 44.6}, "covered_categories": covered},
            "start_year": 2019,
            "end_year": 2019,
            "population_path": folder / "data.parquet",
        },
        adapter=create_adapter(),
    )
    assert result.panel_output is not None
    paid = result.panel_output.table.sort_by("household_id")
    ids = pq.read_table(folder / "data.parquet", columns=["household_id"])["household_id"]
    assert paid["household_id"].to_pylist() == ids.to_pylist()
    return np.asarray(paid["carbon_tax"].to_numpy())


def _read_recipe(folder: Path) -> dict[str, Any]:
    content: dict[str, Any] = json.loads((folder / "recipe.json").read_text(encoding="utf-8"))
    return content


def _recipe(checks: list[Check]) -> Recipe:
    return Recipe("test", _TEXT, _TEXT, [2019], [], [], [], checks)
