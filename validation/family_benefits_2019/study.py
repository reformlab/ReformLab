# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Four French family benefits of 2019 against the figures of the CNAF: families, spending, who they are.

Published: ``design/lot-13/published.csv`` gives each figure with its file, line and column on data.caf.fr.
The totals of the year count every scheme, in metropolitan France, as our table does. The shares by group are
those of December 2019 for the family benefits offices alone, about 97 % of the families. All are before the
CRDS. The tolerances are those of ``design/lot-13.md``, written before the table was made: in % for a total,
in points for a share.

What was decided before the first calculation:

- a number of families in a year is the mean of the twelve months. That of the allocation de rentrée scolaire,
  paid once, is the number of families that receive it;
- the children of a family are those under 20 who keep the right in December, as OpenFisca counts them in
  ``af_nbenf``: the CNAF has families of two children with the complément familial, which takes three children
  under 21, so it counts them under 20 too;
- a share leaves out the families that the table cannot have or tell: no child, an unknown income or age, and
  one child for the allocations familiales, which need two;
- the parent whose age counts is parent 1.

The families are those of ``fr-families-2019``, which is not in the repository.

    uv run python validation/family_benefits_2019/study.py    # no download, about 3 minutes, 1.5 GB
"""

from __future__ import annotations

import csv
import gc
import sys
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pyarrow as pa

from reformlab.computation.families import as_openfisca_reads_it
from reformlab.computation.openfisca_api_adapter import _simulation
from reformlab.data.weights import household_weights
from reformlab.interfaces.api import create_adapter
from reformlab.population.table import read_table
from reformlab.templates.family_benefits import BENEFITS
from reformlab.templates.schema import FamilyBenefitsParameters
from reformlab.templates.sensitivity import SENSITIVITY_FILE, load_variants, made_again

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[1]
POPULATION = REPOSITORY / "data" / "populations" / "fr-families-2019"
PUBLISHED = REPOSITORY / "design" / "lot-13" / "published.csv"
AT_ONCE = 25_000
MONTHS = [f"2019-{month:02d}" for month in range(1, 13)]
TOTALS = {"af": 0.05, "cf": 0.10, "ars": 0.10, "ab": 0.10}  # tolerance, in % of the published figure
POINTS = {"af": 2, "cf": 4, "ars": 4, "ab": 4}
NAMES = dict(zip(TOTALS, (benefit.name.en for benefit in BENEFITS), strict=True))
UNDER_35 = ("Moins de 20 ans", *(f"Entre {age} et {age + 4} ans" for age in (20, 25, 30)))
FROM_45 = (*(f"Entre {age} et {age + 4} ans" for age in (45, 50, 55, 60)), "65 ans ou plus")
AGES = {
    "parent under 35": UNDER_35,
    "parent of 35 to 44": ("Entre 35 et 39 ans", "Entre 40 et 44 ans"),
    "parent of 45 or over": FROM_45,
}
KINDS = {
    f"{here}, {children}": (f"{there} {theirs} à charge",)
    for here, there in (("couple", "Couple avec"), ("one parent", "Seul avec"))
    for children, theirs in (
        ("1 child", "1 enfant"), ("2 children", "2 enfants"), ("3 children or more", "3 enfants ou plus"),
    )
}  # fmt: skip
FROM_TWO = {name: labels for name, labels in KINDS.items() if "1 child" not in name}
# By benefit, the ways to share its families: each group with the lines of the CNAF that make it
GROUPS: dict[str, tuple[Mapping[str, tuple[str, ...]], ...]] = {
    "af": (
        {"under the 1st ceiling": ("Tranche 1",), "between the ceilings": ("Tranche 2",),
         "over the 2nd ceiling": ("Tranche 3",)},
        FROM_TWO,
        AGES,
        {"more for a child of 14": ("AF majorées",), "nothing more for age": ("AF non majorées",)},
    ),
    "cf": (
        {"higher amount": ("CF avec majoration du montant",),
         "amount": ("CF sans majoration du montant",), "reduced amount": ("CF différentiel",)},
        KINDS,
        AGES,
    ),
    "ars": (
        {"full amount": ("ARS à taux plein",), "reduced amount": ("ARS à taux différentiel",)},
        KINDS,
        AGES,
    ),
    "ab": ({"full amount": ("Taux plein",), "half amount": ("Taux partiel",)}, KINDS, AGES),
}  # fmt: skip


class Line(NamedTuple):
    """A published figure: of which benefit, a total or a share, its tolerance in the same unit."""

    benefit: str
    group: str
    unit: str
    published: float
    tolerance: float


def published() -> dict[tuple[str, str], Line]:
    """Return each figure of the CNAF by benefit and group."""
    with PUBLISHED.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    lines = []
    for benefit, tolerance in TOTALS.items():
        year = [row for row in rows if row["benefit"] == benefit and row["scheme"] == "all schemes"]
        for group, unit, column in (
            ("families", "thousand families", "families_thousand"),
            ("spending", "million EUR", "eur_million"),
        ):
            (value,) = (float(row[column]) for row in year if row[column])
            lines.append(Line(benefit, group, unit, value, tolerance * value))
        of = {row["group"]: row for row in rows if row["benefit"] == benefit and row["scheme"] == "CAF"}
        for groups in GROUPS[benefit]:
            counts = {name: sum(float(of[one]["families_thousand"]) for one in labels)
                      for name, labels in groups.items()}  # fmt: skip
            lines += [
                Line(benefit, name, "% of families", 100 * count / sum(counts.values()), POINTS[benefit])
                for name, count in counts.items()
            ]
    return {(line.benefit, line.group): line for line in lines}


def by_month(table: pa.Table) -> dict[str, np.ndarray]:
    """Return what OpenFisca computes for each family: one row per month for what changes, then December."""
    system, found = create_adapter()._system(), []
    for start in range(0, table.num_rows, AT_ONCE):
        simulation = _simulation(as_openfisca_reads_it(table.slice(start, AT_ONCE), 2019), system, "2019")
        block = {
            name: np.stack([simulation.calculate(name, month) for month in MONTHS]).astype(float)
            for name in ("af", "cf", "paje_base", "af_nbenf", "af_taux_modulation", "af_majoration")
        }
        block["ars"] = simulation.calculate("ars", "2019").astype(float)[None]
        found.append(block)
        del simulation
        gc.collect()
    return {name: np.concatenate([block[name] for block in found], axis=1) for name in found[0]}


def obtained(table: pa.Table, months: Mapping[str, np.ndarray] | None = None) -> dict[tuple[str, str], float]:
    """Return our figures, with the keys of ``published``."""
    months = by_month(table) if months is None else months
    weights = household_weights(table)
    amounts = {"af": months["af"], "cf": months["cf"], "ars": months["ars"], "ab": months["paje_base"]}
    couple = np.asarray(table["family_type"]) != "one parent"
    children, age = months["af_nbenf"][-1].round(), np.asarray(table["age_1"])
    kinds = {
        f"{parents}, {number}": who & how_many
        for parents, who in (("couple", couple), ("one parent", ~couple))
        for number, how_many in (
            ("1 child", children == 1), ("2 children", children == 2), ("3 children or more", children > 2),
        )
    }  # fmt: skip
    kinds |= {
        "parent under 35": age < 35,
        "parent of 35 to 44": (age >= 35) & (age < 45),
        "parent of 45 or over": age >= 45,
    }
    part, supplement, baby = months["af_taux_modulation"][-1], months["cf"][-1], months["paje_base"][-1]
    full = np.isin(months["ars"][-1].round(1), [*_whole_amounts()])
    own = {
        "af": {
            "under the 1st ceiling": part > 0.75, "between the ceilings": (part > 0.3) & (part < 0.75),
            "over the 2nd ceiling": part < 0.3, "more for a child of 14": months["af_majoration"][-1] > 0,
            "nothing more for age": months["af_majoration"][-1] <= 0,
        },
        "cf": {
            "higher amount": supplement > 173, "amount": np.abs(supplement - 172.08) < 0.05,
            "reduced amount": supplement < 172,
        },
        "ars": {"full amount": full, "reduced amount": ~full},
        "ab": {"full amount": baby > 100, "half amount": baby < 100},
    }  # fmt: skip
    figures = {}
    for benefit, of_month in amounts.items():
        figures[benefit, "families"] = float(((of_month > 0) @ weights).mean() / 1e3)
        figures[benefit, "spending"] = float((of_month @ weights).sum() / 1e6)
        paid = np.where(of_month[-1] > 0, weights, 0.0)
        for groups in GROUPS[benefit]:
            counts = {name: float(paid[(kinds | own[benefit])[name]].sum()) for name in groups}
            for name, count in counts.items():
                figures[benefit, name] = 100 * count / sum(counts.values())
    return figures


def _whole_amounts() -> Iterator[float]:
    """Give each amount of the allocation de rentrée scolaire that is not reduced, for 1 to 6 children."""
    each = [share * 413.16 for share in (0.8972, 0.9467, 0.9795)]
    for first in range(7):
        for second in range(7 - first):
            for third in range(7 - first - second):
                yield round(first * each[0] + second * each[1] + third * each[2], 1)


def in_december(table: pa.Table, months: Mapping[str, np.ndarray]) -> Iterator[tuple[str, float, float]]:
    """Give the families paid the allocations familiales in December, by kind: ours, then the published ones.

    The CNAF gives the kinds for its own offices alone. They are raised here to every scheme, by the ratio of
    the two totals of the year (``ben_tr_nat``): this supposes that the others pay the same kinds of families.
    """
    raised = 4798.835 / 4639.434
    paid = np.where(months["af"][-1] > 0, household_weights(table), 0.0) / 1e3
    couple, children = np.asarray(table["family_type"]) != "one parent", months["af_nbenf"][-1].round()
    with PUBLISHED.open(encoding="utf-8") as file:
        theirs = {
            row["group"]: raised * float(row["families_thousand"])
            for row in csv.DictReader(file)
            if (row["benefit"], row["file"]) == ("af", "s_sitfam_d_dep")
        }
    for name, labels in FROM_TWO.items():
        who = couple if name.startswith("couple") else ~couple
        many = children == 2 if "2 children" in name else children > 2
        yield name, float(paid[who & many].sum()), sum(theirs.pop(label) for label in labels)
    # The source does not say who they are. Parents who share their children may be among them
    yield "fewer than 2 dependent children", float(paid[children < 2].sum()), sum(theirs.values())


def two_reforms(table: pa.Table) -> Iterator[tuple[str, float, float]]:
    """Give what two reforms add to their benefit, in %: ours, then with the published figures.

    The CNAF gives the money by ceiling for the first benefit, and the families by amount for the second one:
    enough to compute both by hand. It says if a change in % can be trusted when the totals cannot.
    """
    with PUBLISHED.open(encoding="utf-8") as file:
        rows = [row for row in csv.DictReader(file) if row["date"] == "2019-12"]
    money = {row["group"]: float(row["eur_million"]) for row in rows if row["file"] == "af_s_tx_dep"}
    half, quarter = money["Tranche 2"], money["Tranche 3"] + money["Tranche 3 pour ressources inconnues"]
    whole = 100 * (half + 3 * quarter) / sum(money.values())
    higher = next(row for row in rows if row["group"] == "CF avec majoration du montant")
    supplement = sum(float(row["eur_million"]) for row in rows
                     if (row["benefit"], row["file"]) == ("cf", "s_sitfam_d_dep"))  # fmt: skip
    raised = 10 * float(higher["families_thousand"]) / 1e3 * 0.6248 * 413.16 / supplement
    adapter, weights = create_adapter(), household_weights(table)
    law = adapter.family_benefits(table)
    for name, benefit, changes, published in (
        ("first benefit in full at every income", 0, {"allowance_over_1": 1, "allowance_over_2": 1}, whole),
        ("10% more for the higher amount of the second", 1, {"supplement_high": 1.1 * 0.6248}, raised),
    ):
        column = BENEFITS[benefit].column
        after = adapter.family_benefits(table, FamilyBenefitsParameters(changes=changes))
        ours = np.asarray(after[column]) @ weights / (np.asarray(law[column]) @ weights) - 1
        yield name, 100 * float(ours), published


def known_errors(table: pa.Table, months: Mapping[str, np.ndarray]) -> dict[str, float]:
    """Measure what OpenFisca pays otherwise than the law: too much for a baby, not enough for twins."""
    weights = household_weights(table)
    base = np.array([411.92] * 3 + [413.16] * 9)[:, None]
    # For a child born before April 2018, the official amount is 185.54 EUR
    given, baby = 0.4595 * base, months["paje_base"]
    whole, half = np.abs(baby - given) < 0.02, np.abs(baby - given / 2) < 0.02
    excess = np.where(whole, given - 185.54, 0) + np.where(half, (given - 185.54) / 2, 0)
    # Years of age as the law counts them, from the month after the birthday: born on the 15th
    born = np.stack([np.asarray(table[f"born_{child}"]) for child in range(1, 7)])
    month = np.stack([np.asarray(table[f"month_{child}"]) for child in range(1, 7)])
    lost_right = np.stack([np.asarray(table[f"child_work_{child}"]) for child in range(1, 7)]) == 2
    lost, families = 0.0, 0.0
    for rank, monthly_base in enumerate(base[:, 0]):
        old = (2019 - born) * 12 + rank + 1 - month - 1  # full months on the 1st of the month
        ages = np.where((born > 0) & ~lost_right & (old >= 0), old // 12, -1)
        counted = (ages >= 0) & (ages < 20)
        two = (counted.sum(axis=0) == 2) & (months["af_nbenf"][rank].round() == 2)
        oldest = np.where(counted, ages, -1).max(axis=0)
        twins = two & (oldest >= 14) & (np.where(counted, ages, 99).min(axis=0) == oldest)
        twins &= (months["af"][rank] > 0) & (months["af_majoration"][rank] <= 0)
        lost += float((weights * twins) @ months["af_taux_modulation"][rank]) * 0.16 * monthly_base
        families = float(weights[twins].sum())
    return {
        "baby_families_december": float(weights[whole[-1] | half[-1]].sum()),
        "baby_million_eur": float((excess @ weights).sum() / 1e6),
        "twins_families_december": families,
        "twins_million_eur": float(lost / 1e6),
    }


def read_families() -> pa.Table:
    if not (POPULATION / "data.parquet").exists():
        sys.exit(
            "fr-families-2019 is not in the repository. Build it from examples/populations: "
            "fr_families_2019_inputs.py FOLDER, then fr_families_2019.py"
        )
    return read_table(POPULATION / "data.parquet").households


def main() -> None:
    from report import Figure, write

    table = read_families()
    months = by_month(table)
    central, expected = obtained(table, months), published()
    # The same amounts as a run of ReformLab
    run = create_adapter().family_benefits(table)
    weights = household_weights(table)
    for benefit, one in zip(TOTALS, BENEFITS, strict=True):
        spent = float(np.asarray(run[one.column]) @ weights) / 1e6
        assert abs(spent / central[benefit, "spending"] - 1) < 1e-4, (benefit, spent)
    every = {"central": central} | {
        variant.name: obtained(made_again(table, POPULATION / variant.data))
        for variant in load_variants(POPULATION / SENSITIVITY_FILE)
    }
    figures = []
    for key, line in expected.items():
        gap, share = central[key] - line.published, line.unit.startswith("%")
        within = abs(gap) <= line.tolerance
        said = f"{gap:+.1f} points" if share else f"{gap / line.published:+.1%}"
        allowed = f"{line.tolerance:.0f} points" if share else f"{line.tolerance / line.published:.0%}"
        ends = sorted((other[key], name) for name, other in every.items())
        (low, with_low), (high, with_high) = ends[0], ends[-1]
        figures.append(
            Figure(
                f"{NAMES[line.benefit]}: {line.group}, {line.unit}",
                line.published,
                central[key],
                1,
                f"CNAF; {said}, {'within' if within else '**out of**'} the tolerance of {allowed}; "
                f"range {low:.1f} ({with_low}) to {high:.1f} ({with_high})",
            )
        )
    write(
        HERE / "result.md",
        "French family benefits of 2019: ours against the figures of the CNAF",
        POPULATION / "data.parquet",
        "ReformLab, with OpenFisca and the law of 2019, before the CRDS",
        figures,
    )
    print("\nOn one date, outside the judgement: thousand families, then million EUR in the month")
    for name in ("af", "cf", "paje_base"):
        for month in (5, 11):
            paid = months[name][month]
            print(f"{name}, {MONTHS[month]}: {(paid > 0) @ weights / 1e3:.1f}, {paid @ weights / 1e6:.1f}")
    print("\nAllocations familiales in December, thousand families: ours, then the CNAF")
    for group, ours, theirs in in_december(table, months):
        print(f"{group}: {ours:.1f}, {theirs:.1f}")
    print("\nWhat two reforms add to their benefit, in %: ours, then with the published figures")
    for reform, ours, theirs in two_reforms(table):
        print(f"{reform}: {ours:.2f}, {theirs:.2f}")
    print(known_errors(table, months))


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    main()
