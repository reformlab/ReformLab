# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Build ``fr-foyers-2019``: the tax households of France with their incomes of 2019.

1. The census of 2020 gives the types of tax households (``census_2020_tax_households.py``).
2. The deciles of declared income by type of home (INSEE) spread each type over a grid of incomes.
3. OpenFisca gives the reference tax income and the tax of each row.
4. The weights are the closest to those of steps 1 and 2 that give the published numbers of tax
   households by income (IRCOM) and by family situation (declarations 2042).
5. Each row is split between those who have a tax reduction, or live overseas, and the others.

The published income tax is never an input: it is a check. Sources, method and limits:
``data/populations/fr-foyers-2019/_sources.md``.

Run: ``uv run python examples/populations/fr_foyers_2019.py``. No download, about four minutes.
"""

from __future__ import annotations

import runpy
import sys
from importlib.metadata import version
from pathlib import Path
from statistics import NormalDist
from typing import Any, NamedTuple

import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
from french_figures import INSEE_LICENCE, POPULATIONS, write_variants
from openfisca_france import CountryTaxBenefitSystem

from reformlab.computation.types import PopulationData
from reformlab.data.weights import WEIGHT_COLUMN
from reformlab.governance.hashing import hash_file
from reformlab.interfaces.api import create_adapter
from reformlab.population.synthesis import (
    Assumption,
    Check,
    Recipe,
    Source,
    Step,
    calibrate,
    write_population,
)
from reformlab.templates.tax_benefit import INCOME_YEAR

ID = "fr-foyers-2019"
FOLDER = POPULATIONS / ID
STUDY = Path(__file__).resolve().parents[2] / "validation" / "income_tax_2020" / "study.py"
STEP = 250  # EUR between two incomes, up to 50,000
RARE = 5000  # a type with fewer tax households is left to the others: 0.5 % of them in all
INPUTS = (
    "census_2020", "published_by_income", "published_declarations", "published_deciles",
    "published_gifts", "published_overseas",
)  # fmt: skip

Columns = dict[str, np.ndarray]


def _read(name: str) -> Columns:
    table = pa_csv.read_csv(FOLDER / f"{name}.csv")
    return {column: np.array(table[column].to_pylist()) for column in table.column_names}


CENSUS, BY_INCOME, _BOXES, _DECILES, GIFTS, OVERSEAS = map(_read, INPUTS)
DECILES = {
    home: np.array([_DECILES[f"d{tenth}"][row] for tenth in range(1, 10)])
    for row, home in enumerate(_DECILES["home"])
}
# The brackets of income of the publication, those above 100,000 EUR together
BRACKETS = OVERSEAS["from_eur"]
RICH = BY_INCOME["from_eur"] >= BRACKETS[-1]


def declared(*boxes: str, unit: str = "tax households") -> float:
    """Add up what these boxes of the declarations count: tax households, children or EUR."""
    return float(_BOXES["value"][np.isin(_BOXES["box"], boxes) & (_BOXES["unit"] == unit)].sum())


# Capital income at the flat tax of 12.8 %: in the reference tax income, not in the scale
FLAT_TAX_INCOME = declared("2DC", "2FU", "2TS", "2TR", "2TT", "2TQ", "2GO", "3VG", "3UA", unit="EUR")


class Choices(NamedTuple):
    """The assumptions that the range of results changes, one at a time."""

    incomes_by_home: bool = True
    flat_tax_income: float = 1.0  # times the published amount
    reductions: bool = True


def bracket_of(amounts: np.ndarray, limits: np.ndarray = BRACKETS) -> np.ndarray:
    """Return the bracket of each amount: above its limit, up to the next one."""
    return np.maximum(np.searchsorted(limits, amounts) - 1, 0)


def by_bracket(column: str) -> np.ndarray:
    """Add up a column of the publication by income in the eight brackets."""
    return np.bincount(bracket_of(BY_INCOME["from_eur"] + 1), BY_INCOME[column])


# ---------------------------------------------------------------- types and incomes


def income_cells() -> tuple[np.ndarray, np.ndarray]:
    """Return the limits of the cells of income, and the income taken in each.

    Above 100,000 EUR, the cells are the brackets of the publication, at their mean income.
    """
    limits = np.r_[np.arange(0, 50_000, STEP), np.arange(50_000, 100_001, 2_500)]
    means = 1000 * BY_INCOME["income_thousand_eur"][RICH] / BY_INCOME["tax_households"][RICH]
    return limits, np.r_[(limits[1:] + limits[:-1]) / 2, means]


def share_below(amounts: np.ndarray, deciles: np.ndarray) -> np.ndarray:
    """Return the share of the households below each amount, from the nine deciles.

    From one decile to the next, the logarithm of income is a straight line of the normal score.
    """
    score = np.array([NormalDist().inv_cdf(tenth / 10) for tenth in range(1, 10)])
    known, wanted = np.log(deciles), np.log(np.maximum(amounts, 1))
    line = np.clip(np.searchsorted(known, wanted) - 1, 0, 7)
    slope = np.diff(score) / np.diff(known)
    return np.array([NormalDist().cdf(z) for z in score[line] + (wanted - known[line]) * slope[line]])


def types_by_income(choices: Choices) -> tuple[Columns, np.ndarray]:
    """Return the types that the income tax tells apart, and their number in each cell of income."""
    limits, middles = income_cells()
    rich = BY_INCOME["tax_households"][RICH] / BY_INCOME["tax_households"][RICH].sum()
    home = CENSUS["home"]
    like = {"with parents": "man alone", "institution": "aged 75 or more"}
    no_income = np.isin(home, list(like)) & (CENSUS["works"] == 0) & (CENSUS["pension"] == 0)
    number = np.zeros((len(home), len(middles)))
    for row, count in enumerate(CENSUS["tax_households"]):
        if no_income[row]:  # under 10,000 EUR, evenly
            number[row, : 10_000 // STEP] = count * STEP / 10_000
            continue
        deciles = DECILES[like.get(home[row], home[row]) if choices.incomes_by_home else "all"]
        # These deciles are by consumption unit, and before the allowance of 10 %
        below = share_below(limits / 0.9 / CENSUS["consumption_units"][row], deciles)
        below[0] = 0
        number[row] = count * np.r_[np.diff(below), (1 - below[-1]) * rich]

    persons = ("children", "adult_children", "over_65", "over_75", "pension", "works")
    seen = {name: CENSUS[name] for name in persons}
    seen |= {name: CENSUS["situation"] == name for name in ("couple", "widowed")}
    seen["alone"] = np.isin(home, ("man alone", "woman alone"))
    seen["one_parent"] = (
        (home == "one parent") & ~seen["couple"] & (seen["children"] + seen["adult_children"] > 0)
    )
    types, place = np.unique(np.column_stack(list(seen.values())).astype(int), axis=0, return_inverse=True)
    grouped = np.zeros((len(types), len(middles)))
    np.add.at(grouped, place.ravel(), number)
    common = grouped.sum(axis=1) >= RARE
    return dict(zip(seen, types[common].T, strict=True)), grouped[common]


def rows_of(types: Columns, number: np.ndarray) -> tuple[Columns, np.ndarray]:
    """Return one row per type, box that changes the parts, and cell of income, with its number.

    The census does not see these boxes. Those who may tick one do it as often as the
    declarations say, at all incomes.
    """
    one = types["couple"] == 0
    no_child = types["children"] + types["adult_children"] == 0
    may_tick = {
        "T": (types["one_parent"] == 1, declared("0BT")),
        "L": (one & no_child & (types["alone"] == 1), declared("0AL")),
        "W": (one & no_child & (types["over_75"] == 1), declared("0AW")),
        "S": (~one & (types["over_75"] == 1), declared("0AS")),
        "P": (np.ones(len(one), dtype=bool), declared("0AP", "0AF")),
        "shared": (types["children"] > 0, declared("0CH")),  # children in shared custody
    }
    ticked = [("none", np.arange(len(one)), 1.0)]
    for box, (who, total) in may_tick.items():
        ticked.append((box, np.flatnonzero(who), total / number[who].sum()))
    kind = np.concatenate([np.repeat(who, number.shape[1]) for _, who, _ in ticked])
    rows = {name: values[kind] for name, values in types.items()}
    rows["cell"] = np.tile(np.arange(number.shape[1]), len(kind) // number.shape[1])
    rows["box"] = np.concatenate([np.repeat(box, len(who) * number.shape[1]) for box, who, _ in ticked])
    weights = np.concatenate([(number[who] * share).ravel() for _, who, share in ticked])
    kept = weights > 0.001
    return {name: values[kept] for name, values in rows.items()}, weights[kept]


def tax_households(rows: Columns, choices: Choices, law: Any) -> pa.Table:
    """Return the table that ReformLab reads, with the wages or pensions that give each income."""
    income = income_cells()[1][rows["cell"]]
    # Capital income is known in total. A bracket has its part of what is neither wage nor pension
    earned = 0.9 * (by_bracket("wages_thousand_eur") + by_bracket("pensions_thousand_eur"))
    total = by_bracket("income_thousand_eur")
    other = np.maximum(total - earned, 0)
    capital = choices.flat_tax_income * FLAT_TAX_INCOME / 1000 * other / other.sum() / total
    flat = income * capital[bracket_of(income)]

    rules = law.impot_revenu.calcul_revenus_imposables
    old = rules.abat_rni.contribuable_age_invalide  # allowance for each declarant over 65, in two steps
    (_, first, second), (larger, smaller, _) = old.thresholds, old.amounts
    after_65 = [income - flat + amount * rows["over_65"] for amount in (larger, smaller)]
    net = np.select([after_65[0] <= first, after_65[1] <= second], after_65, income - flat)

    persons = 1 + rows["couple"]
    retired = (rows["pension"] == 1) & ((rows["works"] == 0) | (rows["over_65"] > 0))
    each, wage, pension = net / persons, rules.deductions.abatpro, rules.deductions.abatpen
    # The allowance is 10 % of the amount declared, so a ninth of what remains
    wages = each + np.clip(each / 9, wage.min, wage.max)
    pensions = each + np.clip(each / 9, pension.min, pension.max / persons)
    shared = rows["box"] == "shared"
    schools = law.impot_revenu.calcul_reductions_impots.enfants_scolarises
    child = (
        schools.college * declared("7EA", unit="children") + schools.lycee * declared("7EC", unit="children")
    ) / declared("0CF", unit="children")
    adult = schools.universite * declared("7EF", unit="children") / declared("0DJ", unit="children")
    school = child * rows["children"] * np.where(shared, 0.5, 1) + adult * rows["adult_children"]
    return pa.table(
        {
            "income": income,  # until OpenFisca gives the exact one
            "tax_parts": persons,
            "situation": np.where(rows["couple"], "couple", np.where(rows["widowed"], "widowed", "single")),
            "over_65": rows["over_65"],
            "children": np.where(shared, 0, rows["children"]),
            "shared_children": np.where(shared, rows["children"], 0),
            "adult_children": rows["adult_children"],
            "half_part_box": np.where(shared, "none", rows["box"]),
            "wages": np.where(retired, 0, persons * wages).round(),
            "pensions": np.where(retired, persons * pensions, 0).round(),
            "flat_tax_income": flat.round(),
            "school_reduction": school.round() if choices.reductions else np.zeros(len(income)),
        }
    )


# ---------------------------------------------------------------- weights


def published_totals(rows: Columns, table: pa.Table) -> tuple[np.ndarray, np.ndarray]:
    """Return what each row counts for in the published totals, and these totals."""
    income, limits = table["income"].to_numpy(), BY_INCOME["from_eur"]
    detailed, bracket = bracket_of(income, limits), bracket_of(income)
    shared = rows["box"] == "shared"
    lines: list[tuple[np.ndarray, float]] = []
    for i, count in enumerate(BY_INCOME["tax_households"]):
        lines.append((detailed == i, count))
        if not RICH[i]:
            lines.append(((detailed == i) * income, 1000 * BY_INCOME["income_thousand_eur"][i]))
    for name, source in (("works", "with_wages"), ("pension", "with_pensions")):
        lines += [((bracket == i) & (rows[name] == 1), n) for i, n in enumerate(by_bracket(source))]
    lines += [
        (rows["couple"], declared("0AM", "0AO")),
        (rows["widowed"], declared("0AV")),
        ((rows["children"] > 0) & ~shared, declared("0CF")),
        (rows["children"] * ~shared, declared("0CF", unit="children")),
        (shared, declared("0CH")),
        (rows["children"] * shared, declared("0CH", unit="children")),
        (rows["adult_children"] > 0, declared("0DJ")),
        (rows["adult_children"], declared("0DJ", unit="children")),
        (rows["box"] == "T", declared("0BT")),
        (rows["box"] == "L", declared("0AL")),
        (rows["box"] == "W", declared("0AW")),
        (rows["box"] == "S", declared("0AS")),
        (rows["box"] == "P", declared("0AP", "0AF")),
    ]
    amounts, totals = zip(*lines, strict=True)
    return np.array(amounts, dtype=float), np.array(totals, dtype=float)


def split_by_reduction(
    table: pa.Table, rows: Columns, weights: np.ndarray, tax: np.ndarray, law: Any
) -> tuple[pa.Table, np.ndarray]:
    """Split each row between those with a gift, a care home or a home overseas, and the others.

    Nobody has two of them. The totals of the weights do not move.
    """
    income = table["income"].to_numpy()
    bracket = bracket_of(income)
    taxable = bracket_of(income - table["flat_tax_income"].to_numpy(), GIFTS["from_eur"])
    care = (rows["pension"] == 1) & (rows["over_75"] == 1)
    ceiling = law.impot_revenu.calcul_reductions_impots.accueil_dans_etablissement_personnes_agees.plafond
    # The column that the case fills, its value, and the share of the row that has it
    cases: list[tuple[str, Any, np.ndarray]] = [
        ("gifts", GIFTS["mean_gift_eur"][taxable], np.where(tax > 0, GIFTS["donors_pct"][taxable] / 100, 0)),
        ("care_home", ceiling, care * declared("7CD") / weights[care].sum()),
    ]
    for rate in (30, 40):
        living = OVERSEAS[f"reduction_{rate}"] / by_bracket("tax_households")
        cases.append(("overseas_reduction", rate, living[bracket]))
    others = 1 - sum(share for *_, share in cases)
    names = dict.fromkeys(name for name, *_ in cases)
    parts, counts = [], []
    for name, value, share in [("", 0, others), *cases]:
        part = table
        for column in names:
            filled = np.broadcast_to(value if column == name else 0, len(income)).astype(np.int32)
            part = part.append_column(column, pa.array(filled))
        parts.append(part)
        counts.append(weights * share)
    return pa.concat_tables(parts), np.concatenate(counts)


def make(choices: Choices = Choices()) -> pa.Table:
    """Return the tax households made with these assumptions."""
    law = CountryTaxBenefitSystem().parameters(f"{INCOME_YEAR}-01-01")
    rows, start = rows_of(*types_by_income(choices))
    table = tax_households(rows, choices, law)
    today = create_adapter().income_tax(table)
    for name in ("income", "tax_parts"):
        table = table.set_column(table.column_names.index(name), name, today[name])
    weights = calibrate(start, *published_totals(rows, table))
    if choices.reductions:
        table, weights = split_by_reduction(table, rows, weights, today["income_tax"].to_numpy(), law)
    # Whole tax households: a row that stands for less than a half of one is left out
    weights = weights.round().astype(np.int32)
    table = table.filter(pa.array(weights > 0))
    ids = pa.array(np.arange(1, table.num_rows + 1, dtype=np.int32))
    table = table.add_column(0, WEIGHT_COLUMN, pa.array(weights[weights > 0]))
    return table.add_column(0, "household_id", ids)


# ---------------------------------------------------------------- recipe

_DATA = "https://static.data.gouv.fr/resources"
_READ = "2026-12-30"
_NO_DATE = "not given"
SOURCES = [
    Source(
        "C",
        "INSEE, recensement de la population 2020, individus localisés au canton-ou-ville",
        "https://www.insee.fr/fr/statistiques/7706119",
        "2023-10-24",
        _READ,
        INSEE_LICENCE,
        f"{_DATA}/recensement-de-la-population-fichiers-detail-individus-localises-au-canton-ou-ville-2020-1/"
        "20231023-122841/fd-indcvi-2020.parquet",
        "f6f79f42b3d27b5e2fd94addafd5473354f6260c80e3829780737769a6fddc38",
    ),
    Source(
        "I",
        "DGFiP, l'impôt sur le revenu par collectivité territoriale (Ircom), revenus de 2019",
        "https://www.data.gouv.fr/datasets/limpot-sur-le-revenu-par-collectivite-territoriale-ircom",
        "2021-12-27",
        _READ,
        "Licence Ouverte",
        f"{_DATA}/l-impot-sur-le-revenu-par-collectivite-territoriale/20211227-172005/"
        "ircom-2020-revenus-2019.zip",
        "8e6276aeb4ff59e92c68183d719003e7578ca0f8c0ac83f5b2b32452d9a998df",
    ),
    Source(
        "D",
        "DGFiP, l'impôt sur le revenu, les déclarations nationales : cases de la 2042, revenus de 2019",
        "https://www.data.gouv.fr/datasets/limpot-sur-le-revenu-les-declarations-nationales",
        _NO_DATE,
        _READ,
        "not given for this file. The portal data.economie.gouv.fr writes at the foot of its pages: « Sauf "
        "indication contraire, tout le contenu de ce site est disponible sous Licence Ouverte 2.0 »",
        "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/ir-declarations-2042-nat/exports/"
        "csv?use_labels=true",
        "e984973355e0a27ede6d9f9a2b6880ebb3ca552bfb72ed589d761a47cf697e82",
    ),
    Source(
        "F",
        "INSEE, Filosofi 2019, déciles du revenu déclaré par unité de consommation, France métropolitaine",
        "https://www.insee.fr/fr/statistiques/6036907",
        _NO_DATE,
        _READ,
        INSEE_LICENCE,
        "https://www.insee.fr/fr/statistiques/fichier/6036907/indic-struct-distrib-revenu-2019-SUPRA_csv.zip",
        "8d22206f90f9d624e9402940d51fdfa2a6bbbe771b151fc276fe623219dca052",
    ),
    Source(
        "G",
        "Recherches & Solidarités, La générosité des Français, tableau 4, page 8 (chiffres de la DGFiP)",
        "https://www.carenews.com/sites/default/files/2021-01/La-generosite-17-11-2020.pdf",
        "2020-11-17",
        _READ,
        "not given: six percentages and six means are copied",
        None,
        "040d5b9aea86457beea71aaf2bf013eeb54cd0e677bf31b7ff87b1ef0f1b91c6",
    ),
    Source(
        "O",
        f"OpenFisca-France {version('openfisca-france')}: allowances and tax reductions of the law for the "
        "incomes of 2019",
        "https://github.com/openfisca/openfisca-france",
        _NO_DATE,
        _READ,
        "AGPL-3.0",
    ),
    Source(
        "S",
        "Sénat, rapport général n° 140 (2019-2020), tome II, article 2. Only to compare the results",
        "https://www.senat.fr/rap/l19-140-21-1/l19-140-21-1_mono.html",
        "2019-11-21",
        _READ,
        "not given: the figures are quoted",
    ),
]

# The range of the results: each file is the population made again with another assumption
VARIANTS = {
    "same_incomes": (
        Choices(incomes_by_home=False),
        "Same incomes by consumption unit in every type of home",
        "F, all households together",
    ),
    "no_flat_tax_income": (
        Choices(flat_tax_income=0.0),
        "No capital income at the flat tax: all incomes are in the scale",
        "assumption, instead of the amount of D",
    ),
    "twice_flat_tax_income": (
        Choices(flat_tax_income=2.0),
        "Twice as much capital income at the flat tax",
        "assumption, instead of the amount of D",
    ),
    "no_reductions": (
        Choices(reductions=False),
        "No tax reduction, and nobody overseas",
        "assumption, instead of D, G and I",
    ),
}

ASSUMPTIONS = [
    Assumption(
        "incomes_by_home",
        "How incomes are spread within a type of tax household",
        "nine deciles by type of home",
        "EUR a year by consumption unit",
        "to the same nine deciles for every home: variant same_incomes",
        source="F",
        assumption="The deciles are those of homes, not of tax households. Those who live with their parents "
        "have the incomes of a man alone, those in an institution those of a home aged 75 or more. Above "
        "100,000 EUR, every type is spread as I spreads all tax households.",
    ),
    Assumption(
        "no_income",
        "Tax households without work or pension, with their parents or in an institution",
        "under 10,000, evenly",
        "EUR a year",
        "0 to 10,000; the number in this bracket is then the published one",
        assumption="No open source gives their income.",
    ),
    Assumption(
        "who_declares_with_whom",
        "Adult children who may be on the declaration of their parents",
        "all of them, then calibrated on the published number",
        "",
        "1.88 million published (D); not tested otherwise",
        source="C for who lives with whom, D for the number",
        assumption="The census does not say who declares with whom. Two partners without marriage or PACS "
        "are two tax households, and the children go with the first.",
    ),
    Assumption(
        "half_parts",
        "Boxes L, P, S, T and W, and children in shared custody",
        "as often at all incomes",
        "",
        "not tested: no open source gives them by income",
        source="D for their number",
        assumption="Only those who may tick a box have it: one parent for T, a person alone for L, a "
        "declarant aged over 75 for S and W, anyone for P.",
    ),
    Assumption(
        "flat_tax_income",
        "Capital income at the flat tax of 12.8 %",
        round(FLAT_TAX_INCOME / 1e9, 1),
        "billion EUR",
        "0 to 2 times: variants no_flat_tax_income and twice_flat_tax_income",
        source="D, boxes 2DC, 2FU, 2TS, 2TR, 2TT, 2TQ, 2GO, 3VG and 3UA",
        assumption="Each bracket has it in proportion to what is neither wage nor pension in I. Those who "
        "choose the scale instead are not told apart.",
    ),
    Assumption(
        "one_income",
        "A tax household has wages or pensions, not both",
        "pensions if a declarant is retired, and nobody works or one is over 65",
        "",
        "not tested",
        assumption="Income from self-employment, rents or unemployment is counted with the wages, with the "
        "same allowance of 10 %.",
    ),
    Assumption(
        "gifts",
        "Tax households that pay the tax and give",
        [float(share) for share in GIFTS["donors_pct"]],
        "% by bracket of taxable income",
        "0 (variant no_reductions) to these shares",
        source="G, table 4",
        assumption="Each gives the mean gift of the bracket. All gifts reduce the tax by 66 %, while a sixth "
        "of the amounts has 75 %. The number of donors is 14 % above that of G, pages 4 and 8.",
    ),
    Assumption(
        "care_home",
        "Tax households that pay a care home",
        declared("7CD"),
        "tax households",
        "0 (variant no_reductions) to this number",
        source="D, box 7CD",
        assumption="As often at all incomes among the retired with a declarant aged 75 or more. Each pays "
        "the most that counts, 10,000 EUR: the mean cost of D is 18,600 EUR.",
    ),
    Assumption(
        "schools",
        "Tax reduction for children at school",
        "the mean by child under 18, and by adult child",
        "",
        "0 (variant no_reductions) to this mean",
        source="D, boxes 7EA, 7EC and 7EF, and O for 61, 153 and 183 EUR",
        assumption="The same for every child, whatever their age.",
    ),
    Assumption(
        "overseas",
        "Tax households overseas, whose tax is 30 or 40 % lower",
        [int(OVERSEAS[f"reduction_{rate}"].sum()) for rate in (30, 40)],
        "tax households",
        "0 (variant no_reductions) to these numbers",
        source="I, file of the communes",
        assumption="The same families as in the whole country in each bracket of income.",
    ),
    Assumption(
        "left_out",
        "Other tax reductions: homes to let, shares of small firms, support after a divorce",
        "none",
        "",
        "not tested. With them, the cost of a tax cut would be lower",
        assumption="No open source gives them by income. Nobody has two reductions among gifts, care home "
        "and overseas. Tax credits are paid back even without tax: they do not change what a reform gives.",
    ),
]

WARNINGS = [
    "One row is a type of tax household, the persons on one declaration, not a household: two partners "
    "without marriage or PACS count twice, a student on the declaration of their parents does not count.",
    "income is the reference tax income. There are no benefits, and no tax credits.",
    "How income depends on the family is estimated, not observed: do not conclude on a reform that aims at "
    "families with high incomes.",
    "The losers that a tax cut shows are not real: 0.2 % of the tax households with the cut of 2020. They "
    "come from an assumption. Everybody has some capital income at the flat tax here, while the declarations "
    "(D) count 9.3 million tax households with interest and 8.9 with dividends, out of 39.3. Without this "
    "income, nobody loses more than 1 EUR.",
]


def checks_of(table: pa.Table) -> list[Check]:
    """Compare the tax of 2019, and the tax cut of 2020, with what was published."""
    study = runpy.run_path(str(STUDY))
    obtained = study["main_figures"](study["results"](PopulationData.from_table(table), create_adapter()))
    texts = {
        "taxed_under_15000": (
            "With a tax to pay, income under 15,000 EUR",
            "With wages or pensions alone, the law asks for nothing at these incomes: the publication does "
            "not say who pays. This error and the next one offset each other: the total is only 1.3 % lower.",
        ),
        "taxed_30000_50000": (
            "With a tax to pay, income from 30,000 to 50,000 EUR",
            "Everybody pays. Ours is before tax credits, and the published number after them.",
        ),
        "income_tax": (
            "Income tax",
            "Not the same amount: ours is before tax credits, and the published one after them. Half of the "
            "gap, 9.1 of 18.9 billion EUR, comes from incomes above 100,000 EUR: it would take credits of "
            "about 10,000 EUR for each of them, which nothing proves.",
        ),
        "cost": (
            "Cost of the tax cut of 2020",
            "Within the tolerance only with both tax reductions, for care homes and for homes overseas, "
            "whose split by income and family is an assumption: 10.1 % above without one, 10.8 % without "
            "both.",
        ),
        "winners": ("Tax households that gain from it", ""),
        "mean_gain": ("Mean gain of these tax households", ""),
    }
    published = {row["key"]: row for row in pa_csv.read_csv(FOLDER / "published_results.csv").to_pylist()}
    return [
        Check(
            name,
            round(float(obtained[key]), 3),
            **{column: published[key][column] for column in ("unit", "source", "tolerance")},
            published=published[key]["value"],
            explanation=explanation,
        )
        for key, (name, explanation) in texts.items()
    ]


def recipe_of(table: pa.Table, folder: Path) -> Recipe:
    """Say how the population was made. The files of the range are already in the folder."""
    types, number = types_by_income(Choices())
    return Recipe(
        id=ID,
        title="French tax households, 2019",
        description="The tax households of France, overseas included, by situation, children and income. "
        "Made for reforms of the income tax: each row says what is declared, and OpenFisca computes the tax. "
        "Built from tables published by INSEE and DGFiP and from the census, without any tax file.",
        years=[INCOME_YEAR],
        sources=SOURCES,
        steps=[
            Step(
                "read the published figures",
                "The census (C) is reduced once by census_2020_tax_households.py. The figures of I, D, F and "
                "G are copied in small files next to the population, so nothing is downloaded.",
                {f"SHA-256 of {name}.csv": hash_file(FOLDER / f"{name}.csv") for name in INPUTS},
            ),
            Step(
                "spread each type over incomes",
                f"The deciles of F give the share of each type in cells of {STEP} EUR up to 50,000, 2,500 "
                "up to 100,000, then the brackets of I. Types that the income tax does not tell apart are "
                f"put together, and those with fewer than {RARE} tax households are left to the others.",
                {"types": len(number), "tax households": round(float(number.sum()))},
            ),
            Step(
                "give wages or pensions",
                "The amount that gives the income of the row after the allowances of the law (O). OpenFisca "
                "then computes the reference tax income and the parts.",
                {},
            ),
            Step(
                "calibrate",
                "The weights closest to the first ones that give at once: tax households and income by "
                "bracket, those with wages or pensions (I); couples, widowed persons, children, adult "
                "children, half parts and shared custody (D).",
                {"tax households": int(BY_INCOME["tax_households"].sum())},
            ),
            Step(
                "split by tax reduction",
                "Each row becomes one row without reduction, one with a gift, one with a care home and two "
                "overseas, with the published shares. The totals of the step before do not move.",
                {"lines": table.num_rows},
            ),
            Step(
                "make the population again for the range",
                "The same steps with another assumption: sensitivity.json says which one.",
                {f"SHA-256 of {name}.parquet": hash_file(folder / f"{name}.parquet") for name in VARIANTS},
            ),
        ],
        assumptions=ASSUMPTIONS,
        checks=checks_of(table),
        warnings=WARNINGS,
    )


def main(folder: Path = FOLDER) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, (choices, *_) in VARIANTS.items():
        variant = make(choices)
        # Row numbers one after the other take no place this way
        others = [column for column in variant.column_names if column != "household_id"]
        pq.write_table(
            variant,
            folder / f"{name}.parquet",
            compression="zstd",
            use_dictionary=others,
            column_encoding={"household_id": "DELTA_BINARY_PACKED"},
        )
    write_variants(
        folder,
        [
            {"name": name, "label": label, "source": source, "data": f"{name}.parquet"}
            for name, (_, label, source) in VARIANTS.items()
        ],
    )
    table = make()
    recipe = recipe_of(table, folder)
    write_population(folder, table, recipe)
    print(f"{table.num_rows} types of tax households written to {folder}")
    for check in recipe.checks:
        gap = check.obtained / check.published - 1
        print(f"{check.name:<36} {check.obtained:10.3f} {check.published:10.3f} {check.unit} {gap:+.1%}")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:2]))
