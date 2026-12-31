# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Example families: what is refused, then the real law (``-m integration``).

``validation/example_families/published.csv`` is the judge: 239 published figures and their tolerances. The
gaps are those of ``result.md``: if one moves, the page is corrected, not the test alone.
"""

from __future__ import annotations

import runpy
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from openfisca_france import FranceTaxBenefitSystem

from reformlab.computation.example_families import (
    Adult,
    Family,
    amounts,
    check_families,
    compare,
    lasting,
    points_of,
    with_value,
)
from reformlab.templates.benefits import LINES, MONTH, benefit_parameters, monthly_minimum_wage, new_values
from reformlab.templates.exceptions import PolicyError
from reformlab.text import Refusal

_STUDIES = Path(__file__).resolve().parents[2] / "validation"
_SMIC = monthly_minimum_wage()


def _one(
    wages: tuple[float, ...] = (0,), children: tuple[int, ...] = (), rent: float = 700, zone: int = 2
) -> Family:
    """A family of tenants, with wages in times the minimum wage."""
    return Family(tuple(Adult(wage=wage * _SMIC) for wage in wages), children, "tenant", rent, zone)


def _lodged(*wages: float, children: tuple[int, ...] = ()) -> Family:
    return Family(tuple(Adult(wage=wage * _SMIC) for wage in wages), children, "lodged")


def _aged(*adults: Adult) -> Family:
    return Family(adults, home="lodged")


@pytest.mark.parametrize(
    ("families", "message"),
    [
        ([], "Describe 1 to 4 families"),
        ([Family()] * 5, "Describe 1 to 4 families"),
        ([Family(()), Family()], "Give one or two adults"),
        (
            [Family(), Family(children=(8, 22))],
            "Family 2 cannot be computed — At 22, a person is not a child",
        ),
        ([Family(children=(-1,))], "Give up to 10 ages from 0 to 19"),
        ([Family((Adult(age=12),))], "Give an age from 18 to 110"),
        ([Family((Adult(wage=float("nan")),))], "The income of an adult is negative"),
        ([Family((Adult(wage=20_000, pension=6_000),))], "above 25,000 EUR a month"),
        ([Family(rent=-1)], "Give 0 to 5,000 EUR a month"),
        ([Family(home="owner", rent=500)], "Remove the rent, or choose tenant"),
        ([Family(zone=4)], "Choose zone 1, 2 or 3"),
    ],
)
def test_a_family_that_cannot_be_computed_is_refused_with_a_reason(
    families: list[Family], message: str
) -> None:
    with pytest.raises(Refusal) as refused:
        check_families(families)
    assert message in str(refused.value)
    assert all(text.en and text.fr for text in (refused.value.what, refused.value.why, refused.value.fix))


def test_only_the_wage_the_rent_or_the_number_of_children_varies() -> None:
    family = _one((1, 0), (4, 15))

    assert [with_value(family, "children", value).children for value in points_of("children")] == [
        (), (4,), (4, 15), (4, 15, 10), (4, 15, 10, 10), (4, 15, 10, 10, 10),
    ]  # fmt: skip
    assert with_value(family, "wage", 2000).adults == (Adult(wage=2000), family.adults[1])
    assert with_value(family, "rent", 325) == Family(family.adults, family.children, "tenant", 325)
    assert (points_of("wage")[20], points_of("wage")[-1]) == pytest.approx((_SMIC, 3 * _SMIC))
    assert len(points_of("wage")) == 61
    with pytest.raises(Refusal, match="A family is not a tenant"):
        with_value(_lodged(1), "rent", 300)


def test_what_can_be_changed_has_its_value_its_text_and_both_languages() -> None:
    offered = benefit_parameters()

    assert len(offered) == 116
    assert "wage" not in " ".join(offered), "the minimum wage is not a benefit"
    assert (offered["rsa_base"].in_force, offered["first_rate"].in_force) == (651.69, 0.11)
    assert offered["housing_rent_zone_2_alone"].in_force == 293.68, "the scale of October, not of January"
    for name, one in offered.items():
        assert one.lowest <= one.in_force <= one.highest, name
        assert one.source and one.label.en != one.label.fr, name
    with pytest.raises(PolicyError, match="'rsa' cannot be changed — Only the amounts compared"):
        compare(None, [Family()], {"rsa": 700})


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        # OpenFisca would pay the full amount and a quarter of it
        ({"allowances_1st_ceiling": 120_000}, "Two limits are in the wrong order"),
        # and here, divide by zero
        ({"bonus_individual_from": 138}, "Two limits are in the wrong order"),
        ({"housing_rent_no_aid_zone_2": 2}, "Two limits are in the wrong order"),
        ({"housing_rent_middle_from": 0.9}, "Two limits are in the wrong order"),
        ({"housing_rent_zone_2_alone": 0}, "0 is out of bounds"),
    ],
)
def test_a_value_that_would_give_a_false_amount_is_refused(changes: dict[str, float], message: str) -> None:
    with pytest.raises(PolicyError, match=message):
        compare(None, [Family()], changes)
    assert new_values({"allowances_1st_ceiling": 120_000, "allowances_2nd_ceiling": 130_000})


# With the real law


@pytest.fixture(scope="module")
def france() -> Any:
    return FranceTaxBenefitSystem()


@pytest.fixture(scope="module")
def today(france: Any) -> Any:
    return lasting(france, MONTH, {})


@pytest.mark.integration
def test_the_published_figures_are_found_again_with_the_documented_gaps(france: Any) -> None:
    study = runpy.run_path(str(_STUDIES / "example_families" / "study.py"))
    row = runpy.run_path(str(_STUDIES / "report.py"))["Figure"]
    figures = study["figures"](france)
    written = (_STUDIES / "example_families" / "result.md").read_text(encoding="utf-8").splitlines()
    assert [row(*figure).row() for figure in figures] == written[-len(figures) :]

    lines = study["published"]()
    assert len(lines) == len(figures) == 239
    out = {
        (line["case"], line["month"], line["benefit"], line["measure"]): round(ours, 2)
        for line, (_, _, ours, *_) in zip(lines, figures, strict=True)
        if not study["within"](line, ours)
    }
    # Explained in validation/README.md: a misprint of the DREES, and what the RSA takes off
    assert out == {
        ("couple", "2025-01", "activity_bonus", "stops_at"): 200.0,
        ("alone, 2 children", "2026-06", "rsa", "month"): 611.31,
    }


@pytest.mark.integration
def test_the_lines_add_up_and_the_same_values_change_nothing(france: Any) -> None:
    families = [_one((1, 0), (4, 8)), _one((0.4,)), _one((2, 1), (1, 12, 16)), _aged(Adult(70, 0, 1200))]
    same = {name: one.in_force for name, one in benefit_parameters().items()}
    described, curve = compare(france, families, same, "wage")

    assert curve is not None
    for table in (described, curve):
        columns = {name: np.array(table[name], dtype=float) for name in table.column_names}
        lines = [
            name
            for name in columns
            if f"{name}_after" in columns and name not in ("disposable_income", "kept")
        ]
        assert len(lines) == 13
        signs = [-1 if name == "income_tax" else 1 for name in lines]
        total = sum(sign * columns[name] for sign, name in zip(signs, lines, strict=True))
        assert total == pytest.approx(columns["disposable_income"])
        for name in (*lines, "disposable_income"):
            assert columns[f"{name}_after"] == pytest.approx(columns[name], abs=1e-6), name

    # Each family passes by its own wage: its figures are those of the curve
    first = np.array(curve["family"]) == 1
    at_minimum_wage = np.array(curve["disposable_income"])[first][20]
    assert at_minimum_wage == pytest.approx(described["disposable_income"][0].as_py())
    kept, wage = np.array(curve["kept"], dtype=float)[first], np.array(curve["net_wages"])[first]
    income = np.array(curve["disposable_income"])[first]
    assert np.sum((kept * np.diff(wage, append=np.nan))[:-1]) == pytest.approx(income[-1] - income[0])
    assert np.isnan(kept[-1])


@pytest.mark.integration
def test_months_before_do_not_change_the_figures(today: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The housing aid and the RSA read each other, and a pension reads the tax of two years before."""
    families = [
        *(_one((wage / 40,)) for wage in range(12, 20)),
        *(_one((wage / 40, 0), (12,)) for wage in range(24, 30)),
        *(Family((Adult(70, 0, pension),), rent=500) for pension in range(1200, 2600, 100)),
    ]
    usual = amounts(today, families, MONTH)
    monkeypatch.setattr("reformlab.computation.example_families._MONTHS_BEFORE", 10)
    monkeypatch.setattr("reformlab.computation.example_families._YEARS_BEFORE", 8)
    longer = amounts(today, families, MONTH)

    for name, values in usual.items():
        assert values == pytest.approx(longer[name], abs=0.01), name
    # The income drops when the RSA stops: from then on, the wage counts for the housing aid
    aid = usual["housing_aid"][:8]
    assert max(aid[usual["rsa"][:8] == 0]) < min(aid[usual["rsa"][:8] > 0])


#: Families among which each number that can be changed changes a figure.
_ALL_KINDS = [
    *(_one(wages, (), 700, zone) for zone in (1, 2, 3) for wages in ((0,), (0, 0))),
    *(_one((0,), children, 700, zone) for zone in (1, 2, 3) for children in ((5,), (5, 6))),
    *(
        _one((0,), (), rent, zone)
        for zone, rent in ((1, 1200), (1, 1320), (2, 800), (2, 890), (3, 750), (3, 840))
    ),
    *(_one((0.6,), (), rent) for rent in (100, 160, 250)),
    *(_one((wage,), (5,) * size, 900) for size, wage in enumerate((0.8, 1.2, 1.4, 1.8, 2, 2.2, 2.4, 2.6))),
    *(_one((wage, 0), (), 900) for wage in (0.8, 0.95)),
    *(_one((wage,)) for wage in (0.89, 0.9, 1.4, 1.5, 1.9, 2.6, 5, 9, 11.5)),
    *(_lodged(*wages) for wages in ((0,), (0.38,), (0.5,), (0.8,), (1,), (0, 0), (0.8, 0))),
    *(_lodged(*wages, children=(5,)) for wages in ((0, 0), (0.8, 0), (4, 1), (4,))),
    *(_lodged(wage, children=children) for wage in (0, 0.6) for children in ((1,), (1, 2))),
    *(_lodged(*wages, children=(5, 8, 11)) for wages in ((0, 0), (1.5, 0), (1.9, 0), (2.3, 1))),
    *(_lodged(*wages, children=(1,)) for wages in ((1.6, 0), (2, 0), (2.4, 0), (1.4, 1), (1.85, 1))),
    *(_lodged(wage, 0, children=(5, 7)) for wage in (4.1, 4.3, 5.6, 5.9, 8)),
    *(_lodged(wage, 0, children=(5, 7, 9, 11, 12, 13)) for wage in (6, 7.5)),
    *(_lodged(wage, 0, children=(13, 15, 17)) for wage in (1.6, 1.8, 2.5, 2.7)),
    *(_lodged(wage, 0, children=(7,)) for wage in (1.6, 1.75)),
    *(
        _aged(*adults)
        for adults in ((Adult(66),), (Adult(66), Adult(67)), (Adult(64),), (Adult(66), Adult(40)))
    ),
    _aged(Adult(disabled=True)),
    _lodged(1.6, 1.3),
]


@pytest.mark.integration
@pytest.mark.parametrize("line", [name for name in LINES if not name.startswith("net_")])
def test_every_number_offered_changes_a_figure(france: Any, today: Any, line: str) -> None:
    """OpenFisca does not read all its amounts: one that changes nothing would be a button without effect."""
    before = amounts(today, _ALL_KINDS, MONTH)
    idle = []
    for name, one in benefit_parameters().items():
        if one.group != LINES[line].label:
            continue
        # Down, because the old-age minimum income is the lowest of an amount and a ceiling. Then up, because
        # few families are just above the smallest payment
        for value in (one.in_force * 0.7 or 30, one.in_force * 2):
            after = amounts(lasting(france, MONTH, {one.path: value}), _ALL_KINDS, MONTH)
            if np.abs(after[line] - before[line]).max() > 0.02:
                break
        else:
            idle.append(name)
    assert idle == []
