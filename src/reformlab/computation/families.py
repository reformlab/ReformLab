# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A table of families with children, in the form that OpenFisca-France reads: one row per person."""

from __future__ import annotations

from typing import Any

import numpy as np
import pyarrow as pa

from reformlab.computation.exceptions import ApiMappingError
from reformlab.computation.law_reforms import comparison
from reformlab.computation.types import PopulationData
from reformlab.data.weights import numbers
from reformlab.population.table import MOST_CHILDREN
from reformlab.templates.family_benefits import BENEFITS_YEAR
from reformlab.templates.schema import LawReform
from reformlab.text import Text

# The benefits of a year depend on the income of two years before
INCOME_BEFORE = 2
PAID_TOO_MUCH = 2  # ``child_work`` of a child who gives no right to family benefits
# What the words mean on a table of families: for the manifest of a run and the recipe of a population
FAMILY = Text(
    "Results are in families with a child under 21, not in households: those without children are not "
    "counted, and a tenth is a tenth of these families, sorted by the income declared for 2017 divided by "
    "their consumption units.",
    "Les résultats sont en familles qui ont un enfant de moins de 21 ans, et non en ménages : ceux qui n'ont "
    "pas d'enfant ne sont pas comptés, et un dixième est un dixième de ces familles, classées selon le "
    "revenu déclaré de 2017 divisé par leurs unités de consommation.",
)
KNOWN_ERRORS = Text(
    "OpenFisca differs from the law in two cases. For a child born before April 2018, it pays 189.85 EUR a "
    "month of allocation de base instead of 185.54, or half of both, and raises it with the monthly base, "
    "which the law does not. For two children of the same age, 14 or over, it does not pay the 66.11 EUR a "
    "month that one of them seems to give (French social security code, L. 521-3).",
    "OpenFisca s'écarte de la loi dans deux cas. Pour un enfant né avant avril 2018, il verse 189,85 € par "
    "mois d'allocation de base au lieu de 185,54 €, ou la moitié des deux, et l'augmente avec la base "
    "mensuelle, ce que la loi ne fait pas. Pour deux enfants du même âge, de 14 ans ou plus, il ne verse pas "
    "les 66,11 € par mois que l'un des deux semble donner (code de la sécurité sociale, L. 521-3).",
)
CLAIMED = Text(
    "Every family that has the right to a benefit receives it here. How many do not ask for it is not known.",
    "Toute famille qui a droit à une prestation la reçoit ici. On ne sait pas combien ne la demandent pas.",
)


def refuse_rows(name: Text) -> ApiMappingError:
    """Say why the reform *name* cannot be shown on rows that are not families with children."""
    return ApiMappingError(
        Text(
            "This population cannot show a reform of family benefits",
            "Cette population ne permet pas de simuler une réforme des prestations familiales",
        ),
        Text(
            f"'{name.en}' changes what families with children receive. This depends on the age of each child "
            "and on what the parents declared two years before, which this population does not give",
            f"« {name.fr} » change ce que reçoivent les familles avec enfants. Cela dépend de l'âge de "
            "chaque enfant et de ce que les parents ont déclaré deux ans plus tôt, que cette population ne "
            "donne pas",
        ),
        Text(
            "Choose a population of families with children",
            "Choisissez une population de familles avec enfants",
        ),
    )


def refuse_policy(name: Text) -> ApiMappingError:
    """Say why the policy *name* cannot be simulated on families with children only."""
    return ApiMappingError(
        Text(
            "This population only holds families with children",
            "Cette population ne contient que des familles avec enfants",
        ),
        Text(
            f"'{name.en}' concerns all the households of a country, or all its tax households, and those "
            "without children are not in it. It is made for family benefits",
            f"« {name.fr} » concerne tous les ménages d'un pays, ou tous ses foyers fiscaux, et ceux sans "
            "enfant n'y sont pas. Elle est faite pour les prestations familiales",
        ),
        Text(
            "Choose a reform of family benefits, or a population of households or of tax households",
            "Choisissez une réforme des prestations familiales, ou une population de ménages ou de foyers "
            "fiscaux",
        ),
    )


def assumptions(reform: LawReform) -> dict[str, Any]:
    """Return what the manifest must say of a reform: the comparison, and what the words mean here."""
    return {
        **comparison(
            reform,
            Text(
                f"French family benefits of {BENEFITS_YEAR}, for the same families",
                f"Prestations familiales de {BENEFITS_YEAR}, pour les mêmes familles",
            ),
        ),
        "family_benefits.unit": FAMILY,
        "family_benefits.income": Text(
            "The column disposable_income holds the column income plus what the reform changes in the "
            "benefits. The amounts are before the CRDS, a contribution of 0.5% that is taken from them.",
            "La colonne disposable_income contient la colonne income plus ce que la réforme change aux "
            "prestations. Les montants sont avant la CRDS, une contribution de 0,5 % qui en est retirée.",
        ),
        "family_benefits.claimed": CLAIMED,
        "family_benefits.others": Text(
            "Nothing else changes. The RSA and the activity bonus count part of these benefits as income: a "
            "family that receives them would lose part of its gain, or of its loss.",
            "Rien d'autre ne change. Or le RSA et la prime d'activité comptent une partie de ces prestations "
            "comme un revenu : une famille qui les reçoit perdrait une partie de son gain, ou de sa perte.",
        ),
        "family_benefits.known_errors": KNOWN_ERRORS,
        "family_benefits.verified": Text(
            "The amounts of the law are checked family by family, not the totals of a population. On public "
            "data, the four benefits of 2019 are 10 to 29% below what was paid.",
            "Les montants de la loi sont vérifiés famille par famille, pas les totaux d'une population. Sur "
            "des données publiques, les quatre prestations de 2019 sont 10 à 29 % en dessous de ce qui a été "
            "payé.",
        ),
        "family_benefits.behaviour": Text(
            "Nobody works more or less, or has another child, because of the reform.",
            "La réforme ne change pas les comportements : personne ne travaille plus ou moins, ni n'a un "
            "autre enfant.",
        ),
    }


def as_openfisca_reads_it(families: pa.Table, year: int) -> PopulationData:
    """Return the parents and the children of each family: family number i is row i of the table.

    The columns follow the rules of ``population/table.py``. What the table does not say is chosen here:

    - The whole income of the parents is wages, given for the year the benefits look at. Their pensions and
      their unemployment benefits are zero: otherwise OpenFisca looks for them, which takes four times longer.
    - Two parents who are neither married nor in a PACS make two tax households, and the children are on
      the declaration of parent 1. Family benefits add both declarations, so this choice changes nothing.
    - Parent 1 comes first, as the one responsible for the file: the woman in a couple of a woman and a man.
      Article R. 513-1 of the French code of social security names her when the couple does not choose.
    - A child whose job is paid too much, ``child_work`` 2, gives no right during the whole year. No other job
      changes anything, and no child has an income.
    - A child is born on the 15th. The rights then start the month after the birth, as in the law, and end
      with the month of the 20th birthday, one month too late.
    - A parent is born on 1 July, in the middle of the 5 years that ``age_1`` and ``age_2`` stand for.
    """
    parents = np.array(families["family_type"].to_pylist())
    couple, married = parents != "one parent", parents == "married or PACS"
    children = numbers(families, "children").astype(int)
    row = np.arange(families.num_rows)
    # Each person: the row of the family, then the place in it: parents 0 and 1, children from 2
    present = np.stack([row >= 0, couple, *(children >= child for child in range(1, MOST_CHILDREN + 1))])
    of, place = np.nonzero(present.T)
    parent, second = place < 2, place == 1

    born = np.stack(
        [
            *(_first_of(year - numbers(families, f"age_{who}") - 2, 7) for who in (1, 2)),
            *(
                _first_of(numbers(families, f"born_{child}"), numbers(families, f"month_{child}")) + 14
                for child in range(1, MOST_CHILDREN + 1)
            ),
        ]
    )
    nobody = np.zeros(len(row))
    job = np.stack(
        [nobody, nobody, *(numbers(families, f"child_work_{child}") for child in range(1, MOST_CHILDREN + 1))]
    )
    part = numbers(families, "part_1")[of]
    income = numbers(families, f"income_{year - INCOME_BEFORE}")[of]
    alone = second & ~married[of]
    persons = {
        "date_naissance": born[place, of],
        f"salaire_imposable:{year - INCOME_BEFORE}": income * np.where(second, 1 - part, part) * parent,
        f"chomage_imposable:{year - INCOME_BEFORE}": np.zeros(len(of)),
        f"retraite_imposable:{year - INCOME_BEFORE}": np.zeros(len(of)),
        "autonomie_financiere": job[place, of] == PAID_TOO_MUCH,
        "famille_id": of,
        "famille_role": np.where(parent, "parents", "enfants"),
        "foyer_fiscal_id": np.where(alone, of + len(row), of),
        "foyer_fiscal_role": np.where(parent, "declarants", "personnes_a_charge"),
        "menage_id": of,
        "menage_role": np.array(["personne_de_reference", "conjoint", "enfants"])[np.minimum(place, 2)],
    }
    return PopulationData(tables={"individu": pa.table(persons)})


def _first_of(year: np.ndarray, month: np.ndarray | int) -> np.ndarray:
    """Return the first day of these months. A child who does not exist has any date: nobody reads it."""
    months = (year.astype(int) - 1970) * 12 + np.maximum(np.asarray(month).astype(int), 1) - 1
    return np.asarray(months, "datetime64[M]").astype("datetime64[D]")
