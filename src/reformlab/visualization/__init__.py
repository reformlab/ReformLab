# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Charts and tables for notebooks."""

from reformlab.visualization.display import show
from reformlab.visualization.plotting import (
    create_figure_grid,
    plot_bar_series,
    plot_comparison,
    plot_deciles,
    plot_histogram,
    plot_yearly,
    show_figure,
)
from reformlab.visualization.styling import create_figure, style_axes

__all__ = [
    "create_figure",
    "create_figure_grid",
    "plot_bar_series",
    "plot_comparison",
    "plot_deciles",
    "plot_histogram",
    "plot_yearly",
    "show",
    "show_figure",
    "style_axes",
]
