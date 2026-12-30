# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Charts for notebooks. Each function returns the figure and its axes, so that they can be changed."""

from __future__ import annotations

from typing import TYPE_CHECKING

from reformlab.data.weights import aggregate_field
from reformlab.visualization.styling import create_figure, style_axes

if TYPE_CHECKING:
    from collections.abc import Sequence

    import pyarrow as pa
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure


def create_figure_grid(
    nrows: int, ncols: int, *, figsize: tuple[float, float] = (10, 6)
) -> tuple[Figure, list[Axes]]:
    """Create a grid of charts, and return its axes in one list."""
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(nrows, ncols, figsize=figsize, squeeze=False)
    fig.tight_layout(pad=3.0)
    return fig, list(axes.flat)


def show_figure(fig: Figure) -> None:
    """Show a figure in a notebook."""
    import matplotlib.pyplot as plt

    plt.show()


def plot_histogram(
    values: Sequence[float],
    *,
    title: str = "",
    xlabel: str = "",
    ylabel: str = "Count",
    bins: int | range | list[int] = 10,
    color: str = "steelblue",
    ax: Axes | None = None,
) -> tuple[Figure, Axes]:
    """Draw how many values fall in each interval."""
    fig, ax = _axes(ax)
    ax.hist(values, bins=bins, color=color, alpha=0.8, edgecolor="white")
    style_axes(ax, title=title, xlabel=xlabel, ylabel=ylabel)
    return fig, ax


def plot_bar_series(
    labels: Sequence[object],
    values: Sequence[float],
    *,
    title: str = "",
    xlabel: str = "",
    ylabel: str = "",
    colors: list[str] | str = "steelblue",
    ax: Axes | None = None,
) -> tuple[Figure, Axes]:
    """Draw one bar per label."""
    fig, ax = _axes(ax)
    ax.bar(labels, values, color=colors, alpha=0.8)  # type: ignore[arg-type]
    style_axes(ax, title=title, xlabel=xlabel, ylabel=ylabel)
    return fig, ax


def plot_deciles(
    table: pa.Table, field: str, metric: str = "mean", *, title: str | None = None, color: str = "steelblue"
) -> tuple[Figure, Axes]:
    """Draw a column of the results by tenth of income, from ``statistics_by_group``."""
    by_tenth = _by_tenth(table, field, metric)
    return plot_bar_series(
        list(by_tenth),
        list(by_tenth.values()),
        title=title or f"{field} by Income Decile ({metric})",
        xlabel="Income Decile",
        ylabel=f"{metric.capitalize()} {field}",
        colors=color,
    )


def plot_comparison(
    baseline_table: pa.Table,
    reform_table: pa.Table,
    field: str,
    metric: str = "mean",
    *,
    baseline_label: str = "Baseline",
    reform_label: str = "Reform",
    title: str | None = None,
) -> tuple[Figure, Axes]:
    """Draw the same column of two runs by tenth of income, side by side."""
    baseline, reform = (_by_tenth(table, field, metric) for table in (baseline_table, reform_table))
    if list(baseline) != list(reform):
        raise ValueError(f"The runs do not have the same tenths: {list(baseline)} and {list(reform)}")
    fig, ax = create_figure()
    width = 0.35
    for values, label, color, side in (
        (baseline.values(), baseline_label, "steelblue", -1),
        (reform.values(), reform_label, "coral", 1),
    ):
        places = [tenth + side * width / 2 for tenth in baseline]
        ax.bar(places, list(values), width, label=label, color=color, alpha=0.8)
    ax.legend(fontsize=11)
    style_axes(
        ax,
        title=title or f"{baseline_label} vs {reform_label}: {field} ({metric})",
        xlabel="Income Decile",
        ylabel=f"{metric.capitalize()} {field}",
        xticks=list(baseline),
    )
    return fig, ax


def plot_yearly(
    panel: pa.Table, field: str, metric: str = "mean", *, title: str | None = None, color: str = "steelblue"
) -> tuple[Figure, Axes]:
    """Draw a column of the results year after year, each row counting for its households."""
    if field not in panel.column_names:
        raise ValueError(f"The results have no column '{field}'. They have {panel.column_names}")
    by_year = aggregate_field(panel, ["year"], field).sort_by("year")
    if f"{field}_{metric}" not in by_year.column_names:
        raise ValueError(f"No metric is called '{metric}'. There are count, sum, mean, median, min and max")
    years, values = by_year["year"].to_pylist(), by_year[f"{field}_{metric}"].to_pylist()
    fig, ax = create_figure()
    ax.plot(years, values, marker="o", linewidth=2, color=color, markersize=8)
    style_axes(
        ax,
        title=title or f"{field} Over Time ({metric})",
        xlabel="Year",
        ylabel=f"{metric.capitalize()} {field}",
        xticks=years,
    )
    return fig, ax


def _axes(ax: Axes | None) -> tuple[Figure, Axes]:
    """Return the axes to draw on, new ones if none are given."""
    return create_figure() if ax is None else (ax.get_figure(), ax)  # type: ignore[return-value]


def _by_tenth(table: pa.Table, field: str, metric: str) -> dict[int, float]:
    """Read one metric of one column in a table of figures, by tenth."""
    found = {
        row["decile"]: row["value"]
        for row in table.to_pylist()
        if (row["field_name"], row["metric"]) == (field, metric)
    }
    if not found:
        fields = sorted(set(table["field_name"].to_pylist()))
        raise ValueError(f"No '{metric}' of '{field}' in this table. It has {fields}")
    return dict(sorted(found.items()))
