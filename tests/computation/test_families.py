# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""From one row per family to the persons OpenFisca reads, on families written by hand.

The amounts are those of the instruction DSS/SD2B/2019/65 of 25 March 2019, in force from 1 April 2019.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from reformlab.computation.families import as_openfisca_reads_it
from reformlab.computation.openfisca_api_adapter import _simulation
from reformlab.computation.openfisca_corrections import corrected
from reformlab.population.table import PopulationError, check_table
from tests.families import families

COUPLE = {"born": ("2010-05", "2013-02"), "income_2017": 30_000.0}
CASES: dict[str, dict[str, Any]] = {
    "married couple": COUPLE,
    "unmarried couple": COUPLE | {"family_type": "unmarried couple"},
    "lone parent": COUPLE | {"family_type": "one parent"},
    "second child of 14 in March": {"born": ("2003-01", "2005-03")},
    "twins born in June": {"born": ("2019-06", "2019-06")},
    "child of 20 in June": {"born": ("1999-06", "2010-05", "2013-02")},
    "child at full time": {"born": ("2001-05", "2010-05", "2013-02"), "jobs": (2,)},
    "apprentice": {"born": ("2001-05", "2010-05", "2013-02"), "jobs": (1,)},
}
PARENTS_OF_TWO_AGES = COUPLE | {"age_1": 30, "age_2": 45}
ROW = {name: row for row, name in enumerate(CASES)}


def test_each_family_becomes_its_parents_then_its_children() -> None:
    table = families(*CASES.values())
    check_table(table)

    persons = as_openfisca_reads_it(table, 2019).tables["individu"].to_pylist()
    of = {name: [person for person in persons if person["famille_id"] == row] for name, row in ROW.items()}

    def told(name: str, column: str) -> list[Any]:
        return [person[column] for person in of[name]]

    assert [len(members) for members in of.values()] == [4, 4, 3, 4, 4, 5, 5, 5]
    assert told("married couple", "famille_role") == ["parents", "parents", "enfants", "enfants"]
    assert told("married couple", "menage_role") == ["personne_de_reference", "conjoint"] + ["enfants"] * 2
    assert [str(day) for day in told("married couple", "date_naissance")] == [
        "1977-07-01", "1977-07-01", "2010-05-15", "2013-02-15",
    ]  # fmt: skip
    # Only a job that is paid too much takes the right away
    assert told("child at full time", "autonomie_financiere") == [False, False, True, False, False]
    assert not any(told("apprentice", "autonomie_financiere"))
    for name, wages in (
        ("married couple", [18_000, 12_000, 0, 0]),
        ("unmarried couple", [18_000, 12_000, 0, 0]),
        ("lone parent", [30_000, 0, 0]),
    ):
        assert told(name, "salaire_imposable:2017") == pytest.approx(wages)
    # One declaration for a married couple; two for the others, with the children on that of parent 1
    declaration, other = ROW["unmarried couple"], ROW["unmarried couple"] + len(CASES)
    assert told("married couple", "foyer_fiscal_id") == [ROW["married couple"]] * 4
    assert told("unmarried couple", "foyer_fiscal_id") == [declaration, other, declaration, declaration]
    assert told("unmarried couple", "foyer_fiscal_role") == ["declarants"] * 2 + ["personnes_a_charge"] * 2


@pytest.fixture(scope="module")
def simulation() -> Any:
    from openfisca_france import FranceTaxBenefitSystem

    persons = as_openfisca_reads_it(families(*CASES.values(), PARENTS_OF_TWO_AGES), 2019)
    return _simulation(persons, corrected(FranceTaxBenefitSystem()), "2019")


@pytest.fixture(scope="module")
def of_month(simulation: Any) -> Any:
    """The value that OpenFisca gives to each family, for a month of 2019."""

    def value(variable: str, case: str, month: int) -> float:
        return float(simulation.calculate(variable, f"2019-{month:02d}")[ROW[case]])

    return value


@pytest.mark.integration
def test_the_law_reads_the_income_of_both_parents_married_or_not(of_month: Any) -> None:
    # 30,000 euros of wages in 2017, minus the 10 % that the law takes off
    for name in ("married couple", "unmarried couple", "lone parent"):
        assert of_month("prestations_familiales_base_ressources", name, 12) == pytest.approx(27_000)
        assert of_month("af", name, 12) == pytest.approx(132.21)
        assert of_month("en_couple", name, 12) == (name != "lone parent")
    for name in ("married couple", "unmarried couple"):  # both earned 4,900 euros or more
        assert of_month("biactivite", name, 12)


@pytest.mark.integration
def test_a_child_counts_from_the_month_after_the_birth_to_the_month_before_20_years(of_month: Any) -> None:
    dependents = {
        name: [round(of_month("af_nbenf", name, month)) for month in (5, 6, 7)]
        for name in ("twins born in June", "child of 20 in June")
    }
    assert dependents == {"twins born in June": [0, 0, 2], "child of 20 in June": [3, 2, 2]}
    assert [of_month("af", "twins born in June", month) for month in (6, 7)] == pytest.approx([0, 132.21])
    # 14 years in March: more from April on, for a child who is not the first one
    # OpenFisca does not round this part to the cent
    assert [of_month("af", "second child of 14 in March", month) for month in (4, 12)] == pytest.approx(
        [132.21 + 66.11] * 2, abs=0.005
    )
    assert of_month("af_majoration", "second child of 14 in March", 3) == 0
    # Three children, with more for the one of 19, then two and the flat amount for the one of 20 who left
    assert [of_month("af", "child of 20 in June", month) for month in (5, 6)] == pytest.approx(
        [301.61 + 66.11, 132.21 + 83.60], abs=0.005
    )


@pytest.mark.integration
def test_a_child_at_full_time_gives_no_right_and_an_apprentice_does(of_month: Any) -> None:
    # Two children of 6 and 9, without and with the one of 18 and the more that it gives from 14 years on
    assert of_month("af_nbenf", "child at full time", 12) == 2
    assert of_month("af", "child at full time", 12) == pytest.approx(132.21)
    assert of_month("af_nbenf", "apprentice", 12) == 3
    assert of_month("af", "apprentice", 12) == pytest.approx(301.61 + 66.11, abs=0.005)


@pytest.mark.integration
def test_the_person_responsible_for_the_file_is_parent_1(simulation: Any) -> None:
    from openfisca_france.entities import Famille

    responsible = simulation.famille.value_from_person(
        simulation.calculate("age", "2019-12"), Famille.DEMANDEUR
    )

    assert responsible[len(CASES)] == 32  # 30 to 34 years, born in the middle of it


@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"children": 3}, "children and born_1 contradict each other"),
        ({"month_2": 13}, "born_1 and month_1 contradict each other"),
        ({"month_2": 0}, "born_1 and month_1 contradict each other"),
        ({"child_work_3": 1}, "born_1 and child_work_1 contradict each other"),
        ({"child_work_1": 3}, "child_work_1"),
        ({"age_2": 0}, "family_type and age_2 contradict each other"),
        ({"part_1": 1.2}, "family_type and part_1 contradict each other"),
        ({"family_type": "one parent", "age_2": 0, "part_1": 0.5}, "family_type and part_1 contradict"),
        ({"family_type": "couple"}, "family_type"),
    ],
)
def test_a_family_that_does_not_hold_together_is_refused(change: dict[str, Any], words: str) -> None:
    table = families(COUPLE)
    for name, value in change.items():
        table = table.set_column(table.column_names.index(name), name, [[value]])

    with pytest.raises(PopulationError) as refused:
        check_table(table)

    assert words in refused.value.what.en
    assert "1" in refused.value.why.en and refused.value.fix.fr


@pytest.mark.parametrize(
    ("change", "what", "why", "fix"),
    [
        ({"born_1": 9}, "born_1 must be a year from 1998 to 2019", "It is 9 on row 1", "not the age"),
        ({"born_1": 1994}, "born_1 must be a year from 1998 to 2019", "It is 1994", "21 before 2019"),
        ({"born_2": 2020}, "born_2 must be a year from 1998 to 2019", "It is 2020", "born after it"),
        ({"born_1": "May 2010"}, "born_1 has cells that are not numbers", "May 2010", "such as 2010 (year)"),
        ({"income": -1.0}, "income must be 0 or more", "It is -1 on row 1", "Correct these cells"),
    ],
)
def test_a_value_without_meaning_is_refused(change: dict[str, Any], what: str, why: str, fix: str) -> None:
    table = families(COUPLE)
    for name, value in change.items():
        table = table.set_column(table.column_names.index(name), name, [[value]])

    with pytest.raises(PopulationError) as refused:
        check_table(table)

    assert what in refused.value.what.en
    assert why in refused.value.why.en
    assert fix in refused.value.fix.en
    assert "1234.5" not in refused.value.fix.fr


def test_the_income_of_a_year_not_in_the_table_is_not_invented() -> None:
    with pytest.raises(KeyError, match="income_2018"):
        as_openfisca_reads_it(families(COUPLE), 2020)


def test_persons_keep_the_income_of_their_family() -> None:
    table = families(*CASES.values())
    wages = np.asarray(as_openfisca_reads_it(table, 2019).tables["individu"]["salaire_imposable:2017"])

    assert wages.sum() == pytest.approx(np.asarray(table["income_2017"]).sum())
