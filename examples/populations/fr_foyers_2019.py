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

Run: ``uv run python examples/populations/fr_foyers_2019.py``. No download, about one minute.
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

from reformlab.computation.tax_households import REFERENCE_INCOME, TAX_HOUSEHOLD
from reformlab.computation.types import PopulationData
from reformlab.data.weights import WEIGHT_COLUMN
from reformlab.governance.hashing import hash_file
from reformlab.interfaces.api import create_adapter
from reformlab.population.synthesis import (
    Assumption,
    Check,
    Figure,
    Recipe,
    Source,
    Step,
    calibrate,
    write_population,
)
from reformlab.templates.tax_benefit import INCOME_YEAR
from reformlab.text import Text, number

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
_NO_DATE = Text("not given", "date non donnée")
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
        Text(
            "not given for this file. The portal data.economie.gouv.fr writes at the foot of its pages: "
            "« Sauf indication contraire, tout le contenu de ce site est disponible sous Licence Ouverte 2.0 "
            "»",
            "non donnée pour ce fichier. Le portail data.economie.gouv.fr écrit au bas de ses pages : "
            "« Sauf indication contraire, tout le contenu de ce site est disponible sous Licence Ouverte 2.0 "
            "»",
        ),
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
        Text(
            "not given: six percentages and six means are copied",
            "non donnée : six pourcentages et six moyennes sont recopiés",
        ),
        None,
        "040d5b9aea86457beea71aaf2bf013eeb54cd0e677bf31b7ff87b1ef0f1b91c6",
    ),
    Source(
        "O",
        Text(
            f"OpenFisca-France {version('openfisca-france')}: allowances and tax reductions of the law for "
            "the incomes of 2019",
            f"OpenFisca-France {version('openfisca-france')} : abattements et réductions d'impôt de la loi "
            "pour les revenus de 2019",
        ),
        "https://github.com/openfisca/openfisca-france",
        _NO_DATE,
        _READ,
        "AGPL-3.0",
    ),
    Source(
        "S",
        Text(
            "Sénat, rapport général n° 140 (2019-2020), tome II, article 2. Only to compare the results",
            "Sénat, rapport général n° 140 (2019-2020), tome II, article 2. Sert seulement à comparer les "
            "résultats",
        ),
        "https://www.senat.fr/rap/l19-140-21-1/l19-140-21-1_mono.html",
        "2019-11-21",
        _READ,
        Text("not given: the figures are quoted", "non donnée : les chiffres sont cités"),
    ),
]

# The range of the results: each file is the population made again with another assumption
_INSTEAD_OF_D = Text("assumption, instead of the amount of D", "hypothèse, à la place du montant de D")
VARIANTS = {
    "same_incomes": (
        Choices(incomes_by_home=False),
        Text(
            "Same incomes by consumption unit in every type of home",
            "Mêmes revenus par unité de consommation, quel que soit le type de ménage",
        ),
        Text("F, all households together", "F, tous ménages confondus"),
    ),
    "no_flat_tax_income": (
        Choices(flat_tax_income=0.0),
        Text(
            "No capital income at the flat tax: all incomes are in the scale",
            "Aucun revenu du capital au prélèvement forfaitaire : tous les revenus sont au barème",
        ),
        _INSTEAD_OF_D,
    ),
    "twice_flat_tax_income": (
        Choices(flat_tax_income=2.0),
        Text(
            "Twice as much capital income at the flat tax",
            "Deux fois plus de revenus du capital au prélèvement forfaitaire",
        ),
        _INSTEAD_OF_D,
    ),
    "no_reductions": (
        Choices(reductions=False),
        Text("No tax reduction, and nobody overseas", "Aucune réduction d'impôt, et personne outre-mer"),
        Text("assumption, instead of D, G and I", "hypothèse, à la place de D, G et I"),
    ),
}

_TAX_HOUSEHOLDS = Text("tax households", "foyers fiscaux")
ASSUMPTIONS = [
    Assumption(
        "incomes_by_home",
        Text(
            "How incomes are spread within a type of tax household",
            "Répartition des revenus entre foyers fiscaux d'un même type",
        ),
        Text("nine deciles by type of home", "neuf déciles par type de ménage"),
        Text("EUR a year by consumption unit", "€ par an et par unité de consommation"),
        Text(
            "to the same nine deciles for every home: variant same_incomes",
            "les mêmes neuf déciles pour tous les ménages (variante same_incomes)",
        ),
        source=Text.same("F"),
        assumption=Text(
            "The deciles are those of homes, not of tax households. Those who live with their parents have "
            "the incomes of a man alone, those in an institution those of a home aged 75 or more. Above "
            "100,000 EUR, every type is spread as I spreads all tax households.",
            "Ces déciles sont ceux des ménages, pas des foyers fiscaux. Ceux qui vivent chez leurs "
            "parents ont les revenus d'un homme seul, et ceux qui vivent en établissement, ceux d'un "
            "ménage de 75 ans ou plus. Au-dessus de 100 000 €, chaque type est réparti comme l'ensemble "
            "des foyers fiscaux dans I.",
        ),
    ),
    Assumption(
        "no_income",
        Text(
            "Tax households without work or pension, with their parents or in an institution",
            "Foyers fiscaux sans emploi ni pension, chez leurs parents ou en établissement",
        ),
        Text("under 10,000, evenly", "moins de 10 000, répartis uniformément"),
        Text("EUR a year", "€ par an"),
        Text(
            "0 to 10,000; the number in this bracket is then the published one",
            "de 0 à 10 000 ; leur nombre dans cette tranche est ensuite celui qui est publié",
        ),
        assumption=Text("No open source gives their income.", "Aucune source ouverte ne donne leur revenu."),
    ),
    Assumption(
        "who_declares_with_whom",
        Text(
            "Adult children who may be on the declaration of their parents",
            "Enfants majeurs qui peuvent être rattachés à la déclaration de leurs parents",
        ),
        Text(
            "all of them, then calibrated on the published number",
            "tous, puis ajustement au nombre publié",
        ),
        None,
        Text(
            "1.88 million published (D); not tested otherwise",
            "non testées : D publie 1,88 million",
        ),
        source=Text(
            "C for who lives with whom, D for the number", "C pour savoir qui vit avec qui, D pour le nombre"
        ),
        assumption=Text(
            "The census does not say who declares with whom. Two partners without marriage or PACS are two "
            "tax households, and the children go with the first.",
            "Le recensement ne dit pas qui déclare avec qui. Deux partenaires ni mariés ni pacsés forment "
            "deux foyers fiscaux, et les enfants vont avec le premier.",
        ),
    ),
    Assumption(
        "half_parts",
        Text(
            "Boxes L, P, S, T and W, and children in shared custody",
            "Cases L, P, S, T et W, et enfants en résidence alternée",
        ),
        Text("as often at all incomes", "la même fréquence à tous les revenus"),
        None,
        Text(
            "not tested: no open source gives them by income",
            "non testées : aucune source ouverte ne donne ces cases par revenu",
        ),
        source=Text("D for their number", "D pour leur nombre"),
        assumption=Text(
            "Only those who may tick a box have it: one parent for T, a person alone for L, a declarant aged "
            "over 75 for S and W, anyone for P.",
            "Seuls ceux qui peuvent cocher une case l'ont : un parent isolé pour T, une personne seule pour "
            "L, un déclarant de plus de 75 ans pour S et W, tout le monde pour P.",
        ),
    ),
    Assumption(
        "flat_tax_income",
        Text(
            "Capital income at the flat tax of 12.8%",
            "Revenus du capital au prélèvement forfaitaire de 12,8 %",
        ),
        round(FLAT_TAX_INCOME / 1e9, 1),
        Text("billion EUR", "milliards d'euros"),
        Text(
            "0 to 2 times: variants no_flat_tax_income and twice_flat_tax_income",
            "de 0 à 2 fois ce montant (variantes no_flat_tax_income et twice_flat_tax_income)",
        ),
        source=Text(
            "D, boxes 2DC, 2FU, 2TS, 2TR, 2TT, 2TQ, 2GO, 3VG and 3UA",
            "D, cases 2DC, 2FU, 2TS, 2TR, 2TT, 2TQ, 2GO, 3VG et 3UA",
        ),
        assumption=Text(
            "They are spread over the brackets of income in proportion to what is neither wage nor "
            "pension in I. Tax households that choose the scale instead are not told apart.",
            "Ils sont répartis entre les tranches de revenu en proportion de ce qui n'est ni salaire ni "
            "pension dans I. Les foyers fiscaux qui choisissent le barème progressif ne sont pas "
            "distingués.",
        ),
    ),
    Assumption(
        "one_income",
        Text(
            "A tax household has wages or pensions, not both",
            "Un foyer fiscal a des salaires ou des pensions, pas les deux",
        ),
        Text(
            "pensions if a declarant is retired, and nobody works or one is over 65",
            "des pensions si l'un des déclarants est retraité, et si aucun ne travaille ou si l'un d'eux "
            "a plus de 65 ans",
        ),
        None,
        Text("not tested", "non testées"),
        assumption=Text(
            "Income from self-employment, rents or unemployment is counted with the wages, with the same "
            "allowance of 10%.",
            "Les revenus des indépendants, les loyers et les allocations de chômage sont comptés avec les "
            "salaires, avec le même abattement de 10 %.",
        ),
    ),
    Assumption(
        "gifts",
        Text("Tax households that pay the tax and give", "Foyers fiscaux imposés qui font un don"),
        [float(share) for share in GIFTS["donors_pct"]],
        Text("% by bracket of taxable income", "% par tranche de revenu imposable"),
        Text("0 (variant no_reductions) to these shares", "de 0 (variante no_reductions) à ces parts"),
        source=Text("G, table 4", "G, tableau 4"),
        assumption=Text(
            "Each gives the mean gift of the bracket. All gifts reduce the tax by 66%, while a sixth of the "
            "amounts has 75%. The number of donors is 14% above that of G, pages 4 and 8.",
            "Chacun donne le montant moyen de sa tranche. Tous les dons ouvrent droit à une réduction de "
            "66 %, alors qu'un sixième des montants a droit à 75 %. Le nombre de donateurs dépasse de 14 % "
            "celui de G, pages 4 et 8.",
        ),
    ),
    Assumption(
        "care_home",
        Text(
            "Tax households that pay a care home",
            "Foyers fiscaux qui paient l'accueil dans un établissement pour personnes dépendantes",
        ),
        declared("7CD"),
        _TAX_HOUSEHOLDS,
        Text("0 (variant no_reductions) to this number", "de 0 (variante no_reductions) à ce nombre"),
        source=Text("D, box 7CD", "D, case 7CD"),
        assumption=Text(
            "As often at all incomes among the retired with a declarant aged 75 or more. Each pays the most "
            "that counts, 10,000 EUR: the mean cost of D is 18,600 EUR.",
            "La même fréquence à tous les revenus, parmi les foyers fiscaux de retraités dont un "
            "déclarant a 75 ans ou plus. Chacun paie le maximum pris en compte, 10 000 € : la dépense "
            "moyenne dans D est de 18 600 €.",
        ),
    ),
    Assumption(
        "schools",
        Text(
            "Tax reduction for children who study",
            "Réduction d'impôt pour les enfants qui poursuivent leurs études",
        ),
        Text(
            "the mean by child under 18, and by adult child",
            "la moyenne par enfant de moins de 18 ans, et par enfant majeur",
        ),
        None,
        Text("0 (variant no_reductions) to this mean", "de 0 (variante no_reductions) à cette moyenne"),
        source=Text(
            "D, boxes 7EA, 7EC and 7EF, and O for 61, 153 and 183 EUR",
            "D, cases 7EA, 7EC et 7EF, et O pour 61, 153 et 183 €",
        ),
        assumption=Text(
            "The same for every child, whatever their age.", "La même pour chaque enfant, quel que soit son "
            "âge."
        ),
    ),
    Assumption(
        "overseas",
        Text(
            "Tax households overseas, whose tax is 30 or 40% lower",
            "Foyers fiscaux d'outre-mer, dont l'impôt est réduit de 30 ou 40 %",
        ),
        [int(OVERSEAS[f"reduction_{rate}"].sum()) for rate in (30, 40)],
        _TAX_HOUSEHOLDS,
        Text("0 (variant no_reductions) to these numbers", "de 0 (variante no_reductions) à ces nombres"),
        source=Text("I, file of the communes", "I, fichier des communes"),
        assumption=Text(
            "The same families as in the whole country in each bracket of income.",
            "Les mêmes familles que dans l'ensemble du pays, dans chaque tranche de revenu.",
        ),
    ),
    Assumption(
        "left_out",
        Text(
            "Other tax reductions: homes bought to let, shares of small firms, compensation paid to a "
            "former spouse",
            "Autres réductions d'impôt : investissement locatif, souscription au capital de petites et "
            "moyennes entreprises, prestations compensatoires versées après un divorce",
        ),
        Text("none", "aucune"),
        None,
        Text(
            "not tested. With them, a reform would change the tax by less",
            "non testées. Avec ces réductions, une réforme changerait moins l'impôt",
        ),
        assumption=Text(
            "No open source gives them by income. Nobody has two reductions among gifts, care home and "
            "overseas. Tax credits are paid even to those who owe no tax: they do not change the "
            "effect of a reform.",
            "Aucune source ouverte ne les donne par revenu. Personne ne cumule deux réductions parmi les "
            "dons, l'établissement pour personnes dépendantes et l'outre-mer. Les crédits d'impôt sont "
            "versés même à ceux qui ne paient pas d'impôt : ils ne changent pas l'effet d'une réforme.",
        ),
    ),
]


def warnings_of(checks: list[Check]) -> list[Text]:
    """Say what the population cannot tell. It is shown for every reform, not only for the cut of 2020."""
    tax = next(check for check in checks if check.name.en == "Income tax")
    ours, published = number(tax.obtained, ".1f"), number(tax.published, ".1f")
    above = number(100 * (tax.obtained / tax.published - 1), ".0f")
    return [
        TAX_HOUSEHOLD,
        REFERENCE_INCOME,
        Text(
            "How income depends on the family is estimated, not observed: do not conclude on a reform that "
            "aims at families with high incomes.",
            "Le lien entre le revenu et la famille est estimé, pas observé : ne tirez pas de conclusion sur "
            "une réforme qui vise les familles aux revenus élevés.",
        ),
        Text(
            f"The tax computed, {ours.en} billion EUR, is {above.en}% above the published one, "
            f"{published.en} billion, which is counted after tax credits. Half of the gap comes from incomes "
            "above 100,000 EUR, and no source explains it: do not conclude on a reform that aims at them.",
            f"L'impôt calculé, {ours.fr} milliards d'euros, dépasse de {above.fr} % l'impôt publié, "
            f"{published.fr} milliards, qui est compté après les crédits d'impôt. La moitié de l'écart vient "
            "des revenus de plus de 100 000 €, et aucune source ne l'explique : ne tirez pas de conclusion "
            "sur une réforme qui les vise.",
        ),
        Text(
            "With the cut of 2020 as it was voted, 0.2% of the tax households lose a little: they are not "
            "real, they come from an assumption. All have some capital income at the flat tax here, while "
            "the declarations (D) count 9.3 million tax households with interest and 8.9 million with "
            "dividends, out of 39.3 million. Without this income, nobody loses more than 1 EUR. With "
            "another reform, losers can be real: a first rate of 12% in this cut, instead of 11%, is enough.",
            "Avec la baisse de 2020 telle qu'elle a été votée, 0,2 % des foyers fiscaux perdent un peu : ces "
            "perdants ne sont pas réels, ils viennent d'une hypothèse. Tous les foyers fiscaux ont ici des "
            "revenus du capital au prélèvement forfaitaire, alors que les déclarations (D) comptent "
            "9,3 millions de foyers fiscaux avec des intérêts et 8,9 millions avec des dividendes, sur "
            "39,3 millions. Sans ces revenus, personne ne perd plus de 1 €. Avec une autre réforme, les "
            "perdants peuvent être réels : il suffit d'un premier taux de 12 % dans cette baisse, au lieu "
            "de 11 %.",
        ),
    ]


_UNITS = {
    "million tax households": Text("million tax households", "millions de foyers fiscaux"),
    "billion EUR": Text("billion EUR", "milliards d'euros"),
    "million EUR": Text("million EUR", "millions d'euros"),
    "EUR a year": Text("EUR a year", "€ par an"),
}
# The words for the values of the columns that sort tax households in groups
VALUES = {
    "situation": {
        "single": Text("single person", "personne seule"),
        "couple": Text("couple, married or with a PACS", "couple marié ou pacsé"),
        "widowed": Text("widowed person", "personne veuve"),
    },
    "half_part_box": {
        "none": Text("no box", "aucune case"),
        **{box: Text(f"box {box}", f"case {box}") for box in "LPSTW"},
    },
}


def checks_of(table: pa.Table) -> list[Check]:
    """Compare the tax of 2019, and the tax cut of 2020, with what was published."""
    study = runpy.run_path(str(STUDY))
    obtained = study["main_figures"](study["results"](PopulationData.from_table(table), create_adapter()))
    texts = {
        "taxed_under_15000": (
            Text(
                "With a tax to pay, income under 15,000 EUR",
                "Foyers fiscaux imposés, revenu de moins de 15 000 €",
            ),
            Text(
                "With wages or pensions alone, the law asks for nothing at these incomes: the publication "
                "does not say who pays. This error and the next one offset each other: the total is only "
                "1.3% lower.",
                "Avec des salaires ou des pensions seulement, aucun impôt n'est dû à ces niveaux de "
                "revenu : la publication ne dit pas qui paie. Cette erreur et la suivante se compensent : "
                "le total n'est inférieur que de 1,3 %.",
            ),
        ),
        "taxed_30000_50000": (
            Text(
                "With a tax to pay, income from 30,000 to 50,000 EUR",
                "Foyers fiscaux imposés, revenu de 30 000 à 50 000 €",
            ),
            Text(
                "Everybody pays. Ours is before tax credits, and the published number after them.",
                "Ici tout le monde paie. Notre nombre est calculé avant les crédits d'impôt, celui qui est "
                "publié après.",
            ),
        ),
        "income_tax": (
            Text("Income tax", "Impôt sur le revenu"),
            Text(
                "Not the same amount: ours is before tax credits, and the published one after them. Half "
                "of the gap, 9.1 of 18.9 billion EUR, comes from incomes above 100,000 EUR: it would take "
                "credits of about 10,000 EUR for each of these tax households, which no source confirms.",
                "Ce n'est pas le même montant : le nôtre est calculé avant les crédits d'impôt, celui qui "
                "est publié après. La moitié de l'écart, 9,1 milliards d'euros sur 18,9, vient des "
                "revenus de plus de 100 000 € : il faudrait environ 10 000 € de crédits d'impôt pour "
                "chacun de ces foyers fiscaux, ce qu'aucune source ne confirme.",
            ),
        ),
        "cost": (
            Text("Cost of the tax cut of 2020", "Coût de la baisse d'impôt de 2020"),
            Text(
                "Two tax reductions keep the gap within the tolerance: care homes and overseas. Yet their "
                "split by income and family is an assumption. The gap would be 10.1% without either one, "
                "and 10.8% without both.",
                "Deux réductions d'impôt maintiennent l'écart dans la tolérance : l'accueil en "
                "établissement pour personnes dépendantes et l'outre-mer. Or leur répartition par revenu "
                "et par famille est une hypothèse. L'écart serait de 10,1 % sans l'une ou l'autre, et de "
                "10,8 % sans les deux.",
            ),
        ),
        "winners": (
            Text(
                "Tax households that gain from the cut of 2020",
                "Foyers fiscaux gagnants avec la baisse de 2020",
            ),
            None,
        ),
        "mean_gain": (
            Text(
                "Mean gain of those who gain from the cut of 2020",
                "Gain moyen des gagnants de la baisse de 2020",
            ),
            None,
        ),
    }
    published = {row["key"]: row for row in pa_csv.read_csv(FOLDER / "published_results.csv").to_pylist()}
    return [
        Check(
            name,
            round(float(obtained[key]), 3),
            published=published[key]["value"],
            unit=_UNITS[published[key]["unit"]],
            source=Text.same(published[key]["source"]),
            tolerance=published[key]["tolerance"],
            explanation=explanation,
        )
        for key, (name, explanation) in texts.items()
    ]


def recipe_of(table: pa.Table, folder: Path) -> Recipe:
    """Say how the population was made. The files of the range are already in the folder."""
    types, counted = types_by_income(Choices())
    checks = checks_of(table)
    return Recipe(
        id=ID,
        title=Text("French tax households, 2019", "Foyers fiscaux français, 2019"),
        description=Text(
            "The tax households of France, overseas included, by situation, children and income. Made for "
            "reforms of the income tax: each row says what is declared, and OpenFisca computes the tax. "
            "Built from tables published by INSEE and DGFiP and from the census, without any individual "
            "declaration.",
            "Les foyers fiscaux de France, outre-mer compris, selon leur situation, leurs enfants et leur "
            "revenu. Cette population est faite pour les réformes de l'impôt sur le revenu : chaque ligne "
            "dit ce qui est déclaré, et OpenFisca calcule l'impôt. Elle est construite à partir du "
            "recensement et de tableaux publiés par l'INSEE et la DGFiP, sans aucune déclaration "
            "individuelle.",
        ),
        years=[INCOME_YEAR],
        sources=SOURCES,
        steps=[
            Step(
                Text("Read the published figures", "Lecture des chiffres publiés"),
                Text(
                    "The census (C) is reduced once by census_2020_tax_households.py. The figures of I, D, F "
                    "and G are copied in small files next to the population, so nothing is downloaded.",
                    "Le recensement (C) est résumé une fois par census_2020_tax_households.py. Les chiffres "
                    "de I, D, F et G sont recopiés dans de petits fichiers à côté de la population : rien "
                    "n'est téléchargé.",
                ),
                [_fingerprint(FOLDER / f"{name}.csv") for name in INPUTS],
            ),
            Step(
                Text("Spread each type over incomes", "Répartition de chaque type selon le revenu"),
                Text(
                    f"The deciles of F give the share of each type in cells of {STEP} EUR up to 50,000, "
                    "2,500 up to 100,000, then the brackets of I. Types that the income tax does not tell "
                    f"apart are put together, and those with fewer than {number(RARE).en} tax households are "
                    "left to the others.",
                    f"Les déciles de F donnent la part de chaque type par pas de {STEP} € jusqu'à 50 000 €, "
                    "de 2 500 € jusqu'à 100 000 €, puis dans les tranches de I. Les types que l'impôt sur le "
                    f"revenu ne distingue pas sont réunis, et ceux de moins de {number(RARE).fr} foyers "
                    "fiscaux sont fondus dans les autres.",
                ),
                [
                    Figure(Text("types", "types"), len(counted)),
                    Figure(_TAX_HOUSEHOLDS, round(float(counted.sum()))),
                ],
            ),
            Step(
                Text("Give wages or pensions", "Attribution de salaires ou de pensions"),
                Text(
                    "The amount that gives the income of the row after the allowances of the law (O). "
                    "OpenFisca then computes the reference tax income and the parts.",
                    "C'est le montant qui donne le revenu de la ligne après les abattements de la loi "
                    "(O). OpenFisca calcule ensuite le revenu fiscal de référence et les parts.",
                ),
            ),
            Step(
                Text("Calibrate", "Calage sur les totaux publiés"),
                Text(
                    "The weights closest to the first ones that give at once: tax households and income by "
                    "bracket, those with wages or pensions (I); couples, widowed persons, children, adult "
                    "children, half parts and shared custody (D).",
                    "Les poids sont les plus proches des précédents qui donnent à la fois : les foyers "
                    "fiscaux et le revenu par tranche, ceux qui ont des salaires ou des pensions (I) ; "
                    "les couples, les personnes veuves, les enfants, les enfants majeurs, les demi-parts "
                    "et les résidences alternées (D).",
                ),
                [Figure(_TAX_HOUSEHOLDS, int(BY_INCOME["tax_households"].sum()))],
            ),
            Step(
                Text("Split by tax reduction", "Répartition selon la réduction d'impôt"),
                Text(
                    "Each row becomes one row without reduction, one with a gift, one with a care home and "
                    "two overseas, with the published shares. The totals of the step before do not move.",
                    "Chaque ligne devient une ligne sans réduction, une avec un don, une avec un "
                    "établissement pour personnes dépendantes et deux outre-mer, selon les parts publiées. "
                    "Les totaux de l'étape précédente ne bougent pas.",
                ),
                [Figure(Text("lines", "lignes"), table.num_rows)],
            ),
            Step(
                Text(
                    "Make the population again for the range", "Nouvelles constructions pour la fourchette"
                ),
                Text(
                    "The same steps with another assumption: sensitivity.json says which one.",
                    "Les mêmes étapes avec une autre hypothèse : sensitivity.json dit laquelle.",
                ),
                [_fingerprint(folder / f"{name}.parquet") for name in VARIANTS],
            ),
        ],
        assumptions=ASSUMPTIONS,
        checks=checks,
        warnings=warnings_of(checks),
        values=VALUES,
    )


def _fingerprint(file: Path) -> Figure:
    return Figure(Text(f"SHA-256 of {file.name}", f"SHA-256 de {file.name}"), hash_file(file))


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
        print(f"{check.name!s:<52} {check.obtained:10.3f} {check.published:10.3f} {check.unit} {gap:+.1%}")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:2]))
