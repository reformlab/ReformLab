# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""``fr-families-2019``: from the census to the families, what they are worth, and what they cannot answer.

The table follows the census line by line, so it is not in the repository. Most tests build it from invented
persons. Those of its real figures are skipped until it is built on this computer, and say how to build it.
"""

from __future__ import annotations

import json
import shutil
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import fr_families_2019
import fr_families_2019_inputs as inputs
import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from reformlab.computation.exceptions import ApiMappingError
from reformlab.computation.families import as_openfisca_reads_it
from reformlab.computation.openfisca_api_adapter import OpenFiscaApiAdapter
from reformlab.computation.types import PopulationData
from reformlab.data.weights import weighted_median
from reformlab.population.table import read_table
from reformlab.templates.schema import CarbonTaxParameters, PolicyConfig, TaxBenefitParameters
from tests.acceptance.conftest import api  # noqa: F401  the same server as the acceptance tests
from tests.acceptance.test_both_languages import _check as check_languages
from tests.assistant import ask
from tests.census import Person, made_up_persons, write_census

FOLDER, TABLES = fr_families_2019.FOLDER, inputs.TABLES


def _csv(name: str) -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = pa_csv.read_csv(TABLES / name).to_pylist()
    return lines


_PERSONS: list[Person] = [
    # Married: he works full time, she part time. Children of 21 and 14, and one born after 2019
    (1, 1, 1979, "11", "1", "16", "1", "1"),
    (1, 2, 1981, "11", "2", "16", "1", "2"),
    (1, 3, 1998, "11", "1", "16", "6", "1"),
    (1, 3, 2005, "22", "Z", "ZZ", "6", "2"),
    (1, 3, 2020, "23", "Z", "ZZ", "6", "2"),
    # A mother alone, without a job, with twins of 3, a son of 19 at full time and a daughter of 17 who learns
    (2, 1, 1994, "12", "Z", "ZZ", "6", "2"),
    (2, 3, 2016, "23", "Z", "ZZ", "6", "1"),
    (2, 3, 2000, "11", "1", "16", "6", "1"),
    (2, 3, 2002, "11", "1", "11", "6", "2"),
    (2, 3, 2016, "23", "Z", "ZZ", "6", "2"),
    # Two men, neither married nor in a PACS, and a child of 10: the reference person is parent 1
    (3, 1, 1930, "21", "Z", "ZZ", "3", "1"),
    (3, 2, 1985, "11", "1", "16", "3", "1"),
    (3, 3, 2009, "22", "Z", "ZZ", "6", "1"),
    # A child of 30: not a family with a child under 21
    (4, 1, 1955, "21", "Z", "ZZ", "4", "2"),
    (4, 3, 1989, "11", "1", "16", "6", "1"),
    # A student of 18 who lives in a home without a parent
    (5, 0, 2001, "22", "Z", "ZZ", "6", "1"),
]


def test_the_census_gives_the_parents_and_the_children_of_each_family(tmp_path: Path) -> None:
    census = write_census(tmp_path / "census.parquet", _PERSONS)
    families, counts = inputs.families_of(inputs.read_persons(census))

    def of(family: int, *names: str) -> list[Any]:
        return [families[name][family - 1].item() for name in names]

    assert len(families["weight"]) == 3
    assert of(1, "family_type", "work_1", "work_2", "age_1", "age_2") == ["married or PACS", 1, 2, 35, 40]
    assert of(1, "children", "born_1", "born_2", "persons", "consumption_units") == [1, 2005, 0, 4, 2.5]
    assert of(2, "family_type", "work_1", "age_2", "children") == ["one parent", 0, 0, 4]
    assert of(2, "born_1", "born_2", "born_3", "born_4", "consumption_units") == [2000, 2002, 2016, 2016, 2.6]
    # Full time takes the right to family benefits away, an apprentice keeps it
    assert of(2, "child_work_1", "child_work_2", "child_work_3", "child_work_4") == [2, 1, 0, 0]
    # An age above 70 would say who it is
    assert of(3, "family_type", "age_1", "age_2", "tenure") == ["unmarried couple", 70, 30, "social tenant"]
    assert dict(counts) == {
        "all": 30,
        "two children or more under 20": 10,
        "the same, without those whose job takes the right away": 10,
        "the same, without those at work": 10,
        "a child under 21 at work": 10,
        "a child of 21 or more": 10,
        "a child of 21 or more at work": 10,
        "more than six children": 0,
        "two children under 25": 10,
        "three children under 25": 0,
        "four or more children under 25": 10,
    }
    assert inputs.students_away(census) == 10
    # Four rows for three families of the same weight: each row stands for 7.5 families
    assert inputs.take(families, 4)["weight"].to_pylist() == [7.5] * 4


def _workbook(path: Path, lines: list[list[Any]]) -> None:
    """Write the first sheet of a workbook as INSEE does: words apart, numbers in the cells."""
    words = [value for line in lines for value in line if isinstance(value, str)]
    name = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    letters = [*"ABCDEFGHIJKLMNOPQRSTUVWXYZ", *(f"A{letter}" for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ")]

    def cell(number: int, letter: str, value: Any) -> str:
        shown = f't="s"><v>{words.index(value)}' if isinstance(value, str) else f"><v>{value}"
        return f'<c r="{letter}{number}" {shown}</v></c>'

    rows = "".join(
        f'<row r="{number}">'
        + "".join(cell(number, *one) for one in zip(letters, line, strict=False))
        + "</row>"
        for number, line in enumerate(lines, 1)
    )
    with zipfile.ZipFile(path, "w") as book:
        texts = "".join(f"<si><t>{word}</t></si>" for word in words)
        book.writestr("xl/sharedStrings.xml", f'<sst xmlns="{name}">{texts}</sst>')
        book.writestr(
            "xl/worksheets/sheet1.xml",
            f'<worksheet xmlns="{name}"><sheetData>{rows}</sheetData></worksheet>',
        )


def test_every_column_of_the_table_by_commune_is_added_up(tmp_path: Path) -> None:
    """The column named AB, a lone father without a job and his children of 11 to 17, was once left out."""
    ages, families = ("00", "03", "06", "11", "18", "25"), ("11", "12", "21", "22", "41", "42", "43", "44")
    names = [f"AGEFOR5{age}_TF12{family}" for age in ages for family in families]
    assert names[25] == "AGEFOR511_TF1212"  # C is the first one, so this is AB
    _workbook(
        tmp_path / "book.xlsx",
        [["A title"], ["CODGEO", "LIBGEO", *names], *([place, "Name", *[1.5] * 48] for place in ("01", "02"))]
        + [["97101", "Overseas", *[1000] * 48]],
    )
    with zipfile.ZipFile(tmp_path / "communes.zip", "w") as archive:
        archive.write(tmp_path / "book.xlsx", "BTX_TD_FAM6_2019.xlsx")

    # Two communes, four ages under 18, and two columns for a job of a father or of a mother
    assert inputs.children_by_jobs(tmp_path / "communes.zip").to_pydict() == {
        "case": [
            "one parent with 1 job",
            "one parent with 0 jobs",
            "couple with 2 jobs",
            "couple with 1 job",
            "couple with 0 jobs",
        ],
        "children": [24, 24, 12, 24, 12],
    }


def test_the_published_children_are_those_that_the_script_found() -> None:
    found = {line["case"]: line["children"] for line in _csv("children_2019.csv")}
    published = {
        line["case"]: line["value"]
        for line in _csv("published_checks.csv")
        if line["figure"] == "children_under_18"
    }

    assert published == {case: round(children / 1000, 1) for case, children in found.items()}


def test_the_script_downloads_nothing_and_says_where_a_file_is(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="fd-indcvi-2020.parquet is not in .*insee.fr.*7706119"):
        inputs.main(tmp_path, tmp_path)

    (tmp_path / inputs.CENSUS).write_bytes(b"another version")
    with pytest.raises(SystemExit, match="is not the file that this population was made from"):
        inputs.main(tmp_path, tmp_path)


def test_the_tables_are_those_that_the_script_writes(tmp_path: Path) -> None:
    fr_families_2019.write_tables(tmp_path)

    written = sorted(path.name for path in tmp_path.iterdir())
    assert len(written) == 14
    for name in written:
        assert (tmp_path / name).read_bytes() == (fr_families_2019.INPUTS / name).read_bytes(), name


def test_without_the_rows_of_the_census_the_script_says_how_to_build(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="is not in the repository.*fr_families_2019_inputs.py FOLDER"):
        fr_families_2019.main(tmp_path, tmp_path)


# --- The whole chain, on invented persons ------------------------------------------------------------------


@pytest.fixture(scope="module")
def made_up(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the population as the script does, from 3,000 invented families in place of the census."""
    place = tmp_path_factory.mktemp("families")
    folder, tables = place / FOLDER.name, place / "inputs"
    persons = inputs.read_persons(write_census(place / "census.parquet", made_up_persons(3_000)))
    not_the_real_rows = shutil.ignore_patterns("*.parquet")
    shutil.copytree(fr_families_2019.INPUTS, tables, ignore=not_the_real_rows)
    pq.write_table(inputs.take(inputs.families_of(persons)[0]), tables / inputs.FAMILIES_FILE)

    fr_families_2019.main(folder, tables, judge=False)
    return folder


def _recipe(folder: Path) -> dict[str, Any]:
    recipe: dict[str, Any] = json.loads((folder / "recipe.json").read_text(encoding="utf-8"))
    return recipe


@pytest.fixture(scope="module")
def table(made_up: Path) -> pa.Table:
    return read_table(made_up / "data.parquet").households


def test_the_table_is_a_table_of_families(made_up: Path, table: pa.Table) -> None:
    recipe = _recipe(made_up)
    ranges = [f"{name}.parquet" for name in fr_families_2019.RANGE]

    assert sorted(path.name for path in made_up.iterdir()) == sorted(
        ["data.parquet", "recipe.json", "sensitivity.json", *ranges]
    )
    assert (recipe["output"]["unit"], table.num_rows) == ("family", 100_000)
    assert "not a household" in recipe["warnings"][0]["en"]
    # Two children of the same year are twins: the same month
    column = {name: table[name].to_numpy(zero_copy_only=False) for name in table.column_names}
    for child in range(1, 6):
        same = (column[f"born_{child}"] > 0) & (column[f"born_{child}"] == column[f"born_{child + 1}"])
        assert same.any() and (column[f"month_{child}"] == column[f"month_{child + 1}"])[same].all()


def _published_deciles() -> Iterator[tuple[str, int, list[int]]]:
    for line in _csv("published_deciles.csv"):
        yield line["code"], line["year"], [line[f"d{tenth}"] for tenth in range(1, 10)]


def _check_medians(table: pa.Table, within: float) -> None:
    """INSEE counts persons. These four medians are used to build the table."""
    living = table["income"].to_numpy() / table["consumption_units"].to_numpy()
    alone = table["family_type"].to_numpy(zero_copy_only=False) == "one parent"
    children, persons = np.minimum(table["children"].to_numpy(), 4), table["persons"].to_numpy()
    for line in _csv("published_lone_parents.csv"):
        who = alone & (children == line["children"])
        assert weighted_median(living[who], persons[who]) == pytest.approx(line["median_2019"], rel=within)


def _check_deciles(table: pa.Table, within: float) -> None:
    """INSEE counts persons: of couples, of couples of four, of five or more."""
    persons = table["persons"].to_numpy()
    couple = table["family_type"].to_numpy(zero_copy_only=False) != "one parent"
    who = {"TYM4": couple, "TME4": couple & (persons == 4), "TME5": couple & (persons >= 5)}
    for code, year, published in _published_deciles():
        if code == "TYM5":
            continue  # lone parents: brought to the median of their number of children
        income = table["income_2017" if year == 2017 else "income"].to_numpy()
        living = (income / table["consumption_units"].to_numpy())[who[code]]
        order = np.argsort(living)
        reached = np.cumsum(persons[who[code]][order])
        found = living[order][np.searchsorted(reached, np.arange(1, 10) / 10 * reached[-1])]
        assert found == pytest.approx(published, rel=within), (code, year)


def test_the_deciles_of_couples_are_the_published_ones(table: pa.Table) -> None:
    _check_deciles(table, within=1e-3)


def test_lone_parents_have_the_published_median_of_their_number_of_children(table: pa.Table) -> None:
    _check_medians(table, within=2e-3)


def test_the_range_moves_what_it_says(made_up: Path, table: pa.Table) -> None:
    """Income of 2017 of lone parents, from no gap to twice the gap, and the right of children who work."""

    def other(name: str) -> pa.Table:
        return pq.read_table(made_up / f"{name}.parquet")

    alone = table["family_type"].to_numpy(zero_copy_only=False) == "one parent"
    many = alone & (table["children"].to_numpy() >= 4)
    incomes = [one["income_2017"].to_numpy() for one in (other("gap_none"), table, other("gap_twice"))]
    means = [income[many].mean() for income in incomes]
    assert means[0] > 1.2 * means[1] > 1.2**2 * means[2]
    assert all((income[~alone] == incomes[1][~alone]).all() for income in incomes)

    jobs = [f"child_work_{child}" for child in range(1, 7)]
    here = np.stack([table[name].to_numpy() for name in jobs])
    assert {0, 1, 2} == set(here.ravel().tolist())
    for name, only in (("children_all", 1), ("children_none", 2)):
        found = other(name)
        changed = np.stack([(found if job in found.column_names else table)[job].to_numpy() for job in jobs])
        assert (changed == np.where(here > 0, only, 0)).all()


def test_every_family_gives_its_persons(table: pa.Table) -> None:
    persons = as_openfisca_reads_it(table, 2019).tables["individu"]

    parents = 1 + (table["family_type"].to_numpy(zero_copy_only=False) != "one parent")
    assert persons.num_rows == (parents + table["children"].to_numpy()).sum()


@pytest.mark.parametrize(
    "policy",
    [
        PolicyConfig(CarbonTaxParameters(rate_schedule={2019: 44.6}), "Carbon tax"),
        PolicyConfig(TaxBenefitParameters(), "Income tax"),
    ],
)
def test_no_policy_runs_on_families(table: pa.Table, policy: PolicyConfig) -> None:
    adapter = OpenFiscaApiAdapter(output_variables=("irpp",))

    with pytest.raises(ApiMappingError) as refused:
        adapter.compute(PopulationData.from_table(table), policy, 2019)

    assert refused.value.what.en == "This population only holds families with children"
    assert policy.name in str(refused.value.why.en) and refused.value.fix.fr


def test_the_server_says_what_the_rows_are_and_refuses_a_carbon_tax(
    api: TestClient,  # noqa: F811
    made_up: Path,
    tmp_path: Path,
) -> None:
    shutil.copytree(made_up, tmp_path / "uploaded" / FOLDER.name, dirs_exist_ok=True)

    listed = api.get("/api/populations").json()["populations"]
    one = next(one for one in listed if one["id"] == FOLDER.name)
    assert (one["unit"], one["rows"]) == ("family", 100_000)
    told = ask("list_policies_and_populations")["populations"]
    assert next(one for one in told if one["id"] == FOLDER.name)["families"] == one["households"]
    described = api.get(f"/api/populations/{FOLDER.name}").json()
    assert check_languages(described) >= 100

    tax = {"name": "Tax", "policy_type": "carbon_tax", "rate_schedule": {"2019": 44.6}}
    asked = {"policies": [tax], "start_year": 2019, "end_year": 2019, "population_id": FOLDER.name}
    answer = api.post("/api/runs", json=asked)

    assert answer.status_code == 422
    assert answer.json()["what"]["fr"] == "Cette population ne contient que des familles avec enfants"
    assert "sans enfant" in answer.json()["why"]["fr"] and answer.json()["fix"]["en"]


# --- The real table, once it is built on this computer -----------------------------------------------------


@pytest.fixture(scope="module")
def built() -> Path:
    needed = (FOLDER / "data.parquet", fr_families_2019.INPUTS / inputs.FAMILIES_FILE)
    if not all(file.is_file() for file in needed):
        pytest.skip(fr_families_2019.HOW_TO_BUILD)
    return FOLDER


def _checks(recipe: dict[str, Any], *, benefits: bool) -> list[dict[str, Any]]:
    return [check for check in recipe["checks"] if ("policy" in check) == benefits]


def test_the_files_are_those_that_the_script_writes(built: Path, tmp_path: Path) -> None:
    fr_families_2019.main(tmp_path, judge=False)

    recipe = _recipe(built)
    assert (recipe["output"]["rows"], recipe["output"]["households"]) == (100_000, 8_376_400)
    without = {name: part for name, part in recipe.items() if name != "family_benefits"}
    assert _recipe(tmp_path) == without | {"checks": _checks(recipe, benefits=False)}
    for path in tmp_path.iterdir():
        if path.name != "recipe.json":
            assert path.read_bytes() == (built / path.name).read_bytes(), path.name


@pytest.mark.integration
def test_the_benefits_are_computed_again(built: Path) -> None:
    """With OpenFisca, on the 100,000 families: 25 seconds and 1.1 GB."""
    again = fr_families_2019.benefits_judged(read_table(built / "data.parquet").households)

    kept = _checks(_recipe(built), benefits=True)
    assert [(one.name.en, one.obtained, one.passed) for one in again] == [
        (one["name"]["en"], one["obtained"], one["passed"]) for one in kept
    ]


def test_the_benefits_are_those_of_the_published_study(built: Path) -> None:
    """``result.md`` is in the repository: each gap and each verdict are those of the table built here."""
    result = Path(__file__).parents[2] / "validation" / "family_benefits_2019" / "result.md"
    lines = [line for line in result.read_text(encoding="utf-8").splitlines() if "CNAF; " in line]
    checks = _checks(_recipe(built), benefits=True)

    assert (len(checks), sum(check["passed"] for check in checks)) == (54, 34)
    for line, check in zip(lines, checks, strict=True):
        _, name, published, gap, *_ = (cell.strip() for cell in line.split("|"))
        found = check["obtained"] - check["published"]
        if not name.endswith("% of families"):
            found *= 100 / check["published"]
        assert float(published) == pytest.approx(check["published"], abs=0.06), line
        assert float(gap.removesuffix("%").removesuffix(" points")) == pytest.approx(found, abs=0.06), line
        assert ("**out of**" in line) != check["passed"], line
    totals = [check for check in checks if check["name"]["en"].endswith((": families", ": spending"))]
    assert len(totals) == 8 and not any(check["passed"] for check in totals)
    money = [check["obtained"] / check["published"] - 1 for check in totals[1::2]]
    lowest, highest = (f"{-100 * gap:.0f}" for gap in (max(money), min(money)))
    gap = _recipe(built)["family_benefits"]["gap"]
    assert f"{lowest} to {highest}%" in gap["en"] and f"{lowest} à {highest} %" in gap["fr"]


@pytest.mark.integration
def test_a_reform_of_benefits_runs_with_its_gap_beside_it(
    api: TestClient,  # noqa: F811
    built: Path,
    tmp_path: Path,
) -> None:
    """On the 100,000 families: a minute and 1.5 GB."""
    folder = tmp_path / "uploaded" / FOLDER.name
    folder.mkdir(parents=True)
    for name in ("data.parquet", "recipe.json"):
        shutil.copy(built / name, folder / name)
    changes = {"allowance_over_1": 1, "allowance_over_2": 1}
    reform = {
        "name": "In full to all",
        "policy_type": "family_benefits",
        "extra_params": {"changes": changes},
    }
    asked = {"policies": [reform], "start_year": 2019, "end_year": 2019, "population_id": FOLDER.name}

    answer = api.post("/api/runs", json=asked | {"keep": "groups"})

    assert answer.status_code == 200, answer.text
    run = {"run_id": answer.json()["run_id"]}
    about = api.post("/api/indicators/effects", json=run).json()["metadata"]["family_benefits"]
    assert about["gap"] == _recipe(built)["family_benefits"]["gap"]
    # The benefits before the reform are those of the study
    checks = _checks(_recipe(built), benefits=True)
    spent = [one["obtained"] for one in checks if one["name"]["en"].endswith(": spending")]
    assert [one["by_law"] / 1e6 for one in about["benefits"]] == pytest.approx(spent, rel=1e-4)
    # Too many families are over the ceilings here: this reform adds 6.3% with the figures of the CNAF
    allowances = about["benefits"][0]
    assert allowances["with_policy"] / allowances["by_law"] - 1 > 1.5 * 0.063


def test_the_real_deciles_and_medians_are_the_published_ones(built: Path) -> None:
    table = read_table(built / "data.parquet").households
    _check_deciles(table, within=5e-4)
    _check_medians(table, within=1e-2)  # beyond, the decision to use these medians falls: design/lot-13.md


@pytest.mark.usefixtures("built")
def test_the_strength_between_jobs_and_shares_is_the_closest_to_the_published_figure() -> None:
    """The rule was written before the first build. It reads the shares only, never what judges the table."""
    gaps = fr_families_2019.gaps_by_strength()

    assert min(gaps, key=gaps.__getitem__) == 0.5


def test_the_checks_that_fail_are_known_with_their_value(built: Path) -> None:
    """A check that starts or stops failing must be said: here, in _sources.md and in design/lot-13.md."""
    checks = _checks(_recipe(built), benefits=False)
    failed = {check["name"]["en"]: check for check in checks if not check["passed"]}

    gaps = {name: 100 * (check["obtained"] / check["published"] - 1) for name, check in failed.items()}
    assert {name: round(gap, 1) for name, gap in gaps.items()} == {
        "Children under 18: couple, neither works": -6.5,
        "Children under 18: one parent, who does not work": -6.3,
        "Median living standard: couple, 4 children or more": 11.5,
        "Median living standard: couple, nobody works": 42.6,
        "Median living standard: couple, one person works": 10.7,
        "Median living standard: one parent, nobody works": 10.0,
        "Income of a couple, over that of a couple with two jobs at full time: only the man works": -18.0,
        "What the woman brings to the income of a couple: 3 children or more under 18": 21.1,
        "Couples where the woman has no income: 3 children or more under 18": -37.4,
    }
    assert len(checks) == 23
    for check in failed.values():
        assert check["explanation"]["en"] != "Not explained."
