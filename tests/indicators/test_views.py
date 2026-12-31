# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The table behind each chart, against figures worked out by hand on five lines."""

from __future__ import annotations

from typing import Any

import numpy as np
import pyarrow as pa
import pytest

from reformlab.governance.manifest import RunManifest
from reformlab.indicators import group_households
from reformlab.indicators.views import MOST_POINTS, OTHERS
from reformlab.interfaces.errors import GroupingRefused, HouseholdsNotKept
from reformlab.interfaces.result import SimulationResult
from reformlab.orchestrator.panel import PanelOutput, describe_households

# Ten households in five lines: what each pays, and 100 EUR given back to all. The income changes by
# +100, -20, -300, 0 and -100 EUR
_LINES = {
    "household_id": ["a", "b", "c", "d", "e"],
    "household_weight": [1.0, 1.0, 2.0, 4.0, 2.0],
    "income": [10_000.0, 20_000.0, 30_000.0, 40_000.0, 50_000.0],
    "tenure": ["tenant", "tenant", "owner", "owner", "owner"],
}
_TAX = [0.0, 120.0, 400.0, 100.0, 200.0]


def _result(population: pa.Table, tax: Any, years: tuple[int, ...] = (2026,)) -> SimulationResult:
    """Make the results of a tax that doubles, triples... each year, with 100 EUR given back to all."""
    income, tax = np.asarray(population["income"]), np.asarray(tax)
    panel = pa.concat_tables(
        pa.table(
            {
                "household_id": population["household_id"],
                "income": income,
                "carbon_tax": times * tax,
                "redistribution": np.full(len(tax), 100.0),
                "disposable_income": income - times * tax + 100,
                "year": [year] * len(tax),
            }
        )
        for times, year in enumerate(years, start=1)
    )
    table = PanelOutput(describe_households(panel, population)[0])
    return SimulationResult(True, "tax", {}, table, _MANIFEST)


_MANIFEST = RunManifest(manifest_id="m", created_at="2026-12-30", engine_version="1", adapter_version="1")
_RESULT = _result(pa.table(_LINES), _TAX, (2026, 2027))


def test_mean_effect_share_of_income_winners_and_losers() -> None:
    view = _RESULT.view("means", ["tenure"])
    assert view.table.to_pylist() == [
        {
            "tenure": "owner",
            "rows": 3,
            "households": 8,
            "mean_income": 40_000.0,  # (2 x 30,000 + 4 x 40,000 + 2 x 50,000) / 8
            "mean_effect": -100.0,  # -(2 x 300 + 2 x 100) / 8
            "share_of_income": pytest.approx(-0.25),
            "households_losing": 4,
            "losers": 50.0,
            "unchanged": 50.0,
            "winners": 0.0,
        },
        {
            "tenure": "tenant",
            "rows": 2,
            "households": 2,
            "mean_income": 15_000.0,
            "mean_effect": 40.0,
            "share_of_income": pytest.approx(100 * 40 / 15_000),
            "households_losing": 1,
            "losers": 50.0,
            "unchanged": 0.0,
            "winners": 50.0,
        },
    ]
    # Without groups, all the households each year. In 2027 the tax is twice as high
    by_year = _RESULT.view("means").table
    assert by_year["year"].to_pylist() == [2026, 2027]
    assert by_year["mean_effect"].to_pylist() == [-72.0, pytest.approx(100 - 2 * 172)]
    crossed = _RESULT.view("means", ["tenure", "year"]).table
    assert crossed.select(["tenure", "year", "mean_effect"]).to_pylist() == [
        {"tenure": "owner", "year": 2026, "mean_effect": -100.0},
        {"tenure": "owner", "year": 2027, "mean_effect": -300.0},
        {"tenure": "tenant", "year": 2026, "mean_effect": 40.0},
        {"tenure": "tenant", "year": 2027, "mean_effect": -20.0},
    ]


def test_spread_inside_a_group() -> None:
    """Owners: 2 lose 300, 2 lose 100, 4 lose nothing. A quarter is 2 of them, half is 4."""
    view = _RESULT.view("spread", ["tenure"], 2026)
    owners, tenants = view.table.to_pylist()
    names = ("rows", "households", "p10", "p25", "p50", "p75", "p90")
    assert [owners[name] for name in names] == [3, 8, -300, -200, -50, 0, 0]
    assert [tenants[name] for name in names] == [2, 2, -20, -20, 40, 100, 100]
    assert view.about == {"rows": 5, "few_rows": 20}


def test_households_by_amount() -> None:
    table = _RESULT.view("distribution").table
    held = {(row["from"], row["to"]): row["households"] for row in table.to_pylist()}
    # Bands of 50 EUR, and one for those whose income does not change. A loss of exactly 100 EUR is with
    # those of 100 to 150, as a gain of exactly 100 would be. The first and the last band have no end
    assert {band: count for band, count in held.items() if count} == {
        (None, -300): 2, (-150, -100): 2, (-50, 0): 1, (0, 0): 4, (100, None): 1,
    }  # fmt: skip
    assert list(held) == [
        (None, -300), *((low, low + 50) for low in range(-300, 0, 50)), (0, 0),
        (0, 50), (50, 100), (100, None),
    ]  # fmt: skip
    assert sum(table["share"].to_pylist()) == pytest.approx(100)

    parts = _RESULT.view("distribution", ["tenure"]).table
    owners = [row["households"] for row in parts.to_pylist() if row["tenure"] == "owner"]
    assert (sum(owners), owners[0], owners[7]) == (8, 2, 4)

    # In the bands of another run, to compare both: all of them, even where nobody is
    assert _RESULT.view("distribution").about["bands"] == (-300, 100, 50)
    wide = _RESULT.view("distribution", bands=(-200, 400, 200)).table.to_pylist()
    assert [(row["from"], row["to"], row["households"]) for row in wide] == [
        (None, -200, 2), (-200, 0, 3), (0, 0, 4), (0, 200, 1), (200, 400, 0), (400, None, 0),
    ]  # fmt: skip
    with pytest.raises(ValueError, match="Bands of 1 euros would be too many"):
        _RESULT.view("distribution", bands=(-300, 100, 1))


def test_bands_of_a_few_cents() -> None:
    small = _result(pa.table(_LINES), [100.3, 99.7, 100.1, 100.0, 100.0])  # -0.30, +0.30, -0.10, 0 and 0
    held = small.view("distribution", bands=(-0.5, 0.5, 0.1)).table.to_pylist()
    assert [(row["from"], row["to"], row["households"]) for row in held if row["households"]] == [
        (-0.4, -0.3, 1), (-0.2, -0.1, 2), (0, 0, 6), (0.3, 0.4, 1),
    ]  # fmt: skip


def test_nobody_whose_income_changes() -> None:
    nothing = _result(pa.table(_LINES), [100.0] * 5)
    assert nothing.view("distribution").table.to_pylist() == [
        {"band": 1, "from": 0.0, "to": 0.0, "households": 10, "share": 100.0}
    ]


def test_state_each_year() -> None:
    first, second = _RESULT.view("budget").table.to_pylist()
    none = {"paid_carbon_tax": -1000.0, "replaced": 0.0}
    assert first == {"year": 2026, "received": 1720.0, **none, "change": 720.0}
    assert second == {"year": 2027, "received": 3440.0, **none, "change": 2440.0}
    # The amounts add up, even for a mean effect of less than one cent, which counts as none
    tiny = _result(pa.table(_LINES), [100.001] * 5)
    (state,) = tiny.view("budget").table.to_pylist()
    assert (state["change"], state["received"] + state["paid_carbon_tax"]) == (0.01, pytest.approx(0.01))
    assert tiny.view("means").table["mean_effect"].to_pylist() == [0]


def test_every_line_is_a_point_when_there_are_few() -> None:
    view = _RESULT.view("points", ["tenure"])
    assert view.table["effect"].to_pylist() == [100, -20, -300, 0, -100]
    assert view.table["sorted_by"].to_pylist() == _LINES["income"]
    assert view.table["households"].to_pylist() == _LINES["household_weight"]
    assert view.about == {"rows": 5, "outside": 0, "colours": ["owner", "tenant"]}


def _many() -> pa.Table:
    rng = np.random.default_rng(1)
    count = 20_000
    return pa.table(
        {
            "household_id": np.arange(count),
            "household_weight": rng.uniform(1, 100, count),
            "income": rng.lognormal(10, 0.5, count),
            "consumption_units": rng.choice([1.0, 1.5, 2.1], count),
            "children": np.minimum(rng.poisson(2, count), 7),
        }
    )


def test_some_of_many_households_stand_for_all_of_them() -> None:
    population = _many()
    result = _result(population, 0.01 * np.asarray(population["income"]))
    view = result.view("points", ["children"])
    drawn, weights = view.table, np.asarray(population["household_weight"])

    assert 0 < drawn.num_rows <= MOST_POINTS and view.about["rows"] == 20_000
    assert view.about["drawn"] == drawn.num_rows
    assert view.table.equals(result.view("points", ["children"]).table)
    # Those left out of the frame are counted; the points stand for all the others
    stands_for = np.asarray(drawn["households"])
    assert 0 < view.about["outside"] < 2.5
    assert stands_for.sum() == pytest.approx(weights.sum() * (1 - view.about["outside"] / 100))
    units = np.asarray(population["consumption_units"])
    all_sorted = np.sort(np.asarray(population["income"]) / units)
    half = np.average(np.asarray(drawn["sorted_by"]) < np.median(all_sorted), weights=stands_for)
    assert half == pytest.approx(0.5, abs=0.02)


def test_a_colour_for_the_values_that_most_households_have() -> None:
    population = _many()
    result = _result(population, 0.01 * np.asarray(population["income"]))
    children = np.asarray(population["children"])
    weights = np.asarray(population["household_weight"])
    most = sorted(range(8), key=lambda n: -weights[children == n].sum())

    colours = {"colours": most[:4], "put_together": 4}
    view = result.view("means", ["decile", "children"])
    assert view.about.items() >= colours.items()
    assert set(view.table["children"].to_pylist()) == {*map(str, most[:4]), OTHERS}
    assert sum(view.table["households"].to_pylist()) == pytest.approx(weights.sum(), rel=1e-4)
    # The same ones in every view, and in every year
    for name in ("spread", "distribution", "points"):
        by = ["decile", "children"] if name == "spread" else ["children"]
        assert result.view(name, by).about.items() >= colours.items()
    # The first dimension keeps all its values, and years or tenths are shown, never put together
    tenths = result.view("means", ["children", "decile"])
    assert tenths.about["shown"] == tenths.about["colours"] == [1, 5, 10]
    assert result.view("means", ["children"]).table.num_rows == 8


def test_a_tax_given_back_in_full_has_no_mean_effect() -> None:
    """What each household pays has cents, and the sum of the effects is not exactly zero for a computer."""
    population = _many()
    weights, tax = np.asarray(population["household_weight"]), 0.0123 * np.asarray(population["income"])
    given = np.average(tax, weights=weights)
    income = np.asarray(population["income"])
    years = (2026, 2027, 2028)
    panel = pa.concat_tables(
        pa.table(
            {
                "household_id": population["household_id"],
                "income": income,
                "disposable_income": income - times * tax + times * given,
                "year": [year] * len(tax),
            }
        )
        for times, year in enumerate(years, start=1)
    )
    table = PanelOutput(describe_households(panel, population)[0])
    result = SimulationResult(True, "tax", {}, table, _MANIFEST)
    residue = (panel["disposable_income"].to_numpy() - np.tile(income, 3))[: len(tax)] @ weights
    assert residue != 0  # else this test proves nothing

    by_year = result.view("means").table
    assert by_year["mean_effect"].to_pylist() == by_year["share_of_income"].to_pylist() == [0, 0, 0]
    assert result.view("budget").table["change"].to_pylist() == [0, 0, 0]
    assert all(row["losers"] > 0 for row in by_year.to_pylist())


def test_the_column_on_which_the_effect_depends_more_than_on_the_tenth() -> None:
    """Tenants pay 300 EUR, owners nothing, whatever their income."""
    population = _many()
    rng = np.random.default_rng(2)
    owns = rng.random(population.num_rows) < 0.5
    size = np.where(np.arange(population.num_rows) < 10, "a few", "all others")
    population = population.append_column("owns", pa.array(owns)).append_column("size", pa.array(size))
    # Ten rows pay much more: too few to say anything of them
    tax = np.where(owns, 0, 300) + np.where(size == "a few", 20_000, 0)
    result = _result(population, tax)
    assert result.view("means", ["decile"]).about["depends_more_on"] == {
        "column": "owns", "lowest": pytest.approx(-200, abs=20), "highest": pytest.approx(100, abs=20),
    }  # fmt: skip
    # A tax on income: nothing to say, as in a run that only kept its groups
    richest = _result(population, 0.05 * np.asarray(population["income"]))
    assert "depends_more_on" not in richest.view("means", ["decile"]).about
    assert result.panel_output is not None
    groups = group_households(result.panel_output.table, ["owns"])
    small = SimulationResult(True, "tax", {}, None, _MANIFEST, groups)
    assert "depends_more_on" not in small.view("means", ["decile"]).about


def test_a_column_drawn_at_random_is_never_said_to_matter() -> None:
    """The highest and the lowest of 40 groups are far apart by chance alone, and further than the tenths."""
    further = 0
    for seed in range(20):
        rng, count = np.random.default_rng(seed), 1_000
        population = pa.table(
            {
                "household_id": np.arange(count),
                "household_weight": rng.lognormal(7, 0.8, count),
                "income": rng.lognormal(10, 0.5, count),
                "department": rng.integers(1, 41, count),
                "region": rng.integers(1, 9, count),
            }
        )
        result = _result(population, rng.gamma(1.5, 300, count))
        tenths = result.view("means", ["decile"])
        assert "depends_more_on" not in tenths.about
        departments = result.view("means", ["department"]).table
        gaps = [np.ptp(np.asarray(table["mean_effect"])) for table in (departments, tenths.table)]
        further += gaps[0] > gaps[1]
    assert further > 15  # else this test proves nothing


def test_a_run_that_kept_its_groups_gives_its_means_and_says_why_not_the_rest() -> None:
    assert _RESULT.panel_output is not None
    groups = group_households(_RESULT.panel_output.table, ["tenure"])
    small = SimulationResult(True, "tax", {}, None, _MANIFEST, groups)
    for name, by in (("means", ["tenure"]), ("means", ["decile", "year"]), ("budget", [])):
        assert small.view(name, by).table.equals(_RESULT.view(name, by).table)
    for name in ("spread", "distribution", "points"):
        with pytest.raises(HouseholdsNotKept, match="only kept its results by group.*keep every household"):
            small.view(name)


def test_groups_that_a_view_cannot_have() -> None:
    for name, by in (
        ("means", ["income"]),
        ("means", ["tenure", "tenure"]),
        ("means", ["decile", "tenure", "year"]),
        ("points", ["decile"]),
        ("budget", ["tenure"]),
    ):
        with pytest.raises(GroupingRefused, match="cannot be read by"):
            _RESULT.view(name, by)
    with pytest.raises(ValueError, match="no year 2030"):
        _RESULT.view("means", ["tenure"], 2030)
