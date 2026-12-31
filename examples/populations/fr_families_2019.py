# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Build ``fr-families-2019``: French families with children, one per row, for family benefits.

``fr-families-2019/inputs/description.yaml``, next to this script, says how, with every source and assumption.
This script writes the small tables that it reads, builds the families, compares them with published figures
that they were not made from, and makes them again for the range of the results. The benefits of 2019 come
last, from ``validation/family_benefits_2019``: they judge the table, and never make it.
What a person must know: ``fr-families-2019/_sources.md``.

The result is not in the repository, because it follows the census line by line. Only this script is
published. To build it:

    uv run python examples/populations/fr_families_2019_inputs.py FOLDER
    uv run python examples/populations/fr_families_2019.py

The first script reads large files that a person put in FOLDER, once, and says which one lacks. This one
writes ``data/populations/fr-families-2019/``, that git ignores, in less than a minute, with 1.5 GB for the
benefits. Neither downloads anything.
"""

from __future__ import annotations

import json
import runpy
import shutil
import sys
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
from energy_voucher_recipe import NO_FILE
from fr_families_2019_inputs import BIRTHS_COUNTS, FAMILIES_FILE, MOST_CHILDREN, TABLES
from french_figures import INSEE_LICENCE, POPULATIONS, write_variants

from reformlab.computation.families import PAID_TOO_MUCH
from reformlab.data.weights import household_weights, weighted_median
from reformlab.governance.hashing import hash_file
from reformlab.population.library import RECIPE_FILE
from reformlab.population.pipeline import build, read_description
from reformlab.population.synthesis import Check, Figure, Source, Step, write_numbered
from reformlab.templates.family_benefits import BENEFITS
from reformlab.text import Text

FOLDER = POPULATIONS / "fr-families-2019"
INPUTS = TABLES / "inputs"
DESCRIPTION = "description.yaml"
HOW_TO_BUILD = (
    "fr-families-2019 is not in the repository, because it follows the census line by line. To build it: "
    "uv run python examples/populations/fr_families_2019_inputs.py FOLDER, which says what to download, then "
    "uv run python examples/populations/fr_families_2019.py"
)
COUPLES = ("married or PACS", "unmarried couple")

# Where the figures of the comparison come from. G, R, H, S, T and V are in the description
SOURCES = [
    Source(
        "U",
        "INSEE, recensement de la population 2019, tableau FAM6 : enfants selon l'âge et le type de famille",
        "https://www.insee.fr/fr/statistiques/6454122?sommaire=6454128",
        "2022-06-27",
        "2026-12-31",
        INSEE_LICENCE,
        "https://www.insee.fr/fr/statistiques/fichier/6454122/BTX_TD_FAM6_2019.zip",
        "1b4a6189607a391c92f647bdee2e671a1cdb52a64cb716630a6451ca0fed11f1",
    ),
    Source(
        "W",
        "CNAF, Bénéficiaires des prestations, tous régimes, série nationale (ben_tr_nat)",
        "https://data.caf.fr/explore/dataset/ben_tr_nat/",
        Text("updated in November or December 2026", "mise à jour de novembre ou décembre 2026"),
        "2026-12-31",
        "Licence Ouverte 2.0",
    ),
    Source(
        "X",
        "CNAF, prestations familiales de 2019, total et répartition des familles. Le fichier et la ligne de "
        "chaque chiffre : design/lot-13/published.csv",
        "https://data.caf.fr/explore/",
        Text("updated in November or December 2026", "mise à jour de novembre ou décembre 2026"),
        "2026-12-31",
        "Licence Ouverte 2.0",
    ),
]


# --- From the published figures to the tables of the description ------------------------------------------


def small_tables(gap_of_2017: float = 1) -> Iterator[tuple[str, dict[str, list[Any]]]]:
    """Give the deciles, what each parent earns and the months of birth, as the description reads them.

    The deciles of lone parents are given for each number of children, multiplied so that the median of 2019
    is the published one. Those of 2017 are multiplied by the same number, to the power ``gap_of_2017``.
    """
    medians = {
        line["children"]: line["median_2019"]
        for line in pa_csv.read_csv(TABLES / "published_lone_parents.csv").to_pylist()
    }
    names = {"TYM4": "couple_{}", "TYM5": "alone_{}", "TME4": "couple_{}_size", "TME5": "couple_{}_size"}
    deciles: dict[str, dict[str, list[Any]]] = {}
    lines = pa_csv.read_csv(TABLES / "published_deciles.csv").to_pylist()
    (of_all,) = (line["d5"] for line in lines if (line["code"], line["year"]) == ("TYM5", 2019))
    power = {2019: 1.0, 2017: gap_of_2017}
    for line in lines:
        table = deciles.setdefault(names[line["code"]].format(line["year"]), {})
        times: dict[int | None, float] = {None: 1.0}
        if line["kind"] == "one parent":
            times = {children: (own / of_all) ** power[line["year"]] for children, own in medians.items()}
        for children, factor in times.items():
            edges = [None, *(round(line[f"d{tenth}"] * factor) for tenth in range(1, 10)), None]
            if children:
                table.setdefault("children_4", []).extend([children] * 10)
            if line["group"] == "size":
                table.setdefault("size", []).extend([int(line["kind"][0])] * 10)
            for name, values in (("from", edges[:-1]), ("to", edges[1:]), ("share", [0.1] * 10)):
                table.setdefault(name, []).extend(values)
    yield from deciles.items()

    lines = pa_csv.read_csv(TABLES / "published_couples.csv").to_pylist()
    nothing, *between, everything = lines
    both = sum(line["couples_pct"] for line in between)
    yield (
        "earners",
        {
            "earners": [1, 2, 3],
            "share": [round(share, 1) for share in (nothing["couples_pct"], both, everything["couples_pct"])],
        },
    )
    yield (
        "share_1",
        {
            "from": [line["woman_from"] / 100 for line in between],
            "to": [line["woman_to"] / 100 for line in between],
            "share": [round(line["couples_pct"] / both, 5) for line in between],
        },
    )

    births = pa_csv.read_csv(TABLES / BIRTHS_COUNTS)
    for child in range(1, MOST_CHILDREN + 1):
        yield (
            f"month_{child}",
            {f"month_{child}": births["month"].to_pylist(), "count": births["births"].to_pylist()},
        )


def write_tables(folder: Path = INPUTS, gap_of_2017: float = 1) -> None:
    for name, columns in small_tables(gap_of_2017):
        pa_csv.write_csv(
            pa.table(columns), folder / f"{name}.csv", pa_csv.WriteOptions(quoting_style="needed")
        )


# --- The link between the job of each parent and what it earns --------------------------------------------


# T, figure 1: what the woman brings, in %, by her job and that of the man
BY_JOBS = {"both at full time": 44, "woman at part time, man at full time": 34, "only the man works": 13}


def brought_by_jobs(table: pa.Table) -> dict[str, float]:
    """Return what parent 1 brings on average in the cases of figure 1 of T, in %."""
    first, second, part = (table[name].to_numpy() for name in ("work_1", "work_2", "part_1"))
    couple = np.isin(table["family_type"].to_numpy(zero_copy_only=False), COUPLES)
    cases = ((first == 2) & (second == 2), (first == 1) & (second == 2), (first == 0) & (second > 0))
    return {name: 100 * part[couple & case].mean() for name, case in zip(BY_JOBS, cases, strict=True)}


def gaps_by_strength(inputs: Path = INPUTS) -> dict[float, float]:
    """Return, for each strength from 0 to 1, the sum of the squared gaps to figure 1 of T."""
    description = read_description(inputs / DESCRIPTION)
    needed = ("mix work_gap", "add earners", "add share_1", "amount only_1", "amount alone", "mix part_1")
    steps = tuple(step for step in description.steps if step[0] in needed)
    short = replace(description, steps=steps, rules=(), columns=())
    gaps = {}
    for strength in (tenth / 10 for tenth in range(11)):
        found = brought_by_jobs(build(short, {"work_and_share": strength}).table)
        gaps[strength] = sum((found[name] - published) ** 2 for name, published in BY_JOBS.items())
    return gaps


# --- What the result is worth -----------------------------------------------------------------------------


# Why a figure is out of tolerance, as far as it is known. No value was changed to bring one back
_JANUARY = Text(
    "Not explained in full. The published figure is that of January 2019, and the families are those of "
    "January 2020.",
    "Écart expliqué en partie seulement. Le chiffre publié est celui de janvier 2019, et les familles sont "
    "celles de janvier 2020.",
)
_CHILDREN = Text(
    "The deciles used for couples of five persons or more put three children with four or more. So the "
    "largest families are too well off here.",
    "Les déciles utilisés pour les couples de cinq personnes ou plus mettent ensemble trois enfants et "
    "quatre ou plus. Les familles les plus nombreuses sont donc trop aisées ici.",
)
_JOBS = Text(
    "The link between jobs and income is an assumption, with one strength for all families, and none fits "
    "every figure. With 0.7, the families with few jobs come closer to the published living standards, but "
    "the couples where only the man works move further from their published income. With 0.3, the reverse.",
    "Le lien entre emploi et revenu est une hypothèse, avec une seule force pour toutes les familles, et "
    "aucune ne convient à tous les chiffres. Avec 0,7, les familles qui ont peu d'emplois se rapprochent des "
    "niveaux de vie publiés, mais les couples où seul l'homme travaille s'éloignent de leur revenu publié. "
    "Avec 0,3, c'est l'inverse.",
)
_SHARES = Text(
    "What each parent earns depends here on the jobs, not on the number of children. The published figure is "
    "that of 2011.",
    "Ce que gagne chaque parent dépend ici de l'emploi, pas du nombre d'enfants. Le chiffre publié est celui "
    "de 2011.",
)
_UNKNOWN = Text("Not explained.", "Écart non expliqué.")
KNOWN_GAPS: dict[tuple[str, str], Text] = {
    **{("children_under_18", f"{family} with 0 jobs"): _JANUARY for family in ("couple", "one parent")},
    ("living_by_children", "couple with 4 or more"): _CHILDREN,
    **{("living_by_jobs", case): _JOBS for case in ("couple with 0", "couple with 1", "one parent with 0")},
    ("income_of_couples", "only the man works"): _JOBS,
    ("woman_brings_mean", "3 children or more"): _SHARES,
    ("woman_brings_nothing", "3 children or more"): _SHARES,
}

THOUSAND_FAMILIES = Text("thousand families", "milliers de familles")
THOUSAND_CHILDREN = Text("thousand children", "milliers d'enfants")
EUR_BY_UNIT = Text("EUR a year by consumption unit", "€ par an et par unité de consommation")
PERCENT = Text.same("%")
CASES = {
    "two or more under 20": Text(
        "two children or more under 20 with the right",
        "deux enfants ou plus de moins de 20 ans qui ont le droit",
    ),
    "couple with 2 jobs": Text("couple, both work", "couple, les deux travaillent"),
    "couple with 1 job": Text("couple, one works", "couple, un seul travaille"),
    "couple with 0 jobs": Text("couple, neither works", "couple, aucun ne travaille"),
    "one parent with 1 job": Text("one parent, who works", "parent seul, qui travaille"),
    "one parent with 0 jobs": Text("one parent, who does not work", "parent seul, qui ne travaille pas"),
    "couple with 0": Text("couple, nobody works", "couple, personne ne travaille"),
    "couple with 1": Text("couple, 1 child", "couple, 1 enfant"),
    "couple with 2": Text("couple, 2 children", "couple, 2 enfants"),
    "couple with 3": Text("couple, 3 children", "couple, 3 enfants"),
    "couple with 4 or more": Text("couple, 4 children or more", "couple, 4 enfants ou plus"),
    "one parent with 0": Text("one parent, nobody works", "parent seul, personne ne travaille"),
    "only the man works": Text("only the man works", "seul l'homme travaille"),
    "woman at part time": Text(
        "woman at part time, man at full time", "femme à temps partiel, homme à temps complet"
    ),
    "1 child": Text("1 child under 18", "1 enfant de moins de 18 ans"),
    "2 children": Text("2 children under 18", "2 enfants de moins de 18 ans"),
    "3 children or more": Text("3 children or more under 18", "3 enfants ou plus de moins de 18 ans"),
}
WITH_JOBS = {
    "couple with 1": Text("couple, one person works", "couple, une personne travaille"),
    "couple with 2": Text("couple, two persons work", "couple, deux personnes travaillent"),
    "one parent with 1": Text("one parent, one person works", "parent seul, une personne travaille"),
}
FIGURES = {
    "families_paid": (
        Text("Families paid the allocations familiales", "Familles qui touchent les allocations familiales"),
        THOUSAND_FAMILIES,
    ),
    "children_under_18": (Text("Children under 18", "Enfants de moins de 18 ans"), THOUSAND_CHILDREN),
    "living_by_children": (Text("Median living standard", "Niveau de vie médian"), EUR_BY_UNIT),
    "living_by_jobs": (Text("Median living standard", "Niveau de vie médian"), EUR_BY_UNIT),
    "income_of_couples": (
        Text(
            "Income of a couple, over that of a couple with two jobs at full time",
            "Revenu d'un couple, rapporté à celui d'un couple avec deux temps complets",
        ),
        PERCENT,
    ),
    "woman_brings_mean": (
        Text(
            "What the woman brings to the income of a couple", "Part de la femme dans le revenu d'un couple"
        ),
        PERCENT,
    ),
    "woman_brings_nothing": (
        Text("Couples where the woman has no income", "Couples où la femme n'a aucun revenu"),
        PERCENT,
    ),
}


def measured(table: pa.Table) -> Callable[[str, str], float]:
    """Return a function that finds, in the families, what each published figure counts."""
    weights = household_weights(table)
    column = {name: table[name].to_numpy(zero_copy_only=False) for name in table.column_names}
    couple = np.isin(column["family_type"], COUPLES)
    born = np.stack([column[f"born_{child + 1}"] for child in range(MOST_CHILDREN)])
    parents_at_work = (column["work_1"] > 0).astype(int) + (column["work_2"] > 0)
    under_18 = (born >= 2002).sum(axis=0)
    child_work = np.stack([column[f"child_work_{child + 1}"] for child in range(MOST_CHILDREN)])
    living = column["income"] / column["consumption_units"]
    persons = weights * column["persons"]
    first, second = column["work_1"], column["work_2"]

    def mean(values: np.ndarray, who: np.ndarray) -> float:
        return float(np.average(values[who], weights=weights[who]))

    def median(who: np.ndarray) -> float:
        return round(weighted_median(living[who], persons[who]) or 0)

    def of_type(case: str) -> tuple[np.ndarray, str]:
        kind, _, rest = case.partition(" with ")
        return (couple if kind == "couple" else ~couple), rest

    def among(numbers: np.ndarray, rest: str) -> np.ndarray:
        number = int(rest[0])
        return np.asarray(numbers >= number if "or more" in rest else numbers == number)

    def find(figure: str, case: str) -> float:
        if figure == "families_paid":
            with_right = (born >= 2000) & (child_work != PAID_TOO_MUCH)
            return float(weights[with_right.sum(axis=0) >= 2].sum() / 1e3)
        if figure == "income_of_couples":
            full = couple & (first == 2) & (second == 2)
            who = (first == 0) & (second > 0) if case.startswith("only") else (first == 1) & (second == 2)
            return 100 * mean(column["income_2017"], couple & who) / mean(column["income_2017"], full)
        if figure.startswith("woman"):
            who, part = couple & among(under_18, case), column["part_1"]
            return 100 * (mean(part, who) if figure.endswith("mean") else mean(part == 0, who))
        who, rest = of_type(case)
        if figure == "children_under_18":
            who = who & among(parents_at_work, rest)
            return float((weights * under_18)[who].sum() / 1e3)
        at_work = parents_at_work + (child_work > 0).sum(axis=0)
        return median(who & among(column["children"] if figure == "living_by_children" else at_work, rest))

    return find


def checks_of(table: pa.Table) -> list[Check]:
    """Compare the families with published figures that they were not made from."""
    find, checks = measured(table), []
    for line in pa_csv.read_csv(TABLES / "published_checks.csv").to_pylist():
        figure, case = line["figure"], line["case"]
        about, unit = FIGURES[figure]
        which = (WITH_JOBS if figure == "living_by_jobs" else {}).get(case) or CASES[case]
        name = Text(f"{about.en}: {which.en}", f"{about.fr} : {which.fr}")
        obtained = round(find(figure, case), 1)
        within = abs(obtained / line["value"] - 1) <= line["tolerance"]
        explanation = None if within else KNOWN_GAPS.get((figure, case), _UNKNOWN)
        source = Text.same(f"{line['source']}, {line['place']}")
        checks.append(Check(name, obtained, line["value"], unit, source, line["tolerance"], explanation))
    return checks


# The benefits of 2019 with the law of 2019: what they are called, and why they are out of tolerance
STUDY = Path(__file__).resolve().parents[2] / "validation" / "family_benefits_2019" / "study.py"
MILLION_EUR = Text("million EUR", "millions d'euros")
PERCENT_OF_FAMILIES = Text("% of the families paid", "% des familles qui la touchent")
GROUPS = {
    "families": Text("families", "familles"),
    "spending": Text("spending", "dépense"),
    "under the 1st ceiling": Text("under the 1st ceiling", "sous le 1er plafond"),
    "between the ceilings": Text("between the ceilings", "entre les deux plafonds"),
    "over the 2nd ceiling": Text("over the 2nd ceiling", "au-dessus du 2e plafond"),
    "couple, 1 child": Text("couple, 1 child", "couple, 1 enfant"),
    "couple, 2 children": Text("couple, 2 children", "couple, 2 enfants"),
    "couple, 3 children or more": Text("couple, 3 children or more", "couple, 3 enfants ou plus"),
    "one parent, 1 child": Text("one parent, 1 child", "parent seul, 1 enfant"),
    "one parent, 2 children": Text("one parent, 2 children", "parent seul, 2 enfants"),
    "one parent, 3 children or more": Text(
        "one parent, 3 children or more", "parent seul, 3 enfants ou plus"
    ),
    "parent under 35": Text("parent under 35", "parent de moins de 35 ans"),
    "parent of 35 to 44": Text("parent of 35 to 44", "parent de 35 à 44 ans"),
    "parent of 45 or over": Text("parent of 45 or over", "parent de 45 ans ou plus"),
    "more for a child of 14": Text("more for a child of 14 or over", "majoration pour un enfant de 14 ans"),
    "nothing more for age": Text("nothing more for age", "sans majoration pour âge"),
    "higher amount": Text("higher amount", "montant majoré"),
    "amount": Text("amount without increase", "montant simple"),
    "reduced amount": Text("reduced amount near the ceiling", "montant réduit près du plafond"),
    "full amount": Text("full amount", "taux plein"),
    "half amount": Text("half amount", "taux partiel"),
}
_INCOMES = Text(
    "Nothing was tuned, and the gap is not explained in full. Too few families are under the ceiling: the "
    "poorest couples are too well off here. The CNAF also ignores the income of a parent who left the home, "
    "and all or part of the earnings of an unemployed parent (social security code, R. 532-4 and R. 532-7). "
    "Here they count. How much each explains is not measured.",
    "Rien n'a été ajusté, et l'écart n'est pas entièrement expliqué. Trop peu de familles sont sous le "
    "plafond : les couples les plus pauvres sont trop aisés ici. De plus, la CNAF ne compte pas le revenu "
    "d'un parent qui est parti, ni tout ou partie des salaires d'un parent au chômage (code de la sécurité "
    "sociale, R. 532-4 et R. 532-7). Ici, ils comptent. La part de chaque cause n'est pas mesurée.",
)
WHY_BENEFITS = {
    "af": Text(
        "Nothing was tuned, and the gap is not explained in full. The CNAF counts both parents of a child "
        "in alternating residence who share the allowance, and it can count a student of 18 or 19 who lives "
        "elsewhere. The census puts each child in one home only. The table describes 1 January 2020: "
        "children who left home in 2019 are missing. Too many families are also over a ceiling.",
        "Rien n'a été ajusté, et l'écart n'est pas entièrement expliqué. La CNAF compte les deux parents "
        "d'un enfant en résidence alternée qui partagent l'allocation, et peut compter un étudiant de 18 ou "
        "19 ans qui loge ailleurs. Le recensement met chaque enfant dans un seul logement. La table décrit "
        "le 1er janvier 2020 : les enfants partis en 2019 y manquent. Trop de familles dépassent aussi un "
        "plafond.",
    ),
    "cf": _INCOMES,
    "ars": _INCOMES,
    "ab": _INCOMES,
}

# What is said beside the result of a reform. Both reforms are measured by the study, ``two_reforms``
GAP = Text(
    "With the law of 2019, before any reform, the money paid here is 10 to 29% below what the CNAF counts, "
    "depending on the benefit. If the reform changes an amount, read its change in % rather than in euros: "
    "10% more on the higher family supplement adds 5.7% here, and about 6.5% with the published figures. If "
    "it moves a ceiling, neither is right: the family allowances in full at every income add 9.9% here, and "
    "about 6.3% with the published figures.",
    "Avec la loi de 2019, avant toute réforme, la dépense est ici 10 à 29 % sous celle que compte la CNAF, "
    "selon la prestation. Si la réforme change un montant, lisez sa variation en % plutôt qu'en euros : 10 % "
    "de plus sur le complément familial majoré ajoutent ici 5,7 %, contre environ 6,5 % avec les chiffres "
    "publiés. Si elle déplace un plafond, ni l'une ni l'autre n'est juste : les allocations familiales "
    "entières à tous les revenus ajoutent ici 9,9 %, contre environ 6,3 % avec les chiffres publiés.",
)


def benefits_judged(table: pa.Table) -> list[Check]:
    """Compare four benefits with those that the CNAF counts.

    The tolerances were written before the table: ``design/lot-13.md``, section 2.
    """
    study = runpy.run_path(str(STUDY))
    obtained, checks = study["obtained"](table), []
    names = dict(zip(study["TOTALS"], (benefit.name for benefit in BENEFITS), strict=True))
    for (benefit, group), line in study["published"]().items():
        total, about = group in ("families", "spending"), names[benefit]
        unit = {"families": THOUSAND_FAMILIES, "spending": MILLION_EUR}.get(group, PERCENT_OF_FAMILIES)
        ours, theirs = (
            round(value, 1 if total else 2) for value in (obtained[benefit, group], line.published)
        )
        within = abs(obtained[benefit, group] - line.published) <= line.tolerance
        check = Check(
            Text(f"{about.en}: {GROUPS[group].en}", f"{about.fr} : {GROUPS[group].fr}"),
            ours,
            theirs,
            unit,
            Text.same(f"X, {'2019' if total or benefit == 'ars' else '2019-12'}"),
            round(line.tolerance / line.published, 6),
            None if within else WHY_BENEFITS[benefit],
            policy="family_benefits",
        )
        assert check.passed == within, check.name
        checks.append(check)
    return checks


# --- The range of the results -----------------------------------------------------------------------------


Families = Callable[[Path, pa.Table], pa.Table]  # from the inputs and the table, one other table


def _with(assumption: str, value: float) -> Families:
    """Build again with another value of an assumption."""
    return lambda inputs, table: build(read_description(inputs / DESCRIPTION), {assumption: value}).table


def _with_gap_of_2017(gap: float) -> Families:
    """Build again with other deciles of 2017 for lone parents."""

    def make(inputs: Path, table: pa.Table) -> pa.Table:
        with tempfile.TemporaryDirectory() as place:
            other = shutil.copytree(inputs, Path(place) / "inputs")
            write_tables(other, gap)
            return build(read_description(other / DESCRIPTION)).table

    return make


def _with_child_work(before: int, after: int) -> Families:
    """Let all the children who work keep the right, or none of them."""

    def make(inputs: Path, table: pa.Table) -> pa.Table:
        for name in (f"child_work_{child}" for child in range(1, MOST_CHILDREN + 1)):
            jobs = np.asarray(table[name])
            changed = pa.array(np.where(jobs == before, after, jobs).astype(jobs.dtype))
            table = table.set_column(table.column_names.index(name), name, changed)
        return table

    return make


RANGE: dict[str, tuple[Text, Families]] = {
    "jobs_weaker": (
        Text(
            "A weaker link between jobs and income: 0.3", "Un lien plus faible entre emploi et revenu : 0,3"
        ),
        _with("jobs_and_income", 0.3),
    ),
    "jobs_stronger": (
        Text(
            "A stronger link between jobs and income: 0.7", "Un lien plus fort entre emploi et revenu : 0,7"
        ),
        _with("jobs_and_income", 0.7),
    ),
    "years_weaker": (
        Text(
            "A weaker link between the incomes of 2017 and 2019: 0.6",
            "Un lien plus faible entre les revenus de 2017 et de 2019 : 0,6",
        ),
        _with("two_years", 0.6),
    ),
    "years_stronger": (
        Text(
            "A stronger link between the incomes of 2017 and 2019: 0.9",
            "Un lien plus fort entre les revenus de 2017 et de 2019 : 0,9",
        ),
        _with("two_years", 0.9),
    ),
    "share_weaker": (
        Text(
            "A weaker link between the job of each parent and what it earns: 0.3",
            "Un lien plus faible entre l'emploi de chaque parent et ce qu'il gagne : 0,3",
        ),
        _with("work_and_share", 0.3),
    ),
    "share_stronger": (
        Text(
            "A stronger link between the job of each parent and what it earns: 0.7",
            "Un lien plus fort entre l'emploi de chaque parent et ce qu'il gagne : 0,7",
        ),
        _with("work_and_share", 0.7),
    ),
    "gap_none": (
        Text(
            "The same income of 2017 for lone parents, whatever the number of children",
            "Le même revenu de 2017 pour les parents seuls, quel que soit le nombre d'enfants",
        ),
        _with_gap_of_2017(0),
    ),
    "gap_twice": (
        Text(
            "Twice the gap of 2019 between lone parents, in the income of 2017",
            "Le double de l'écart de 2019 entre parents seuls, dans le revenu de 2017",
        ),
        _with_gap_of_2017(2),
    ),
    "children_all": (
        Text(
            "All the children who work keep the right to family benefits",
            "Tous les enfants qui travaillent gardent le droit aux prestations familiales",
        ),
        _with_child_work(PAID_TOO_MUCH, 1),
    ),
    "children_none": (
        Text(
            "No child who works keeps the right to family benefits",
            "Aucun enfant qui travaille ne garde le droit aux prestations familiales",
        ),
        _with_child_work(1, PAID_TOO_MUCH),
    ),
}


def write_range(folder: Path, table: pa.Table, inputs: Path) -> Step:
    """Make the families again for each end of the ranges, and write the columns that change."""
    variants: list[Mapping[str, Any]] = []
    fingerprints = []
    for name, (label, make) in RANGE.items():
        path, other = folder / f"{name}.parquet", make(inputs, table)
        write_numbered(path, other.select([one for one in table.column_names if other[one] != table[one]]))
        variants.append({"name": name, "label": label, "source": NO_FILE, "data": path.name})
        fingerprints.append(
            Figure(Text(f"SHA-256 of {path.name}", f"SHA-256 de {path.name}"), hash_file(path))
        )
    write_variants(folder, variants)
    return Step(
        Text("Make the families again for the range", "Refaire les familles pour la fourchette"),
        Text(
            "The same steps with one other assumption at a time: sensitivity.json says which one. Each file "
            "holds the only columns that change.",
            "Les mêmes étapes avec une autre hypothèse à la fois : sensitivity.json dit laquelle. Chaque "
            "fichier ne contient que les colonnes qui changent.",
        ),
        fingerprints,
    )


def shown(checks: Sequence[Mapping[str, Any]]) -> Iterator[str]:
    for check in checks:
        name, gap = check["name"]["en"], check["obtained"] / check["published"] - 1
        mark = "" if check["passed"] else "  OUT"
        yield f"{name:<100} {check['obtained']:9.1f} {check['published']:9.1f} {gap:+.1%}{mark}"


def main(folder: Path = FOLDER, inputs: Path = INPUTS, *, judge: bool = True) -> None:
    """Build the families. ``judge`` compares their benefits too: an invented table has none to compare."""
    if not (inputs / FAMILIES_FILE).is_file():
        sys.exit(f"{inputs / FAMILIES_FILE} is absent. {HOW_TO_BUILD}")
    built = build(read_description(inputs / DESCRIPTION))
    folder.mkdir(parents=True, exist_ok=True)
    complete = replace(built, steps=(*built.steps, write_range(folder, built.table, inputs)))
    checks, said = checks_of(built.table), {}
    if judge:
        checks, said = [*checks, *benefits_judged(built.table)], {"gap": GAP}
    complete.write(folder, checks, SOURCES, family_benefits=said)
    print(f"{built.table.num_rows} families written to {folder}")
    print("\n".join(shown(json.loads((folder / RECIPE_FILE).read_text(encoding="utf-8"))["checks"])))


if __name__ == "__main__":
    write_tables()
    main()
