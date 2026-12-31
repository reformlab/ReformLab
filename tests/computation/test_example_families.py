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
import pyarrow as pa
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
from reformlab.computation.example_family_notes import not_compared, ranges_of_disability_aid, remarks
from reformlab.computation.openfisca_corrections import corrected
from reformlab.templates.benefits import LINES, MONTH, benefit_parameters, monthly_minimum_wage, new_values
from reformlab.templates.exceptions import PolicyError
from reformlab.text import Refusal, Text

_STUDIES = Path(__file__).resolve().parents[2] / "validation"
_SMIC = monthly_minimum_wage()


def _one(
    wages: tuple[float, ...] = (0,), children: tuple[int, ...] = (), rent: float = 700, zone: int = 2
) -> Family:
    """A family of tenants, with wages in times the minimum wage."""
    return Family(tuple(Adult(wage=wage * _SMIC) for wage in wages), children, "tenant", rent, zone)


def _lodged(*wages: float, children: tuple[int, ...] = ()) -> Family:
    return Family(tuple(Adult(wage=wage * _SMIC) for wage in wages), children, "lodged")


_TENANT = Family(rent=500)


def _aged(*adults: Adult) -> Family:
    return Family(adults, home="lodged")


@pytest.mark.parametrize(
    ("families", "message"),
    [
        ([], "Describe 1 to 4 families"),
        ([_TENANT] * 5, "Describe 1 to 4 families"),
        ([Family(()), _TENANT], "Give one or two adults"),
        (
            [_TENANT, Family(children=(8, 22))],
            "Family 2 cannot be computed — At 22, a person is not a child",
        ),
        ([Family()], "Give the rent, or choose a free home"),
        ([Family(children=(-1,))], "Give up to 10 ages from 0 to 19"),
        ([Family((Adult(age=12),))], "Give an age from 18 to 110"),
        ([Family((Adult(wage=float("nan")),))], "The income of an adult is negative"),
        ([Family((Adult(wage=20_000, pension=6_000),))], "above 25,000 EUR a month"),
        ([Family(rent=-1)], "Give 0 to 5,000 EUR a month"),
        ([Family(home="owner", rent=500)], "Remove the rent, or choose tenant"),
        ([Family(rent=500, zone=4)], "Choose zone 1, 2 or 3"),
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


def test_only_the_kinds_of_family_compared_with_a_published_figure_are_verified() -> None:
    study = runpy.run_path(str(_STUDIES / "example_families" / "study.py"))
    for line in study["published"]():
        # Those of the year 2026 that nobody published are by hand from the law, or a reform
        if line["change"] or "by hand" in line["source"] or line["benefit"] not in LINES:
            continue
        family = study["_family"](line, float(line["wage"] or 0) * _SMIC)
        assert line["benefit"] not in not_compared(family).lines, line

    def of(family: Family) -> tuple[list[str], list[str]]:
        found = not_compared(family)
        return found.lines, [why.en for why in found.because]

    assert of(_one((1, 0), (4, 8))) == ([], [])
    everything = [name for name in LINES if name != "net_wages"]
    assert of(_one((1, 0.5))) == (everything, ["two wages"])
    lines, why = of(Family((Adult(70, 0, 1200),), rent=500))
    assert why == ["a pension"] and lines == [name for name in everything if name != "old_age_minimum"]
    assert of(Family((_disabled(),), rent=700)) == (["activity_bonus", "income_tax"], ["a disability"])
    assert of(Family((_disabled(),), (5, 8, 11), rent=700))[0] == everything
    assert of(Family((_disabled(70),), rent=700))[0] == everything
    assert of(_one((1,), rent=900)) == (
        ["housing_aid"],
        ["a rent under 400 or above 700, or another zone than 2"],
    )
    assert of(_one(children=(1, 1))) == (
        ["young_child", "rsa", "activity_bonus"], ["a child under 3", "twins under 3"],
    )  # fmt: skip
    assert of(_one((1.5,))) == (["net_wages"], ["a wage above the minimum wage"])
    assert of(_one((2,))) == (
        ["net_wages", "income_tax"],
        ["a wage above the minimum wage", "a wage above 3,400 EUR"],
    )


def test_what_looks_like_a_mistake_is_said() -> None:
    a_year = remarks([_TENANT, Family((Adult(wage=22_400),), rent=500)], {})
    assert [text.en for text in a_year] == [
        "Family 2: is 22,400 EUR the income of a month? If it is the one of a year, divide it by twelve"
    ]
    assert "22\xa0400 €, est-ce le revenu d'un mois ?" in a_year[0].fr
    young = Adult(22)
    assert "the RSA starts at 25" in remarks([Family((young,), rent=400)], {})[0].en
    assert remarks([Family((young,), (1,), rent=400), Family((young, Adult(26)), rent=400)], {}) == []

    alone, both = (
        {"old_age_amount_one": 13_000},
        {"old_age_amount_one": 13_000, "old_age_ceiling_one": 13_000},
    )
    assert "To raise it, change both" in remarks([], alone)[0].en
    assert remarks([], both) == remarks([], {"old_age_amount_one": 12_000}) == []


def test_the_range_of_the_disability_aid_is_said_with_its_reason() -> None:
    def said(described: dict[str, list[float]], curve: dict[str, list[float]] | None = None) -> list[Text]:
        ranks = {"family": [1, 2]}
        along = pa.table({"family": [1, 1, 2, 2], **curve}) if curve else None
        return list(ranges_of_disability_aid(pa.table(ranks | described), along))

    before = {"disability_aid": [1041.59, 435.07], "disability_aid_lowest": [1041.59, 327.07]}
    (text,) = said(before)
    assert text.en.startswith(
        "Family 2: the disability allowance is 327.07 to 435.07 EUR a month. The disposable income"
    )
    assert text.fr.startswith("Famille 2 : l'AAH est de 327,07 à 435,07 € par mois. Le revenu disponible")
    after = {"disability_aid_after": [1041.59, 535.07], "disability_aid_lowest_after": [1041.59, 427.07]}
    assert "327.07 to 435.07, then after the change 427.07 to 535.07 EUR" in said(before | after)[0].en
    same = {f"{name}_after": values for name, values in before.items()}
    assert "after the change" not in said(before | same)[0].en

    # A pension without a wage has no range, but its curve by wage does
    curve = {
        "disability_aid": [1041.59, 900, 441.59, 435.07],
        "disability_aid_lowest": [1041.59, 900, 441.59, 327.07],
    }
    alone = {"disability_aid": [1041.59, 441.59], "disability_aid_lowest": [1041.59, 441.59]}
    assert said(alone) == []
    (text,) = said(alone, curve)
    assert text.en.startswith(
        "Family 2: the disability allowance can be up to 108.00 EUR a month lower along the curve. The"
    )
    assert "peut être plus basse de 108,00 € par mois au plus le long de la courbe" in text.fr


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
        compare(None, [_TENANT], {"rsa": 700})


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
        compare(None, [_TENANT], changes)
    assert new_values({"allowances_1st_ceiling": 120_000, "allowances_2nd_ceiling": 130_000})


# With the real law


@pytest.fixture(scope="module")
def france() -> Any:
    return corrected(FranceTaxBenefitSystem())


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
        lines = [name for name in columns if f"{name}_after" in columns and name in LINES]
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


def _disabled(age: int = 40, pension: float = 0) -> Adult:
    return Adult(age, 0, pension, disabled=True)


def _lodged_and_disabled(wage: float, pension: float = 0, *children: int) -> Family:
    return Family((Adult(62, wage, pension, disabled=True),), children, "lodged")


_OLDER = (4, 6, 16)
#: Two rights that the law does not add in full, or an exception to a rule: by hand, from the text of law in
#: force in November 2026. The AAH is 1,041.59 a month, the Aspa 1,043.59 for one and 1,620.18 for two.
_BY_LAW: dict[str, tuple[Family, dict[str, float]]] = {
    # Social security code, L. 821-1: the AAH is added to a pension or the Aspa up to its own amount
    "Aspa and AAH": (_aged(_disabled(70)), {"old_age_minimum": 1043.59, "disability_aid": 0}),
    "Aspa and AAH, from 64": (_aged(_disabled(64)), {"old_age_minimum": 1043.59, "disability_aid": 0}),
    "AAH before 64": (_aged(_disabled(63)), {"old_age_minimum": 0, "disability_aid": 1041.59}),
    "pension, Aspa and AAH": (
        _aged(_disabled(70, 600)),
        {"net_pensions": 600, "old_age_minimum": 443.59, "disability_aid": 0},
    ),
    "pension and AAH": (_aged(_disabled(62, 600)), {"old_age_minimum": 0, "disability_aid": 441.59}),
    # the income of the partner does not count
    "pension and AAH, partner with a wage": (
        _aged(_disabled(62, 500), Adult(50, 3000)), {"old_age_minimum": 0, "disability_aid": 541.59},
    ),
    # Its ceiling, 1,041.59 and half as much for a child, less the wage that is taxed. That is 82.009 % of the
    # gross wage, less 10 % and at least 509 a year (R. 532-3), less 80 % of it up to 30 % of the minimum wage
    # and 40 % above (D. 821-9)
    "AAH and 500": (_lodged_and_disabled(500), {"disability_aid": 968.06}),
    "AAH and 900": (_lodged_and_disabled(900), {"disability_aid": 867.07}),
    "AAH and 1,500": (_lodged_and_disabled(1500), {"disability_aid": 601.36}),
    "AAH and 2,350": (_lodged_and_disabled(2350), {"disability_aid": 224.94}),
    "AAH and 2,600": (_lodged_and_disabled(2600), {"disability_aid": 114.23}),
    "AAH, 1,500 and a child": (_lodged_and_disabled(1500, 0, 8), {"disability_aid": 1041.59}),
    "AAH, 2,350 and a child": (_lodged_and_disabled(2350, 0, 8), {"disability_aid": 745.74}),
    "AAH, 2,600 and a child": (_lodged_and_disabled(2600, 0, 8), {"disability_aid": 635.03}),
    "AAH, 3,500 and a child": (_lodged_and_disabled(3500, 0, 8), {"disability_aid": 236.46}),
    # With a pension, less 10 % and at least 454 a year, then 20 % (R. 821-4). Not certain for a retirement
    # pension: the lowest amount counts these 20 %
    "AAH, 500 and a pension": (
        _lodged_and_disabled(500, 600), {"disability_aid": 441.59, "disability_aid_lowest": 428.06},
    ),
    "AAH, 900 and a pension": (
        _lodged_and_disabled(900, 600), {"disability_aid": 435.07, "disability_aid_lowest": 327.07},
    ),
    "AAH, 1,500 and a pension": (
        _lodged_and_disabled(1500, 600), {"disability_aid": 169.36, "disability_aid_lowest": 61.36},
    ),
    "AAH, 2,600, a pension and a child": (
        _lodged_and_disabled(2600, 600, 8), {"disability_aid": 203.03, "disability_aid_lowest": 95.03},
    ),
    # D. 815-1: a couple that receives the Aspa for two receives half of it each, 810.09
    "Aspa for two and AAH": (
        _aged(_disabled(68), Adult(70)), {"old_age_minimum": 1620.18, "disability_aid": 231.50},
    ),
    "Aspa and AAH for one of two": (
        _aged(_disabled(68), Adult(50)), {"old_age_minimum": 1043.59, "disability_aid": 0, "rsa": 0},
    ),
    # L. 815-9: the Aspa fills up to 1,620.18 with the AAH of the younger one
    "Aspa for one, AAH for both": (
        _aged(_disabled(68), _disabled(50)), {"old_age_minimum": 578.59, "disability_aid": 1504.59},
    ),
    "pension and Aspa": (_aged(Adult(70, 0, 600)), {"old_age_minimum": 443.59}),
    # Family code, R. 262-6: the RSA of a couple, 977.54, is below the AAH of one of them
    "RSA and AAH": (_aged(_disabled(), Adult()), {"rsa": 0, "disability_aid": 1041.59}),
    # Social security code, L. 522-1 and L. 532-1: every child has to be 3 or more
    "young child and supplement": (
        _lodged(1, 0, children=(1, *_OLDER)), {"young_child": 198.16, "family_supplement": 0},
    ),
    "supplement from 3": (
        _lodged(1, 0, children=(3, *_OLDER)), {"young_child": 0, "family_supplement": 297.26},
    ),
    # L. 531-3: children born together receive one allowance each. The RSA of four, 651.69 x 2.1, less 16.5 %
    # of the RSA of three for a free home, 153.01 of family allowances and 398.31 of these two
    "twins of 1": (_lodged(0, 0, children=(1, 1)), {"young_child": 396.32, "rsa": 623.68}),
    "children of 1 and 2": (_lodged(0, 0, children=(1, 2)), {"young_child": 198.16}),
    # The months at each end of a right: everyone was born on 1 January, and the month is November
    "child of 0": (_lodged(0, 0, children=(0,)), {"young_child": 198.16}),
    "child of 2": (_lodged(0, 0, children=(2,)), {"young_child": 198.16, "school_start": 0}),
    "child of 3": (_lodged(0, 0, children=(3,)), {"young_child": 0, "school_start": 0}),
    "children of 10 and 19": (_lodged(0, 0, children=(10, 19)), {"family_allowances": 152.25}),
    # L. 521-3: of two children, only the older gives no increase from 14 on, 16 % of 478.16, less CRDS
    "twins of 15": (_lodged(0, 0, children=(15, 15)), {"family_allowances": 228.37}),
    "children of 13 and 15": (_lodged(0, 0, children=(13, 15)), {"family_allowances": 152.25}),
    # R. 543-2: by the age reached in the year. 89.72 %, 94.67 % and 97.95 % of 478.16, less CRDS, by twelve
    "child of 5": (_lodged(0, 0, children=(5,)), {"school_start": 0}),
    "child of 6": (_lodged(0, 0, children=(6,)), {"school_start": 35.57}),
    "child of 11": (_lodged(0, 0, children=(11,)), {"school_start": 37.53}),
    "child of 15": (_lodged(0, 0, children=(15,)), {"school_start": 38.83}),
    # Housing code, D. 823-16: the aid does not fall with the rent if one of the two receives the AAH
    "rent of 700 and AAH": (Family((_disabled(),), rent=700), {"housing_aid": 308}),
    "rent of 900 and AAH": (Family((_disabled(),), rent=900), {"housing_aid": 308}),
    "rent of 1,000 and AAH": (Family((_disabled(),), rent=1000), {"housing_aid": 308}),
    "rent of 700, two adults": (Family((Adult(), _disabled()), rent=700), {"housing_aid": 373}),
    "rent of 1,100 and AAH of the partner": (
        Family((Adult(), _disabled()), rent=1100), {"housing_aid": 373},
    ),
    "rent of 1,000 without AAH": (Family(rent=1000), {"housing_aid": 0}),
    "rent of 1,000, the wage ends the AAH": (
        Family((Adult(wage=3000, disabled=True),), rent=1000), {"housing_aid": 0, "disability_aid": 0},
    ),
}  # fmt: skip


@pytest.mark.integration
def test_rights_that_cannot_be_added_in_full_follow_the_law(france: Any, today: Any) -> None:
    results = amounts(today, [family for family, _ in _BY_LAW.values()], MONTH)
    found = {
        case: {line: round(float(results[line][rank]), 2) for line in lines}
        for rank, (case, (_, lines)) in enumerate(_BY_LAW.items())
    }
    assert found == {case: pytest.approx(lines, abs=0.02) for case, (_, lines) in _BY_LAW.items()}

    # A reform that takes the young child allowance away does not give the supplement instead
    lower = {"young_child_partial_ceiling": 5000, "young_child_full_ceiling": 5000, "disability_amount": 700}
    families = [_BY_LAW[case][0] for case in ("young child and supplement", "RSA and AAH")]
    after = amounts(lasting(france, MONTH, new_values(lower)), families, MONTH)
    assert (after["young_child"][0], after["family_supplement"][0]) == (0, 0)
    # The AAH counts in full in the RSA: 651.69 x 1.5, less 700 and 16 % of it for a free home
    assert after["rsa"][1] == pytest.approx(651.69 * 1.5 * 0.84 - 700, abs=0.02)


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
