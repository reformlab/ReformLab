# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Published studies whose data anyone can download, done again: see ``validation/README.md``."""

from __future__ import annotations

import runpy
from pathlib import Path

import pytest

_STUDIES = Path(__file__).resolve().parents[2] / "validation"


def test_the_logit_gives_the_published_choices_of_heating() -> None:
    """Every published figure to its last digit, one unit more or less when the study cut it."""
    figures = runpy.run_path(str(_STUDIES / "heating_california" / "study.py"))["figures"]()

    assert len(figures) == 8
    for label, published, ours, decimals in figures:
        assert ours == pytest.approx(published, abs=1.01 * 10**-decimals), label
