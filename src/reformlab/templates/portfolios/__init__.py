# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy portfolio composition and serialization.

This module provides the PolicyPortfolio frozen dataclass for composing
multiple individual policy templates into named, versioned policy packages.

Story 12.1: Define PolicyPortfolio dataclass and composition logic
"""

from __future__ import annotations

from reformlab.templates.portfolios.composition import (
    Overlap,
    dump_portfolio,
    find_overlaps,
    load_portfolio,
)
from reformlab.templates.portfolios.exceptions import (
    PortfolioError,
    PortfolioSerializationError,
    PortfolioValidationError,
)
from reformlab.templates.portfolios.portfolio import PolicyConfig, PolicyPortfolio

__all__ = [
    "Overlap",
    "PolicyConfig",
    "PolicyPortfolio",
    "PortfolioError",
    "PortfolioValidationError",
    "PortfolioSerializationError",
    "dump_portfolio",
    "find_overlaps",
    "load_portfolio",
]
