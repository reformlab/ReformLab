# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The rules that build a population, on tables small enough to check by hand, then the populations.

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

import fr_households_2019
import fr_types_2019
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from energy_voucher_recipe import losers_of_tenth_1

from reformlab.data.weights import weighted_deciles
from reformlab.governance.hashing import hash_file
from reformlab.interfaces.api import create_adapter, run_scenario
from reformlab.population.synthesis import (
    Assumption,
    Check,
    Recipe,
    calibrate,
    even_tenths,
    scale_to_total,
    split_by_shares,
    write_population,
)
from reformlab.text import Text

POPULATIONS = Path(__file__).resolve().parents[2] / "data" / "populations"
_TEXT = Text.same("words")
OUT_OF_TOLERANCE = {"energy at home", "tenth 9", "tenth 10"}

# 3 census lines of owners in the north and 1 of tenants there; none in the south for tenants.
OBSERVED = pa.table(
    {
        "region": ["north", "north", "north", "south", "south"],
        "tenure": ["owner", "owner", "tenant", "owner", "owner"],
        "heating": ["gas", "oil", "gas", "gas", "oil"],
        "count": [30.0, 10.0, 60.0, 50.0, 50.0],
        "rows": [2, 1, 1, 5, 5],
    }
)


def _household(region: str, tenure: str, weight: float = 100.0) -> pa.Table:
    return pa.table({"household_weight": [weight], "region": [region], "tenure": [tenure], "cars": [2]})


def _shares(split: pa.Table) -> dict[str, float]:
    return dict(zip(split["heating"].to_pylist(), split["household_weight"].to_pylist(), strict=True))


def test_a_household_is_split_with_the_shares_of_those_like_it() -> None:
    split, keys_used = split_by_shares(
        _household("north", "owner"), OBSERVED, ["region", "tenure"], at_least=3
    )
    assert _shares(split) == {"gas": 75.0, "oil": 25.0}
    assert split["cars"].to_pylist() == [2, 2]
    assert keys_used == {2: 1, 1: 0, 0: 0}


@pytest.mark.parametrize(
    ("region", "tenure", "at_least", "expected", "used"),
    [
        # One line only for tenants of the north: all the north is used, 90 gas for 10 oil.
        ("north", "tenant", 2, {"gas": 90.0, "oil": 10.0}, 1),
        # The north has 4 lines, not 5: the whole country is used, 140 gas for 60 oil.
        ("north", "tenant", 5, {"gas": 70.0, "oil": 30.0}, 0),
        # No tenant at all in the south.
        ("south", "tenant", 1, {"gas": 50.0, "oil": 50.0}, 1),
        # A region that was not observed.
        ("west", "owner", 1, {"gas": 70.0, "oil": 30.0}, 0),
    ],
)
def test_a_wider_group_is_used_when_too_few_are_alike(
    region: str, tenure: str, at_least: int, expected: dict[str, float], used: int
) -> None:
    split, keys_used = split_by_shares(
        _household(region, tenure), OBSERVED, ["region", "tenure"], at_least=at_least
    )
    assert _shares(split) == pytest.approx(expected)
    assert [size for size, households in keys_used.items() if households] == [used]


def test_no_household_is_lost_and_the_order_is_kept() -> None:
    three = [("west", "owner", 7.0), ("north", "tenant", 11.0), ("south", "owner", 13.0)]
    households = pa.concat_tables(_household(*one) for one in three)
    households = households.append_column("id", pa.array([1, 2, 3]))
    split, keys_used = split_by_shares(households, OBSERVED, ["region", "tenure"], at_least=2)
    ids, weights = split["id"].to_numpy(), split["household_weight"].to_numpy()
    assert ids.tolist() == [1, 1, 2, 2, 3, 3]
    assert np.bincount(ids, weights)[1:] == pytest.approx([7.0, 11.0, 13.0])
    assert sum(keys_used.values()) == 3


def test_a_column_that_is_already_there_is_refused() -> None:
    with pytest.raises(ValueError, match="tenure"):
        split_by_shares(_household("north", "owner"), OBSERVED, ["region"], at_least=1)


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


def test_each_tenth_holds_a_tenth_of_the_households() -> None:
    tenths = np.array([1, 1, *range(2, 11)])
    weights = np.array([1.0, 3.0, *[10.0] * 7, 6.0, 20.0])
    scaled, factors = even_tenths(weights, tenths)
    assert np.bincount(tenths, scaled)[1:] == pytest.approx([10.0] * 10)
    assert scaled[:2].tolist() == [2.5, 7.5]
    assert (factors[1], factors[9], factors[10]) == pytest.approx((2.5, 10 / 6, 0.5))


def test_a_gap_out_of_tolerance_is_written_with_its_reason(tmp_path: Path) -> None:
    words = {"name": _TEXT, "unit": _TEXT, "source": _TEXT}
    gap: dict[str, Any] = {**words, "obtained": 80.0, "published": 100.0}
    with pytest.raises(ValueError, match="out of tolerance"):
        Check(**gap, tolerance=0.1)
    checks = [Check(**gap, tolerance=0.2), Check(**gap, tolerance=0.1, explanation=_TEXT)]
    write_population(tmp_path, _household("north", "owner"), _recipe(checks))
    written = json.loads((tmp_path / "recipe.json").read_text(encoding="utf-8"))
    assert [(check["passed"], check["explanation"]) for check in written["checks"]] == [
        (True, None),
        (False, asdict(_TEXT)),
    ]


def test_an_assumption_needs_a_range_and_a_source_or_a_reason() -> None:
    with pytest.raises(ValueError, match="needs a range"):
        Assumption("litres", _TEXT, 6.7, _TEXT, Text("", ""), source=_TEXT)
    with pytest.raises(ValueError, match="a source or a reason"):
        Assumption("litres", _TEXT, 6.7, _TEXT, _TEXT)


def test_same_inputs_give_the_same_files(tmp_path: Path) -> None:
    for name in ("first", "second"):
        split, _ = split_by_shares(_household("north", "owner"), OBSERVED, ["region", "tenure"], at_least=1)
        write_population(tmp_path / name, split, _recipe([]))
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


def test_the_shipped_types_are_what_their_builder_produces(tmp_path: Path) -> None:
    fr_types_2019.main(tmp_path)
    written = sorted(path.name for path in tmp_path.iterdir())
    assert {"data.parquet", "recipe.json", "sensitivity.json"} < set(written)
    for file in written:
        assert (tmp_path / file).read_bytes() == (POPULATIONS / "fr-types-2019" / file).read_bytes(), file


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
    _compare_with_published_amounts(POPULATIONS / "fr-types-2019")


@pytest.mark.network()
def test_real_households_are_rebuilt_from_the_public_files(tmp_path: Path) -> None:
    try:
        fr_households_2019.main(tmp_path)
    except OSError as exc:
        pytest.skip(f"a public file could not be downloaded now: {exc}")
    recipe = _read_recipe(tmp_path)
    assert not [warning for warning in recipe["warnings"] if "changed" in warning]
    assert recipe["output"]["rows"] == 485_602
    _compare_with_published_amounts(tmp_path)

    # What fr-types-2019 takes from the same two files.
    shipped = POPULATIONS / "fr-types-2019"
    assert (tmp_path / "census_2023.csv").read_bytes() == (shipped / "census_2023.csv").read_bytes()
    with (shipped / "published_national.csv").open(encoding="utf-8") as file:
        used = {row["key"]: float(row["value"]) for row in csv.DictReader(file)}
    means = {figure["label"]["en"]: figure["value"] for figure in recipe["steps"][0]["counts"]}
    table = pq.read_table(tmp_path / "data.parquet")
    weights, tenths = table["household_weight"].to_numpy(), table["income_decile"].to_numpy()
    units = np.bincount(tenths, weights * table["consumption_units"].to_numpy())[1:]
    expected = [used[f"consumption_units_tenth_{tenth}"] for tenth in range(1, 11)]
    assert units / np.bincount(tenths, weights)[1:] == pytest.approx(expected, abs=6e-4)
    for fuel in ("petrol", "diesel"):
        assert means[f"mean litres per 100 km, {fuel}"] == used[f"litres_per_100km_{fuel}"]
    assert losers_of_tenth_1(table) == pytest.approx(used["losers_tenth_1_households"], abs=0.05)

    # A known error: fewer households entitled to the energy voucher than in fr-types-2019, by 2.8 %
    joined = [check for check in recipe["checks"] if "policy" in check]
    assert [(check["obtained"], check["published"], check["passed"]) for check in joined] == [
        (4974.5, 5115.4, False)
    ]


@pytest.mark.parametrize("name", ["fr-deciles-2017", "fr-types-2019", "fr-foyers-2019"])
def test_a_figure_that_we_calculated_is_never_called_published(name: str) -> None:
    for check in _read_recipe(POPULATIONS / name)["checks"]:
        assert check.get("ours", False) == ("our calculation" in check["source"]["en"]), check["name"]["en"]


def _compare_with_published_amounts(folder: Path) -> None:
    """Run the real engine at 44.6 EUR/tCO2 and compare what households pay, VAT excluded."""
    table = pq.read_table(folder / "data.parquet")
    weights = table["household_weight"].to_numpy()
    tenths = table["income_decile"].to_numpy()
    living = table["income"].to_numpy() / table["consumption_units"].to_numpy()
    assert (weighted_deciles(living, weights) == tenths).all()

    motor = _tax_paid(folder, ["transport_fuel"]) * weights
    homes = _tax_paid(folder, ["heating_fuel", "natural_gas"]) * weights
    paid = np.bincount(tenths, motor + homes)[1:] / np.bincount(tenths, weights)[1:]
    # Callonnec et al., March 2019, part 2 and table 3; Malliet, OFCE policy brief 62, page 8.
    national = {
        "motor fuels": (motor.sum(), 3.1313e9),
        "energy at home": (homes.sum(), 2.1e9),
        "in total": (motor.sum() + homes.sum(), 5.2e9),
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
    assert {name for name, gap in gaps.items() if gap > 1} == OUT_OF_TOLERANCE

    checks = {
        name.split(maxsplit=3 if name.startswith("Tax") else 2)[-1]: check
        for check in _read_recipe(folder)["checks"]
        # Those of one policy: tests/population/test_tax_income_of_homes.py
        if (name := check["name"]["en"]) and "policy" not in check
    }
    assert len(checks) == len(gaps)
    assert {name for name, check in checks.items() if not check["passed"]} == OUT_OF_TOLERANCE
    assert all(checks[name]["explanation"] for name in OUT_OF_TOLERANCE)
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
