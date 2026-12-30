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


@pytest.mark.network()
def test_the_tax_on_diesel_in_spain_has_the_documented_gaps() -> None:
    """``result.md`` holds what ReformLab gives today, and the losses keep the published shape."""
    study = runpy.run_path(str(_STUDIES / "spain_diesel" / "study.py"))
    try:
        study["download"](study["URL"], study["DATA"])
    except OSError as exc:
        pytest.skip(f"the survey could not be downloaded now: {exc}")
    figures = study["figures"]()

    row = runpy.run_path(str(_STUDIES / "report.py"))["Figure"]
    written = (_STUDIES / "spain_diesel" / "result.md").read_text(encoding="utf-8").splitlines()
    assert [row(*figure).row() for figure in figures] == written[-len(figures) :]

    losses = [(published, ours) for label, published, ours, *_ in figures if label.startswith("Loss")]
    assert len(losses) == 10
    # The published ones are read on a picture, within about 0.01 point
    assert all(ours == pytest.approx(published, abs=0.011) for published, ours in losses)
    indices = [(published, ours) for label, published, ours, *_ in figures if "index" in label]
    assert len(indices) == 6
    assert all(ours == pytest.approx(published, abs=0.007) for published, ours in indices)
