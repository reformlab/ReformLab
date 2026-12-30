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


@pytest.fixture(scope="module")
def heating_in_france() -> dict[str, tuple[float, float]]:
    """What was observed, then what the model gives."""
    study = runpy.run_path(str(_STUDIES / "heating_france" / "study.py"))
    if not study["HOMES"].exists():
        pytest.skip("fr-households-2019 is not in the repository: see validation/heating_france/homes.py")
    return {label: (observed, ours) for label, observed, ours, _ in study["figures"]()}


def test_the_gaps_on_heating_in_france_are_the_documented_ones(
    heating_in_france: dict[str, tuple[float, float]],
) -> None:
    written = (_STUDIES / "heating_france" / "result.md").read_text(encoding="utf-8").splitlines()[-7:]
    for (label, (observed, ours)), row in zip(heating_in_france.items(), written, strict=True):
        assert row.startswith(f"| {label} | {observed:.1f} | {ours:.1f} |")


@pytest.mark.xfail(
    raises=AssertionError, strict=True, reason="Prices and aid explain one sixth of the rise of heat pumps"
)
def test_the_choices_of_2019_foretell_the_heating_systems_of_2022_2023(
    heating_in_france: dict[str, tuple[float, float]],
) -> None:
    pairs = [pair for label, pair in heating_in_france.items() if label.startswith("2022-2023")]
    assert all(ours == pytest.approx(observed, abs=4) for observed, ours in pairs)


@pytest.mark.xfail(
    raises=AssertionError, strict=True, reason="The model gives more heat pumps to high incomes: not observed"
)
def test_one_constant_gives_the_heat_pumps_of_each_income(
    heating_in_france: dict[str, tuple[float, float]],
) -> None:
    pairs = [pair for label, pair in heating_in_france.items() if label.startswith("2019, heat pump")]
    assert all(ours == pytest.approx(observed, abs=3) for observed, ours in pairs)


@pytest.mark.network()
def test_the_heating_systems_observed_in_2019_are_those_of_the_survey() -> None:
    study = runpy.run_path(str(_STUDIES / "heating_france" / "study.py"))
    try:
        study["download"](study["URL"], study["SURVEY"])
    except OSError as exc:
        pytest.skip(f"the survey could not be downloaded now: {exc}")
    for group, shares in study["observed"](study["SURVEY"]).items():
        assert shares == pytest.approx(study["IN_2019"][group]), group
