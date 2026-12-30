# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Charts and tables for notebooks."""

from reformlab.visualization.display import show
from reformlab.visualization.plotting import (
    plot_bar_series,
    plot_comparison,
    plot_deciles,
    plot_yearly,
)
from reformlab.visualization.styling import create_figure, style_axes

__all__ = [
    "create_figure",
    "plot_bar_series",
    "plot_comparison",
    "plot_deciles",
    "plot_yearly",
    "show",
    "style_axes",
]
