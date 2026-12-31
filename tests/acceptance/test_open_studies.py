# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Published studies whose data anyone can download, done again: see ``validation/README.md``."""

from __future__ import annotations

import io
import runpy
from pathlib import Path

import pyarrow.csv as pa_csv
import pytest
from fastapi.testclient import TestClient

_STUDIES = Path(__file__).resolve().parents[2] / "validation"


def test_the_logit_gives_the_published_choices_of_heating() -> None:
    """Every published figure to its last digit, one unit more or less when the study cut it."""
    figures = runpy.run_path(str(_STUDIES / "heating_california" / "study.py"))["figures"]()

    assert len(figures) == 8
    for label, published, ours, decimals in figures:
        assert ours == pytest.approx(published, abs=1.01 * 10**-decimals), label


def test_the_energy_voucher_of_2021_has_the_documented_gaps(api: TestClient) -> None:
    """``result.md`` holds what ReformLab gives today: 11 figures within their tolerance, 2 known errors."""
    folder = _STUDIES / "energy_voucher_2021"
    study = runpy.run_path(str(folder / "study.py"))
    figures = study["figures"]()
    row = runpy.run_path(str(_STUDIES / "report.py"))["Figure"]
    written = (folder / "result.md").read_text(encoding="utf-8").splitlines()
    assert [row(*figure).row() for figure in figures] == written[-len(figures) :]

    ours, published = study["obtained"](), study["published"]()
    out = {
        key: round(float(ours[key]), 1)
        for key, row in published.items()
        if abs(ours[key] / float(row["value"]) - 1) > study["allowed"](row)
    }
    # Known errors, explained in validation/README.md: neither the tolerances nor the model move
    assert out == {"tenth_2": 74.5, "tenth_3": 6.8}
    assert len(published) == 13

    # A user who uploads this table and asks for the scale of 2021 gets the same figures
    file = io.BytesIO()
    pa_csv.write_csv(study["homes"](), file)
    uploaded = api.post("/api/populations/upload", files={"file": ("homes.csv", file.getvalue())})
    assert uploaded.status_code == 200, uploaded.text
    policy = {
        "name": "voucher of 2021",
        "policy_type": "energy_voucher",
        "rate_schedule": {"2021": 1},
        "extra_params": {"changes": study["CHANGES"]},
    }
    run = api.post(
        "/api/runs",
        json={
            "policies": [policy],
            "population_id": uploaded.json()["id"],
            "start_year": 2021,
            "end_year": 2021,
            "compare_with": "none",
        },
    )
    assert run.status_code == 200, run.text
    effects = api.post("/api/indicators/effects", json={"run_id": run.json()["run_id"]}).json()["data"]
    assert effects["entitled"][0] / 1e3 == pytest.approx(ours["households"], rel=1e-6)
    assert effects["spending"][0] / 1e6 == pytest.approx(ours["spending"], rel=1e-6)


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


@pytest.fixture(scope="module")
def electric_cars_in_france() -> tuple[dict[str, dict[str, float]], dict[str, float]]:
    """What is published, then what the decision on cars gives. ``result.md`` holds the same."""
    folder = _STUDIES / "electric_cars_2022"
    study = runpy.run_path(str(folder / "study.py"))
    figures = study["figures"]()
    written = (folder / "result.md").read_text(encoding="utf-8").splitlines()[-len(figures) :]
    for (name, published, ours, decimals), row in zip(figures, written, strict=True):
        label = study["PUBLISHED"][name]["label"]
        assert row.startswith(f"| {label} | {published:.{decimals}f} | {ours:.{decimals}f} |")
    return study["PUBLISHED"], {name: ours for name, _, ours, _ in figures}


@pytest.mark.parametrize("name", ["without_the_bonus", "mean_bonus"])
def test_the_bonus_of_2022_for_electric_cars_is_within_its_tolerance(
    name: str, electric_cars_in_france: tuple[dict[str, dict[str, float]], dict[str, float]]
) -> None:
    """Weak checks: see validation/README.md for what each one cannot say."""
    published, ours = electric_cars_in_france
    assert ours[name] == pytest.approx(published[name]["value"], abs=published[name]["tolerance"])


def test_the_model_gives_too_few_electric_cars_to_low_incomes(
    electric_cars_in_france: tuple[dict[str, dict[str, float]], dict[str, float]],
) -> None:
    """A known gap, without a tolerance: it is written in validation/README.md and must not grow unseen."""
    published, ours = electric_cars_in_france
    assert ours["under_the_median"] - published["under_the_median"]["value"] == pytest.approx(-2.2, abs=0.3)


def test_the_range_holds_the_case_where_low_incomes_buy_as_published() -> None:
    """23.2 % of the aided cars of 2024 under the median, for as many electric cars as in the central case."""
    study = runpy.run_path(str(_STUDIES / "electric_cars_2022" / "study.py"))
    decision = study["decision_on_cars"]()
    given = next(variant["set"] for variant in decision.variants if variant["name"] == "low_incomes_buy_more")
    cars = next(value["value"] for value in decision.values if value["name"] == "new_electric_cars_2022")
    assert sum(given["new_electric_cars_2022"]) == pytest.approx(sum(cars), abs=5)
    published = study["PUBLISHED"]["under_the_median"]["value"]
    assert study["under_the_median"](given) == pytest.approx(published, abs=0.05)


def test_the_aid_for_heating_works_of_2024_has_the_gaps_that_are_written() -> None:
    """Two checks pass. Three fail and are known: a gap that moves must be seen, and written again."""
    folder = _STUDIES / "heating_aid_2024"
    study = runpy.run_path(str(folder / "study.py"))
    ours = study["obtained"]()
    figure = runpy.run_path(str(_STUDIES / "report.py"))["Figure"]
    lines = [figure(*line).row() for line in study["figures"](ours)]
    assert lines == (folder / "result.md").read_text(encoding="utf-8").splitlines()[-len(lines) :]

    assert {name: round(gap, 1) for name, gap in study["missed"](ours).items()} == {
        "heat_pumps_a_year": 2.3,
        "files_by_tenth": 1.7,
        "aid_by_tenth, tenth 6": 1.0,
        "aid_by_tenth, tenth 10": 4.8,
    }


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
