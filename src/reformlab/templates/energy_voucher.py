# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The energy voucher (chèque énergie), an amount sent each year to homes with a low income.

For each row, with ``r`` the reference tax income divided by the tax consumption units::

    voucher = multiplier of the year x amount of the size and of the band of r, 0 from the last ceiling

Both are those of the tax household that holds the electricity contract: the rule since 2025. The
voucher is computed here and not by OpenFisca, whose scale and rule are those of 2021.

Every household entitled to the voucher gets it here. In real life, some never do: ``TAKE_UP`` gives the
number of vouchers sent, next to ours in the answers of the server.
"""

from __future__ import annotations

from collections.abc import Mapping
from itertools import pairwise
from typing import TYPE_CHECKING, Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.weights import WEIGHT_COLUMN, numbers, unit_of
from reformlab.templates.exceptions import PolicyError
from reformlab.templates.parameters import Parameter
from reformlab.text import Refusal, Text, listed, number

if TYPE_CHECKING:
    from reformlab.templates.schema import EnergyVoucherParameters

TAX_INCOME = "tax_income"  # reference tax income, EUR per year
TAX_UNITS = "tax_units"  # 1 for the first person, 0.5 for the second, 0.3 for each other one
ENTITLED = "energy_voucher_households"  # 1 in the results of a household that gets a voucher, else 0

# The scale of 2025, read in December 2026: EUR of reference tax income per tax consumption unit, then EUR
# per year, one line per size of the tax household: 1 unit, between 1 and 2, 2 or more
CEILINGS = (5700.0, 6800.0, 7850.0, 11000.0)
AMOUNTS = (
    (194.0, 146.0, 98.0, 48.0),
    (240.0, 176.0, 113.0, 63.0),
    (277.0, 202.0, 126.0, 76.0),
)
LAW_SOURCE = "https://www.service-public.gouv.fr/particuliers/vosdroits/F33667 (17/10/2025)"
LAW_YEARS = Text(
    "The scale of 2025, not changed since when it was read in December 2026, applies to every simulated "
    "year. What the next finance laws decide is not known.",
    "Le barème de 2025, inchangé quand il a été lu en décembre 2026, s'applique à chaque année simulée. Ce "
    "que décideront les prochaines lois de finances n'est pas connu.",
)
# What households received is not what they are entitled to. Without overseas: 4.2 million, less 35.3 % of
# 769,000 households, the share with a voucher there in 2021 (DREES, Minima sociaux 2022, p. 281; census)
TAKE_UP = Text(
    "Every household entitled to the voucher gets it here. In real life some do not: since 2025, part of "
    "them must ask for it. The State sent 4.2 million vouchers in 2025, for 632 million EUR: about 3.9 "
    "million without overseas, by our calculation. In 2026, it sent 4.5 million before any request, for 682 "
    "million EUR.",
    "Ici, chaque ménage qui a droit au chèque le reçoit. En réalité, certains ne le reçoivent pas : depuis "
    "2025, une partie d'entre eux doit le demander. L'État a envoyé 4,2 millions de chèques en 2025, pour "
    "632 millions d'euros : environ 3,9 millions sans l'outre-mer, selon notre calcul. En 2026, il en a "
    "envoyé 4,5 millions avant toute demande, pour 682 millions d'euros.",
)
# Advised by the refusals. Its id is for those who have no screen
POPULATION = Text(
    "'French households from published tables, 2019' (fr-types-2019)",
    "« Ménages français d'après des tableaux publiés, 2019 » (fr-types-2019)",
)
TAKE_UP_SOURCE = (
    "Sénat, rapport général n° 156 (2026-2027), tome III, annexe 11, volume 1, "
    "https://www.senat.fr/rap/l26-156-311-1/l26-156-311-1_mono.html"
)

_CEILINGS = Text("Ceilings of income", "Plafonds de revenu")
_PER_UNIT = Text("EUR per year and consumption unit", "€ par an et par unité de consommation")
_PER_YEAR = Text("EUR per year", "€ par an")
_SIZES = (
    Text("1 person", "1 personne"),
    Text("2 or 3 persons", "2 ou 3 personnes"),
    Text("4 persons or more", "4 personnes ou plus"),
)
_RANKS = (Text("1st", "1er"), Text("2nd", "2e"), Text("3rd", "3e"), Text("4th", "4e"))
_BANDS = (
    Text("under the 1st ceiling", "sous le 1er plafond"),
    *(
        Text(f"from the {low.en} to the {high.en} ceiling", f"du {low.fr} au {high.fr} plafond")
        for low, high in pairwise(_RANKS)
    ),
)

# What a user can change. Some populations also have a ceiling of their own: see ``check_population``
VOUCHER_PARAMETERS = (
    *(
        Parameter(
            f"ceiling_{rank}", _CEILINGS, Text(f"{name.en} ceiling", f"{name.fr} plafond"), _PER_UNIT,
            ceiling, 0, 100_000, LAW_SOURCE,
        )
        for rank, (name, ceiling) in enumerate(zip(_RANKS, CEILINGS, strict=True), start=1)
    ),
    *(
        Parameter(
            f"amount_{size}_{band}", Text(f"Amounts, {persons.en}", f"Montants, {persons.fr}"),
            Text(f"{persons.en}, {income.en}", f"{persons.fr}, {income.fr}"), _PER_YEAR,
            amount, 0, 10_000, LAW_SOURCE,
        )
        for size, (persons, line) in enumerate(zip(_SIZES, AMOUNTS, strict=True), start=1)
        for band, (income, amount) in enumerate(zip(_BANDS, line, strict=True), start=1)
    ),
)  # fmt: skip
WHY_NO_OTHER = Text(
    "Only the ceilings of income and the amounts of the voucher can take another value. The number of each "
    "year multiplies the amounts",
    "Seuls les plafonds de revenu et les montants du chèque peuvent prendre une autre valeur. Le nombre de "
    "chaque année multiplie les montants",
)
_HIGHEST_MULTIPLIER = 10.0  # catches a typing mistake, such as 150 for 150 %


def scale(changes: Mapping[str, float]) -> dict[str, float]:
    """Return every ceiling and amount by name: the new value, or the one in force."""
    return {one.name: changes.get(one.name, one.in_force) for one in VOUCHER_PARAMETERS}


def check_scale(multipliers: Mapping[int, float], changes: Mapping[str, float]) -> None:
    """Refuse ceilings that are not in order, or a number of a year that is out of its bounds.

    Raises:
        PolicyError: With what is wrong, and what to give.
    """
    what = Text(
        "The scale of the energy voucher cannot be used", "Le barème du chèque énergie est inutilisable"
    )
    ceilings = [*scale(changes).values()][: len(CEILINGS)]
    if ceilings != sorted(ceilings):
        given = listed([number(ceiling, ",.12g") for ceiling in ceilings])
        raise PolicyError(
            what,
            Text(
                f"The ceilings are {given.en}: none can be below the one before",
                f"Les plafonds sont {given.fr} : aucun ne peut être inférieur au précédent",
            ),
            Text("Give them from the lowest to the highest", "Donnez-les du plus bas au plus haut"),
            invalid_fields=("policy.changes",),
        )
    for year, multiplier in multipliers.items():
        if not 0 <= multiplier <= _HIGHEST_MULTIPLIER:  # also refuses what is not a number
            wrong, most = number(multiplier, ",.12g"), number(_HIGHEST_MULTIPLIER, "g")
            raise PolicyError(
                what,
                Text(
                    f"{wrong.en} is out of bounds for the number that multiplies the amounts of {year}",
                    f"{wrong.fr} est hors limites pour le nombre qui multiplie les montants de {year}",
                ),
                Text(f"Give a number from 0 to {most.en}", f"Donnez un nombre de 0 à {most.fr}"),
                invalid_fields=("policy.rate_schedule",),
            )


def check_population(changes: Mapping[str, float], recipe: Mapping[str, Any]) -> None:
    """Refuse a ceiling that a population cannot answer: it puts together the incomes above another one.

    Raises:
        Refusal: With the highest ceiling of the population.
    """
    most = recipe.get("energy_voucher", {}).get("highest_ceiling")
    given = max(value for name, value in scale(changes).items() if name.startswith("ceiling"))
    if most is None or given <= most:
        return
    ceiling, limit = number(given, ",.12g"), number(most, ",.12g")
    raise Refusal(
        Text(
            f"This population cannot say who a ceiling of {ceiling.en} EUR would help",
            f"Cette population ne permet pas de savoir qui un plafond de {ceiling.fr} € aiderait",
        ),
        Text(
            f"It puts together all tax incomes above {limit.en} EUR by consumption unit",
            f"Tous les revenus fiscaux de plus de {limit.fr} € par unité de consommation y sont ensemble",
        ),
        Text(
            f"Give ceilings up to {limit.en}, or simulate on your own table",
            f"Donnez des plafonds de {limit.fr} au plus, ou simulez sur votre propre tableau",
        ),
    )


def simulate_energy_voucher(
    population: pa.Table, policy: EnergyVoucherParameters, year: int
) -> tuple[pa.Table, dict[str, Any]]:
    """Give the voucher to a table with one row per household, and say what was assumed.

    Raises:
        Refusal: If the population does not say who is entitled to it, or the policy nothing of the year.
    """
    columns = population.column_names
    missing = [name for name in ("household_id", "income", TAX_INCOME, TAX_UNITS) if name not in columns]
    if missing or unit_of(columns) == "tax_household":
        names = listed(missing)
        raise Refusal(
            Text(
                "This population does not say who is entitled to the energy voucher",
                "Cette population ne dit pas qui a droit au chèque énergie",
            ),
            Text(
                f"The voucher depends on the tax income and the size of each household: {names.en} missing",
                f"Le chèque dépend du revenu fiscal et de la taille de chaque ménage : il manque {names.fr}",
            )
            if missing
            else Text(
                "Its rows are tax households, and there is one voucher per home, whoever lives there",
                "Ses lignes sont des foyers fiscaux, et il y a un chèque par logement, quels que soient ses "
                "habitants",
            ),
            Text(
                f"Choose the population {POPULATION.en}, or your own table of households with the columns "
                "tax_income and tax_units",
                f"Choisissez la population {POPULATION.fr}, ou votre propre tableau de ménages avec les "
                "colonnes tax_income et tax_units",
            ),
        )
    if year not in policy.rate_schedule:
        given = listed([str(known) for known in sorted(policy.rate_schedule)])
        raise Refusal(
            Text(
                f"The energy voucher of {year} is not given", f"Le chèque énergie de {year} n'est pas donné"
            ),
            Text(
                f"The policy gives a number for {given.en or 'no year'}, and the simulation goes through "
                f"{year}",
                f"La politique donne un nombre pour {given.fr or 'aucune année'}, et la simulation passe par "
                f"{year}",
            ),
            Text(
                f"Give a number for {year}: 1 for the amounts of the scale, 0 for no voucher",
                f"Donnez un nombre pour {year} : 1 pour les montants du barème, 0 pour aucun chèque",
            ),
        )
    income, tax_income, units = (numbers(population, name) for name in ("income", TAX_INCOME, TAX_UNITS))
    if not (np.isfinite(income).all() and np.isfinite(tax_income).all() and (units >= 1).all()):
        raise Refusal(
            Text(
                "The energy voucher cannot be computed for every household",
                "Le chèque énergie ne peut pas être calculé pour chaque ménage",
            ),
            Text(
                "Some have no income, no tax_income or less than 1 in tax_units: the first person counts 1",
                "Certains n'ont pas de revenu, pas de tax_income ou moins de 1 dans tax_units : la première "
                "personne compte pour 1",
            ),
            Text("Correct these rows of the population", "Corrigez ces lignes de la population"),
        )
    size = np.digitize(units, (1 + 1e-9, 2 - 1e-9))  # 1 unit, between 1 and 2, 2 or more
    values = np.array([*scale(policy.changes).values()])
    ceilings, amounts = values[: len(CEILINGS)], values[len(CEILINGS) :].reshape(len(AMOUNTS), -1)
    band = np.digitize(tax_income / units, ceilings)  # an income on a ceiling is not under it
    amounts = np.column_stack((amounts, np.zeros(len(amounts))))
    voucher = policy.rate_schedule[year] * amounts[size, band]
    households = pa.table(
        {
            "household_id": population["household_id"],
            # The same memory every year, for a column that does not change
            "income": pc.cast(population["income"], pa.float64()),
            "energy_voucher": voucher,
            ENTITLED: (voucher > 0).astype(float),
            "disposable_income": income + voucher,
        }
    )
    if WEIGHT_COLUMN in columns:
        households = households.append_column(WEIGHT_COLUMN, population[WEIGHT_COLUMN])
    return households, {"energy_voucher.take_up": TAKE_UP}
