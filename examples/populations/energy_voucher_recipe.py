# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Write a population with the columns of the energy voucher, its range, and what is known about them.

``tax_income_of_homes.py`` computes the columns, and the one of the aid to buy a car. Here are the words:
sources, assumptions, warnings, and the comparison with published figures, those that fail included.
"""

from __future__ import annotations

import runpy
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
from census_2020_tax_households import HOMES_FILE
from french_figures import INSEE_LICENCE, POPULATIONS, in_french, national_figures, write_variants
from tax_income_of_homes import FOLDER as TYPES
from tax_income_of_homes import (
    HIGHEST_CEILING,
    TAX_INCOME_PER_PART,
    Choices,
    spread,
    with_tax_income_per_part,
)

from reformlab.data.weights import household_weights
from reformlab.governance.hashing import hash_file
from reformlab.population.synthesis import (
    DATA_FILE,
    Assumption,
    Check,
    Figure,
    Recipe,
    Source,
    Step,
    write_numbered,
    write_recipe,
)
from reformlab.templates.carbon_tax.compute import tax_by_row
from reformlab.templates.current_law import CURRENT_LAW_RATE, voucher_in_force
from reformlab.templates.energy_voucher import ENTITLED, simulate_energy_voucher
from reformlab.templates.schema import CarbonTaxParameters
from reformlab.text import Text, number

STUDY = POPULATIONS.parents[1] / "validation" / "energy_voucher_2021" / "study.py"
POLICY = "energy_voucher"
YEAR = 2026
FIFTH_DECILE = 16_880  # EUR by part, source Q, on the incomes of 2024
TO_2024 = 1.036  # from the incomes of 2023: income_ratio of the decision on cars

_READ = "2026-12-30"
_QUOTED = Text("not given: the figures are quoted", "non donnée : les chiffres sont cités")
SOURCES = [
    Source(
        "G",
        "INSEE, recensement de la population 2020, individus localisés au canton-ou-ville",
        "https://www.insee.fr/fr/statistiques/7706119",
        "2023-10-24",
        _READ,
        INSEE_LICENCE,
        "https://static.data.gouv.fr/resources/recensement-de-la-population-fichiers-detail-individus-"
        "localises-au-canton-ou-ville-2020-1/20231023-122841/fd-indcvi-2020.parquet",
        "f6f79f42b3d27b5e2fd94addafd5473354f6260c80e3829780737769a6fddc38",
    ),
    Source(
        "H",
        "INSEE, Filosofi 2019, déciles du revenu déclaré et du revenu disponible par unité de consommation, "
        "France métropolitaine",
        "https://www.insee.fr/fr/statistiques/6036907",
        Text("not given", "date non donnée"),
        _READ,
        INSEE_LICENCE,
        "https://www.insee.fr/fr/statistiques/fichier/6036907/indic-struct-distrib-revenu-2019-SUPRA_csv.zip",
        "8d22206f90f9d624e9402940d51fdfa2a6bbbe771b151fc276fe623219dca052",
    ),
    Source(
        "I",
        "INSEE, Niveau de vie et pauvreté en 2023, Insee Première 2063, tableau complémentaire 1",
        "https://www.insee.fr/fr/statistiques/8600989",
        "2025-07-07",
        _READ,
        INSEE_LICENCE,
        "https://www.insee.fr/fr/statistiques/fichier/8600989/IP2063.xlsx",
        "0dea3c4c18360c6437f77662735b67b51aebd3b359663514341a596421b1c8e3",
    ),
    Source(
        "J",
        "INSEE, Indice des prix à la consommation, base 2015, ensemble des ménages, série 001759970",
        "https://bdm.insee.fr/series/sdmx/data/SERIES_BDM/001759970?startPeriod=2019&endPeriod=2025",
        "2026-01-15",
        _READ,
        INSEE_LICENCE,
    ),
    Source(
        "K",
        "Service-public.gouv.fr, Chèque énergie (F33667)",
        "https://www.service-public.gouv.fr/particuliers/vosdroits/F33667",
        "2025-10-17",
        _READ,
        _QUOTED,
    ),
    Source(
        "L",
        "DREES, Minima sociaux et prestations sociales 2022, fiche 35, Le chèque énergie",
        "https://drees.solidarites-sante.gouv.fr/sites/default/files/2022-11/"
        "MINIMA22-MAJ%20Fiche%2035%20-%20Le%20ch%C3%A8que%20%C3%A9nergie.pdf",
        "2022-11",
        _READ,
        _QUOTED,
    ),
    Source(
        "M",
        "Cour des comptes, Le chèque énergie, tableau 12, page 63",
        "https://www.ccomptes.fr/sites/default/files/2022-02/20220224-rapport-cheque-energie.pdf",
        "2022-02-24",
        _READ,
        _QUOTED,
    ),
    Source(
        "N",
        "Sénat, projet de loi de finances pour 2027, rapport général n° 156, tome III, annexe 11, volume 1",
        "https://www.senat.fr/rap/l26-156-311-1/l26-156-311-1_mono.html",
        "2026-11-19",
        _READ,
        _QUOTED,
    ),
    Source(
        "P",
        "Sénat, projet de loi de finances pour 2027, avis n° 157, tome II",
        "https://www.senat.fr/rap/a26-157-2/a26-157-2_mono.html",
        "2026-11-19",
        _READ,
        _QUOTED,
    ),
    Source(
        "Q",
        "Service-public.gouv.fr, Prime « coup de pouce Véhicules particuliers électriques » (F39188)",
        "https://www.service-public.gouv.fr/particuliers/vosdroits/F34014",
        "2026-11-20",
        "2026-12-31",
        _QUOTED,
    ),
]

_NO_FILE = Text(
    "assumption: no open file gives this value", "hypothèse : aucun fichier ouvert ne donne cette valeur"
)
# The range of the results: each one makes the population again, in the file of its name
VARIANTS = {
    "voucher_half_of_income": (
        Choices(holder=0.5),
        Text(
            "In a home with several tax households, the one with the electricity contract has half of the "
            "income",
            "Dans un logement où vivent plusieurs foyers fiscaux, celui du contrat d'électricité a la moitié "
            "du revenu",
        ),
    ),
    "voucher_all_income": (
        Choices(holder=1.0),
        Text(
            "In a home with several tax households, the one with the electricity contract has all the income",
            "Dans un logement où vivent plusieurs foyers fiscaux, celui du contrat d'électricité a tout le "
            "revenu",
        ),
    ),
    "voucher_taxed_85": (
        Choices(taxed=0.85),
        Text(
            "The reference tax income is 85 % of the declared income, instead of 90 %",
            "Le revenu fiscal de référence est de 85 % du revenu déclaré, au lieu de 90 %",
        ),
    ),
    "voucher_taxed_95": (
        Choices(taxed=0.95),
        Text(
            "The reference tax income is 95 % of the declared income, instead of 90 %",
            "Le revenu fiscal de référence est de 95 % du revenu déclaré, au lieu de 90 %",
        ),
    ),
    "voucher_other_ranks": (
        Choices(same_rank=0.9),
        Text(
            "Homes do not have the same rank by declared and by disposable income: correlation of 0.9",
            "Les ménages n'ont pas le même rang selon le revenu déclaré et selon le revenu disponible : "
            "corrélation de 0,9",
        ),
    ),
}

ASSUMPTIONS = [
    Assumption(
        "tax_income_share",
        Text(
            "Reference tax income over declared income",
            "Revenu fiscal de référence rapporté au revenu déclaré",
        ),
        0.9,
        None,
        Text(
            "0.85 to 0.95: variants voucher_taxed_85 and voucher_taxed_95",
            "0,85 à 0,95 : variantes voucher_taxed_85 et voucher_taxed_95",
        ),
        assumption=Text(
            "Wages and pensions lose the usual allowance of 10 %. Other incomes and the highest allowance "
            "are not counted.",
            "Les salaires et les pensions ont l'abattement habituel de 10 %. Les autres revenus et le "
            "plafond de l'abattement ne sont pas comptés.",
        ),
    ),
    Assumption(
        "contract_holder",
        Text(
            "Who holds the electricity contract, and with what part of the income of the home",
            "Qui a le contrat d'électricité, et avec quelle part du revenu du logement",
        ),
        Text(
            "the reference person of the census; the part is that of the persons at work, unemployed or "
            "retired",
            "la personne de référence du recensement ; la part est celle des personnes qui travaillent, sont "
            "au chômage ou à la retraite",
        ),
        None,
        Text(
            "half to all of the income of homes with several tax households: variants voucher_half_of_income "
            "and voucher_all_income",
            "de la moitié à la totalité du revenu des logements où vivent plusieurs foyers fiscaux : "
            "variantes voucher_half_of_income et voucher_all_income",
        ),
        source=Text(
            "K for the rule since 2025: one voucher by home, for the tax household of the contract",
            "K pour la règle depuis 2025 : un chèque par logement, selon le foyer fiscal du contrat",
        ),
        assumption=Text(
            "The census does not say who holds the contract, nor who earns what. A child of 18 or less, or a "
            "student of 25 or less, is on the declaration of the parents. Homes of students alone are left "
            "out.",
            "Le recensement ne dit ni qui a le contrat, ni qui gagne quoi. Un enfant de 18 ans ou moins, "
            "ou un étudiant de 25 ans ou moins, est sur la déclaration de ses parents. Les logements "
            "d'étudiants seuls ne sont pas comptés.",
        ),
    ),
    Assumption(
        "tax_income_year",
        Text("Year of the tax incomes", "Année des revenus fiscaux"),
        2023,
        None,
        Text(
            "not tested. If ceilings do not change while incomes grow, fewer households are entitled each "
            "year",
            "non testé. Si les plafonds ne changent pas quand les revenus augmentent, moins de ménages ont "
            "droit au chèque chaque année",
        ),
        source=Text(
            "I for the growth of each decile from 2019 to 2023 before taxes and benefits, J for prices",
            "I pour la croissance de chaque décile de 2019 à 2023 avant impôts et prestations, J pour les "
            "prix",
        ),
        assumption=Text(
            "The voucher of 2025 depends on the incomes of 2023. Those of the years after are not known: "
            "they stay the same, and so does the scale. The disposable incomes are those of 2018.",
            "Le chèque de 2025 dépend des revenus de 2023. Ceux des années suivantes ne sont pas connus : "
            "ils restent les mêmes, et le barème aussi. Les revenus disponibles sont ceux de 2018.",
        ),
    ),
    Assumption(
        "same_rank",
        Text(
            "Rank of a home by declared income, then by disposable income",
            "Rang d'un ménage selon le revenu déclaré, puis selon le revenu disponible",
        ),
        Text("the same in each kind of home", "le même dans chaque type de logement"),
        None,
        Text(
            "correlation of 0.9 to 1: variant voucher_other_ranks",
            "corrélation de 0,9 à 1 : variante voucher_other_ranks",
        ),
        source=Text("H for the deciles of both incomes", "H pour les déciles des deux revenus"),
        assumption=Text(
            "It changes who is entitled in each tenth, not how many. See the checks on tenths 2 and 3.",
            "Cela change qui a droit au chèque dans chaque dixième, pas combien. Voir les contrôles des 2e "
            "et 3e dixièmes.",
        ),
    ),
    Assumption(
        TAX_INCOME_PER_PART,
        Text(
            "Tax income of a home by tax part, for the aid to buy a car",
            "Revenu fiscal d'un ménage par part, pour l'aide à l'achat d'une voiture",
        ),
        Text(
            "the income of all the tax households of the home, over all their parts",
            "le revenu de tous les foyers fiscaux du logement, divisé par toutes leurs parts",
        ),
        None,
        Text(
            "a reference tax income of 85 to 95 % of the declared income, tested by the decision on cars",
            "un revenu fiscal de référence de 85 à 95 % du revenu déclaré, testé par la décision sur les "
            "voitures",
        ),
        source=Text("Q for the rule, G for the persons", "Q pour la règle, G pour les personnes"),
        assumption=Text(
            "An adult has 1 part, a child 0.5, or 1 from the third one, and a parent who lives alone 0.5 "
            "more. Other half parts are not counted. The incomes are those of 2023: Q asks for those of two "
            "years before the purchase. For 6 homes in 100, the census does not tell if there is a spouse or "
            "one more child: we count a child.",
            "Un adulte a 1 part, un enfant 0,5, ou 1 à partir du troisième, et un parent qui vit seul 0,5 de "
            "plus. Les autres demi-parts ne sont pas comptées. Les revenus sont ceux de 2023 : Q demande "
            "ceux de deux ans avant l'achat. Pour 6 logements sur 100, le recensement ne dit pas s'il y a un "
            "conjoint ou un enfant de plus : nous comptons un enfant.",
        ),
    ),
    Assumption(
        "voucher_received",
        Text("Households that receive the voucher", "Ménages qui reçoivent le chèque"),
        Text("all those entitled to it", "tous ceux qui y ont droit"),
        None,
        Text(
            "not tested. In mainland France, about 3.9 million were sent in 2025: 4.2 million less those "
            "sent overseas, by our calculation",
            "non testé. En métropole, environ 3,9 millions ont été envoyés en 2025 : 4,2 millions moins ceux "
            "envoyés outre-mer, selon notre calcul",
        ),
        source=Text(
            "N for the number sent, L for the share of the households with a voucher overseas, G for their "
            "number",
            "N pour le nombre envoyé, L pour la part des ménages ayant le chèque outre-mer, G pour leur "
            "nombre",
        ),
        assumption=Text(
            "Since 2025, a part of the households must ask for it. N says that 1.3 million households "
            "entitled to it did not get it in 2025. It counts them from the 5.5 million vouchers sent "
            "before, under the former rule: see the check on this number.",
            "Depuis 2025, une partie des ménages doit le demander. N dit que 1,3 million de ménages qui y "
            "avaient droit ne l'ont pas eu en 2025. Ce nombre part des 5,5 millions de chèques envoyés "
            "avant, avec l'ancienne règle : voir le contrôle sur ce nombre.",
        ),
    ),
]


def with_the_voucher(
    folder: Path,
    recipe: Recipe,
    variants: Sequence[Mapping[str, Any]],
    make: Callable[[Choices], pa.Table],
    describe: Callable[[pa.Table], tuple[Step, Sequence[Check], Sequence[Text], Text]],
    not_by: Sequence[str] = (),
) -> pa.Table:
    """Write a population with the columns of the energy voucher, its range and its recipe.

    ``recipe`` and ``variants`` are those of the population without them. ``make`` adds the columns, and
    ``describe`` says how, what the checks give, what to know, and what a move of a ceiling is worth.
    ``not_by`` names the columns that say nothing about who is entitled to the voucher.
    """
    folder.mkdir(parents=True, exist_ok=True)
    split = make(Choices())
    table = with_tax_income_per_part(split, ["income_decile", *not_by])
    write_numbered(folder / DATA_FILE, table)
    files = {name: folder / f"{name}.parquet" for name in VARIANTS}
    for name, (choices, _) in VARIANTS.items():
        write_numbered(files[name], make(choices))
    write_variants(
        folder,
        [
            *variants,
            *(
                {"name": name, "label": label, "source": _NO_FILE, "data": files[name].name}
                for name, (_, label) in VARIANTS.items()
            ),
        ],
    )
    step, checks, warnings, precision = describe(split)
    again = Step(
        Text("Make the population again for the range", "Population refaite pour la fourchette"),
        Text(
            "The same steps with another assumption: sensitivity.json says which one.",
            "Les mêmes étapes avec une autre hypothèse : sensitivity.json dit laquelle.",
        ),
        [Figure(_fingerprint_of(path), hash_file(path)) for path in files.values()],
    )
    complete = replace(
        recipe,
        sources=[*recipe.sources, *SOURCES],
        steps=[*recipe.steps, *_homes_steps(), step, _by_part(table), again],
        assumptions=[*recipe.assumptions, *ASSUMPTIONS],
        checks=[*recipe.checks, *checks],
        warnings=[*recipe.warnings, *warnings, precision],
        energy_voucher={"highest_ceiling": HIGHEST_CEILING, "not_by": [*not_by], "precision": precision},
    )
    write_recipe(folder, complete, DATA_FILE)
    return table


def in_a_cell(lines: Text) -> Text:
    """Say how the lines of a cell of tax income are spread. ``lines`` says what is done before."""
    return Text(
        f"{lines.en} The lines of a cell are then spread evenly between its two limits, and lines alike are "
        "put far apart: their order follows the multiples of the golden ratio.",
        f"{lines.fr} Les lignes d'une même tranche sont ensuite réparties régulièrement entre ses deux "
        "bornes, et des lignes semblables sont éloignées : leur ordre suit les multiples du nombre d'or.",
    )


def _fingerprint_of(path: Path) -> Text:
    return Text(f"SHA-256 of {path.name}", f"SHA-256 de {path.name}")


def _homes_steps() -> list[Step]:
    """Say how the tax income of the homes was computed, before it is joined to a population."""
    inputs = (HOMES_FILE, "published_deciles.csv", "published_growth.csv")
    homes = spread()
    return [
        Step(
            Text("Count the homes by tax household", "Comptage des logements par foyer fiscal"),
            Text(
                "The census of 2020 (G) is reduced once by census_2020_tax_households.py: homes by family, "
                "age, tenure and persons, with the tax household of the reference person.",
                "Le recensement de 2020 (G) est réduit une fois par census_2020_tax_households.py : "
                "logements par famille, âge, statut d'occupation et nombre de personnes, avec le foyer "
                "fiscal de la personne de référence.",
            ),
            [
                Figure(Text("homes", "logements"), round(float(homes.homes.sum()))),
                *(Figure(_fingerprint_of(TYPES / name), hash_file(TYPES / name)) for name in inputs),
            ],
        ),
        Step(
            Text(
                "Spread each kind of home over incomes", "Répartition de chaque type de logement par revenu"
            ),
            Text(
                "A tenth of the persons of each family, age, tenure and size is between two deciles of H, "
                "for the declared and for the disposable income. Homes of a kind have the same rank by "
                "both. The declared income gives the tax income (assumptions tax_income_share, "
                "contract_holder and tax_income_year), the disposable income gives the tenth.",
                "Un dixième des personnes de chaque famille, âge, statut d'occupation et taille se trouve "
                "entre deux déciles de H, pour le revenu déclaré comme pour le revenu disponible. Les "
                "logements d'un même type ont le même rang selon les deux. Le revenu déclaré donne le "
                "revenu fiscal (hypothèses tax_income_share, contract_holder et tax_income_year), le "
                "revenu disponible donne le dixième.",
            ),
            [
                Figure(Text("kinds of homes", "types de logements"), len(homes.homes)),
                Figure(
                    Text(
                        "largest gap to a published decile, in points",
                        "plus grand écart à un décile, en points",
                    ),
                    round(100 * homes.worst_gap, 2),
                ),
            ],
        ),
    ]


def _by_part(table: pa.Table) -> Step:
    """Say how each line got a tax income by part, and what it is worth."""
    under = household_weights(table) @ (table[TAX_INCOME_PER_PART].to_numpy() * TO_2024 <= FIFTH_DECILE)
    return Step(
        Text("Add the tax income by part", "Ajout du revenu fiscal par part"),
        Text(
            "In each tenth, households get the tax incomes by part of the homes of the census "
            f"(assumption {TAX_INCOME_PER_PART}), in the order of their tax income by tax unit. All types of "
            "households of a tenth get the same ones, except by chance in the draw of fr-households-2019. A "
            "line with more than 5 % of its type is first cut into equal ones. So a ceiling can be moved: "
            "the share of a tenth under it is within 1 point of that of the census, and the change of this "
            "share within 2 points.",
            "Dans chaque dixième, les ménages reçoivent les revenus fiscaux par part des logements du "
            f"recensement (hypothèse {TAX_INCOME_PER_PART}), dans l'ordre de leur revenu fiscal par unité. "
            "Tous les types de ménages d'un dixième ont les mêmes, sauf hasard du tirage dans "
            "fr-households-2019. Une ligne de plus de 5 % de son type est d'abord coupée en lignes égales. "
            "Un plafond peut donc bouger : la part d'un dixième sous le plafond est à 1 point près celle du "
            "recensement, et le changement de cette part à 2 points près.",
        ),
        [
            Figure(Text("lines", "lignes"), table.num_rows),
            Figure(
                Text(
                    f"% of households with {FIFTH_DECILE:,} EUR by part or less, the ceiling of the fifth "
                    "decile of incomes in Q, once incomes are brought to 2024",
                    f"% des ménages à {number(FIFTH_DECILE, ',.0f').fr} € par part au plus, le plafond du 5e "
                    "décile de revenus dans Q, revenus portés à 2024",
                ),
                round(100 * float(under / household_weights(table).sum()), 1),
            ),
        ],
    )


def entitled(households: pa.Table) -> tuple[np.ndarray, np.ndarray]:
    """Return the voucher of each row under the scale in force, and the households entitled to it."""
    voucher, _ = simulate_energy_voucher(households, voucher_in_force([YEAR]), YEAR)
    return voucher["energy_voucher"].to_numpy(), voucher[ENTITLED].to_numpy() * household_weights(households)


def losers_of_tenth_1(households: pa.Table) -> float:
    """Return the % of tenth 1 that loses with a carbon tax of 100 EUR/tCO2 and every voucher doubled.

    Compared with the law in force. A loss under one cent is none.
    """
    tenth_1 = households.filter(pa.array(households["income_decile"].to_numpy() == 1))
    added = CarbonTaxParameters(
        rate_schedule={YEAR: 100 - CURRENT_LAW_RATE},
        covered_categories=("transport_fuel", "heating_fuel", "natural_gas"),
    )
    tax = tax_by_row(tenth_1, added, YEAR, np.ones(tenth_1.num_rows, dtype=np.int64))
    voucher, _ = entitled(tenth_1)
    weights = household_weights(tenth_1)
    return float(100 * weights[tax > voucher + 0.01].sum() / weights.sum())


def checks_with_published_figures(households: pa.Table) -> list[Check]:
    """Compare the voucher of 2021, then the one of 2025, with what was published, and the losers of tenth 1.

    The campaign of 2021 is that of ``validation/energy_voucher_2021``: the homes before they are joined to
    this population, with the rule and the incomes of 2021.
    """
    study = runpy.run_path(str(STUDY))
    ours, other_ranks, published = study["obtained"](), study["obtained"](0.9), study["published"]()
    thousands, euros = Text("thousand households", "milliers de ménages"), Text("EUR a year", "€ par an")
    share = Text("% of the households", "% des ménages")
    mainland = Text(
        "DREES (L), page 280, less the vouchers sent overseas: our calculation",
        "DREES (L), page 280, moins les chèques envoyés outre-mer : notre calcul",
    )
    model = Text(
        "Cour des comptes (M), table 12: a model of the ministry, for the voucher of 2019",
        "Cour des comptes (M), tableau 12 : un modèle du ministère, pour le chèque de 2019",
    )

    def ranks(tenth: int) -> Text:
        value = number(other_ranks[f"tenth_{tenth}"], ".0f")
        return Text(
            "Known error, not corrected. In a kind of home, the declared and the disposable incomes give "
            "the same order here. In real life benefits change it, so that vouchers go beyond tenth 2. "
            f"With a correlation of 0.9 between the two orders, this figure would be {value.en} %. The "
            "published one is itself the result of a model.",
            "Erreur connue, non corrigée. Dans un type de logement, le revenu déclaré et le revenu "
            "disponible donnent ici le même ordre. En réalité, les prestations le changent, et des chèques "
            "vont au-delà du 2e dixième. Avec une corrélation de 0,9 entre les deux ordres, ce chiffre "
            f"serait de {value.fr} %. Le chiffre publié est lui-même le résultat d'un modèle.",
        )

    campaign = {
        "households": (
            Text(
                "Households entitled to the energy voucher in 2021",
                "Ménages ayant droit au chèque énergie en 2021",
            ),
            thousands,
            mainland,
            None,
        ),
        "spending": (
            Text("Cost of the energy voucher in 2021", "Coût du chèque énergie en 2021"),
            Text("million EUR", "millions d'euros"),
            mainland,
            None,
        ),
        "mean": (
            Text("Mean energy voucher in 2021", "Chèque énergie moyen en 2021"),
            euros,
            Text.same("DREES (L), page 280"),
            None,
        ),
        **{
            f"tenth_{tenth}": (
                Text(
                    f"Households of tenth {tenth} entitled to the energy voucher in 2021",
                    f"Ménages du {in_french(tenth)} ayant droit au chèque énergie en 2021",
                ),
                share,
                model,
                None if tenth == 1 else ranks(tenth),
            )
            for tenth in (1, 2, 3)
        },
    }
    voucher, count = entitled(households)
    overseas = 5_887.1 - float(published["households"]["value"])  # L: all France, less mainland France
    losers = national_figures(TYPES)["losers_tenth_1_households"]
    return [
        *(
            Check(
                name,
                round(float(ours[key]), 1),
                float(published[key]["value"]),
                unit,
                source,
                float(published[key]["tolerance"]),
                explanation,
                POLICY,
                ours=source == mainland,
            )
            for key, (name, unit, source, explanation) in campaign.items()
        ),
        Check(
            Text("Mean energy voucher in 2025", "Chèque énergie moyen en 2025"),
            round(float(voucher @ count / count.sum()), 1),
            151.43,
            euros,
            Text("Sénat (P), vouchers sent", "Sénat (P), chèques envoyés"),
            0.05,
            policy=POLICY,
        ),
        Check(
            Text(
                "Households entitled to the energy voucher in 2025",
                "Ménages ayant droit au chèque énergie en 2025",
            ),
            round(float(count.sum()) / 1e3, 1),
            5_500 - overseas,
            thousands,
            Text(
                "Sénat (N), about 5.5 million, less overseas: our calculation. It is the number of vouchers "
                "sent before 2025, under the former rule",
                "Sénat (N), environ 5,5 millions, moins l'outre-mer : notre calcul. C'est le nombre de "
                "chèques envoyés avant 2025, avec l'ancienne règle",
            ),
            float(published["households"]["tolerance"]),
            policy=POLICY,
            ours=True,
        ),
        Check(
            Text(
                "Losers in tenth 1 with a carbon tax of 100 EUR/tCO2 and every voucher doubled",
                "Perdants du 1er dixième avec une taxe carbone à 100 €/tCO2 et un chèque énergie doublé",
            ),
            round(losers_of_tenth_1(households), 1),
            losers,
            share,
            Text("our calculation on fr-households-2019", "notre calcul sur fr-households-2019"),
            3 / losers,  # 3 points
            Text(
                "Known error, not corrected. Here every type of household of a tenth has the same tax "
                "incomes. fr-households-2019 gives them by number of persons, tenure and age. The "
                "tolerance is 3 points.",
                "Erreur connue, non corrigée. Ici, tous les types de ménages d'un dixième ont les mêmes "
                "revenus fiscaux. fr-households-2019 les donne selon le nombre de personnes, le statut "
                "d'occupation et l'âge. La tolérance est de 3 points.",
            ),
            POLICY,
            ours=True,
        ),
    ]
