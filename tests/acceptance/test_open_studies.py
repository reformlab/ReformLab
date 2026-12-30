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

    pairs = {label: (published, ours) for label, published, ours, *_ in figures}
    euros = [pair for label, pair in pairs.items() if label.startswith("Loss") and "EUR" in label]
    percents = [pair for label, pair in pairs.items() if label.startswith("Loss") and "%" in label]
    assert len(euros) == len(percents) == 10
    # An elasticity of -0.15 or a price up by 9.3 % would already be out
    assert all(ours == pytest.approx(published, rel=0.05) for published, ours in euros)
    assert all(ours == pytest.approx(published, abs=0.01) for published, ours in percents)
    # What the reform changes, not only the level, which comes from the survey
    for index, within in (("Gini", 0.001), ("Palma", 0.004)):
        published_today, today = pairs[f"{index} index of spending, today"]
        for reform in ("not paid back", "paid back to tenths 1 to 4", "paid back to tenths 1 to 7"):
            published, ours = pairs[f"{index} index, tax {reform}"]
            assert ours - today == pytest.approx(published - published_today, abs=within), (index, reform)


@pytest.mark.network()
def test_the_tables_of_spain_come_from_the_survey(tmp_path: Path) -> None:
    """What the tests of the pipeline read is what the script takes from the file of INE today."""
    study = runpy.run_path(str(_STUDIES / "spain_households" / "study.py"))
    try:
        study["download"](study["URL"], study["DATA"])
    except OSError as exc:
        pytest.skip(f"the survey could not be downloaded now: {exc}")
    homes = study["survey"]()
    study["write_tables"](homes, tmp_path)

    kept = sorted(study["FOLDER"].rglob("*.csv"))
    assert len(kept) == 25
    for file in kept:
        assert (tmp_path / file.relative_to(study["FOLDER"])).read_bytes() == file.read_bytes(), file.name
    # The gap between two halves of the survey, the last line of ``result.md``: what chance does
    assert study["halves"](homes) == pytest.approx(4.1, abs=0.05)
