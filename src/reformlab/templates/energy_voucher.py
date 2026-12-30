# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The energy voucher (chèque énergie), an amount sent each year to homes with a low income.

For each row, with ``r`` the reference tax income divided by the tax consumption units::

    voucher = multiplier of the year x amount of the size and of the band of r, 0 from the last ceiling

Both are those of the tax household that holds the electricity contract: the rule since 2025. The
voucher is computed here and not by OpenFisca, whose scale and rule are those of 2021.

Every household entitled to the voucher gets it here. In real life, some never do: the answers of the
server give the number of vouchers sent next to ours.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.weights import WEIGHT_COLUMN, numbers, unit_of
from reformlab.templates.exceptions import PolicyError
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
# What households received: not the same thing as the households entitled to the voucher
SENT = {
    "year": 2025,
    "vouchers": 4_200_000,
    "spending": 632_000_000,
    "scope": Text("France, overseas included", "France, outre-mer compris"),
    "source": "Sénat, rapport général n° 156 (2026-2027), tome III, annexe 11, volume 1, "
    "https://www.senat.fr/rap/l26-156-311-1/l26-156-311-1_mono.html",
}
_TAKE_UP = Text(
    "Every household entitled to the voucher gets it. In real life some do not: since 2025, part of them "
    "must ask for it.",
    "Chaque ménage qui a droit au chèque le reçoit. En réalité, certains ne le reçoivent pas : depuis 2025, "
    "une partie d'entre eux doit le demander.",
)


# What a user may write. They catch a typing mistake, such as 150 for 150 %, and have no source. The shipped
# populations put together the households above the highest ceiling: another one would give a wrong number.
_HIGHEST = {"multiplier": 10.0, "ceiling": 20_000.0, "amount": 10_000.0}


def check_scale(
    multipliers: Mapping[int, float], ceilings: Sequence[float], amounts: Sequence[Sequence[float]]
) -> None:
    """Refuse a scale that does not have the form of the law, or a number out of its bounds.

    Raises:
        PolicyError: With what is wrong, and the form or the bounds.
    """
    what = Text(
        "The scale of the energy voucher cannot be used", "Le barème du chèque énergie est inutilisable"
    )
    if len(ceilings) != 4 or [len(line) for line in amounts] != [4, 4, 4]:
        raise PolicyError(
            what,
            Text(
                "It needs 4 ceilings of income, and 3 lines of 4 amounts: one line per size of the tax "
                "household, one amount under each ceiling",
                "Il faut 4 plafonds de revenu, et 3 lignes de 4 montants : une ligne par taille du foyer "
                "fiscal, un montant sous chaque plafond",
            ),
            Text(
                "Start from the scale in force and change its numbers",
                "Partez du barème en vigueur et changez ses nombres",
            ),
        )
    if not all(low < high for low, high in zip((0.0, *ceilings), ceilings, strict=False)):
        given = listed([number(ceiling, ",g") for ceiling in ceilings])
        raise PolicyError(
            what,
            Text(
                f"The ceilings are {given.en}: each one must be above the one before, and the first above 0",
                f"Les plafonds sont {given.fr} : chacun doit dépasser le précédent, et le premier dépasser 0",
            ),
            Text("Write them from the lowest to the highest", "Écrivez-les du plus bas au plus haut"),
        )
    words = {
        "multiplier": Text(
            "a number that multiplies the amounts of a year", "nombre qui multiplie les montants d'une année"
        ),
        "ceiling": Text("a ceiling of income", "plafond de revenu"),
        "amount": Text("an amount of a voucher", "montant d'un chèque"),
    }
    given_numbers = {"multiplier": multipliers.values(), "ceiling": ceilings, "amount": np.ravel(amounts)}
    for name, values in given_numbers.items():
        highest = _HIGHEST[name]
        for value in values:
            if not 0 <= value <= highest:  # also refuses what is not a number
                wrong, most = number(value, ",g"), number(highest, ",g")
                raise PolicyError(
                    what,
                    Text(
                        f"{wrong.en} is out of bounds for {words[name].en}",
                        f"{wrong.fr} est hors limites pour un {words[name].fr}",
                    ),
                    Text(f"Give a number from 0 to {most.en}", f"Donnez un nombre de 0 à {most.fr}"),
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
                "Choose fr-types-2019, or a table of households with the columns tax_income and tax_units",
                "Choisissez fr-types-2019, ou un tableau de ménages avec les colonnes tax_income et "
                "tax_units",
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
    band = np.digitize(tax_income / units, policy.ceilings)  # an income on a ceiling is not under it
    amounts = np.column_stack((policy.amounts, np.zeros(len(policy.amounts))))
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
    return households, {"energy_voucher.take_up": _TAKE_UP}
