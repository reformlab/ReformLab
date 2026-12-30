# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Charts show the figures they are given."""

from __future__ import annotations

from collections.abc import Iterator

import pyarrow as pa
import pytest

matplotlib = pytest.importorskip("matplotlib")
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from reformlab.indicators import statistics_by_group  # noqa: E402
from reformlab.visualization import (  # noqa: E402
    create_figure_grid,
    plot_bar_series,
    plot_comparison,
    plot_histogram,
    plot_yearly,
)

PANEL = pa.table(
    {
        "household_id": [*range(10)] * 2,
        "year": [2026] * 10 + [2025] * 10,
        "income": [float(i) for i in range(10)] * 2,
        "household_weight": [3.0] + [1.0] * 19,
        "carbon_tax": [120.0] + [0.0] * 9 + [float(i) for i in range(10)],
    }
)
YEAR = PANEL.slice(10)


@pytest.fixture(autouse=True)
def close_figures() -> Iterator[None]:
    yield
    plt.close("all")


def test_tenths_are_bars() -> None:
    _, ax = statistics_by_group(YEAR).plot_deciles("carbon_tax", "sum", title="Who pays")

    assert [bar.get_height() for bar in ax.patches] == [float(i) for i in range(10)]
    assert ax.get_title() == "Who pays"


def test_years_are_a_line_and_weights_count() -> None:
    _, ax = plot_yearly(PANEL, "carbon_tax")

    (line,) = ax.get_lines()
    assert line.get_xydata().tolist() == [[2025, 4.5], [2026, 30.0]]  # 3 x 120 / 12


def test_two_runs_are_side_by_side() -> None:
    table = statistics_by_group(YEAR).table
    _, ax = plot_comparison(table, table, "carbon_tax", reform_label="Higher")

    assert len(ax.patches) == 20
    assert [text.get_text() for text in ax.get_legend().get_texts()] == ["Baseline", "Higher"]
    with pytest.raises(ValueError, match="same tenths"):
        plot_comparison(table, table.filter(pa.compute.field("decile") < 6), "carbon_tax")


def test_what_is_not_there_is_named() -> None:
    with pytest.raises(ValueError, match="'missing'"):
        plot_yearly(PANEL, "missing")
    with pytest.raises(ValueError, match="'mode'"):
        plot_yearly(PANEL, "carbon_tax", "mode")
    with pytest.raises(ValueError, match="'missing'.*carbon_tax"):
        statistics_by_group(YEAR).plot_deciles("missing")


def test_a_grid_holds_several_charts() -> None:
    figure, (left, right) = create_figure_grid(1, 2)
    plot_bar_series(["a", "b"], [1.0, 2.0], ax=left)
    plot_histogram([1.0, 1.0, 5.0], bins=2, ax=right)

    assert [bar.get_height() for bar in left.patches] == [1.0, 2.0]
    assert [bar.get_height() for bar in right.patches] == [2.0, 1.0]
    assert left.get_figure() is right.get_figure() is figure
