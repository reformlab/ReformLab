# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Scenarios written to a YAML file and read back."""

from __future__ import annotations

from pathlib import Path

import pytest

from reformlab.templates import (
    CarbonTaxParameters,
    PolicyError,
    Scenario,
    YearSchedule,
    dump_scenario_template,
    load_scenario_template,
)
from reformlab.text import Text

_COMPLETE = """
name: Tax
policy_type: carbon_tax
year_schedule: {start_year: 2026, end_year: 2027}
policy: {rate_schedule: {2026: 50}}
"""


def test_a_scenario_written_then_read_is_the_same(tmp_path: Path) -> None:
    scenario = Scenario(
        name="Taxe carbone à 50 €",
        year_schedule=YearSchedule(2026, 2027),
        policy=CarbonTaxParameters(rate_schedule={2026: 50.0}, redistribution_type="lump_sum"),
        description="Deux ans",
    )
    dump_scenario_template(scenario, tmp_path / "tax.yaml")

    assert load_scenario_template(tmp_path / "tax.yaml") == scenario


def test_a_name_of_reformlab_is_given_in_both_languages(tmp_path: Path) -> None:
    path, again = tmp_path / "tax.yaml", tmp_path / "again.yaml"
    path.write_text(_COMPLETE.replace("name: Tax", "name: {en: Tax, fr: Taxe}"))

    scenario = load_scenario_template(path)
    dump_scenario_template(scenario, again)

    assert scenario.name == load_scenario_template(again).name == Text("Tax", "Taxe")
    path.write_text(_COMPLETE.replace("name: Tax", "name: {en: Tax}"))
    with pytest.raises(PolicyError, match="not given in both languages"):
        load_scenario_template(path)


@pytest.mark.parametrize("missing", ["name", "policy_type", "year_schedule", "policy"])
def test_a_missing_field_is_named(tmp_path: Path, missing: str) -> None:
    path = tmp_path / "tax.yaml"
    path.write_text("\n".join(line for line in _COMPLETE.splitlines() if not line.startswith(f"{missing}:")))

    with pytest.raises(PolicyError, match=f"'tax.yaml' — Nothing is given for {missing}") as error:
        load_scenario_template(path)

    assert error.value.invalid_fields == (missing,)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (("{start_year: 2026, end_year: 2027}", "{start_year: 2027, end_year: 2026}"), "years are not valid"),
        (("{start_year: 2026, end_year: 2027}", "{start_year: 2026}"), "years are not valid"),
        (("{2026: 50}", "{2026: high}"), "'high' is not a number"),
        (("carbon_tax", "window_tax"), "window_tax"),
        (("name: Tax", "name: [Tax"), "expected"),
    ],
)
def test_a_wrong_value_is_explained(tmp_path: Path, change: tuple[str, str], reason: str) -> None:
    path = tmp_path / "tax.yaml"
    path.write_text(_COMPLETE.replace(*change))

    with pytest.raises(PolicyError, match=reason):
        load_scenario_template(path)


def test_a_file_that_is_not_a_scenario(tmp_path: Path) -> None:
    with pytest.raises(PolicyError, match="Cannot read 'absent.yaml'"):
        load_scenario_template(tmp_path / "absent.yaml")
    (tmp_path / "list.yaml").write_text("- 1")
    with pytest.raises(PolicyError, match="does not hold names and values"):
        load_scenario_template(tmp_path / "list.yaml")
