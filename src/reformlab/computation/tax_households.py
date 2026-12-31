# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A table of tax households, and a changed income tax law, in the form that OpenFisca-France reads."""

from __future__ import annotations

from typing import Any

import numpy as np
import pyarrow as pa

from reformlab.computation.exceptions import ApiMappingError
from reformlab.computation.law_reforms import comparison
from reformlab.computation.types import PopulationData
from reformlab.data.weights import TAX_PARTS, numbers
from reformlab.templates.schema import LawReform
from reformlab.templates.tax_benefit import INCOME_YEAR
from reformlab.text import Text, number

_SITUATIONS = {"single": "celibataire", "couple": "marie", "widowed": "veuf"}
_BOXES = ("L", "P", "S", "T", "W")
_OPTIONAL = {"gifts": "f7uf", "care_home": "f7cd", "school_reduction": "reduction_enfants_scolarises"}
# What the words mean on a table of tax households: for the manifest of a run and the recipe of a population
TAX_HOUSEHOLD = Text(
    "Results are in tax households, the persons on one tax declaration, not in households: two partners who "
    "are neither married nor in a PACS count twice, an adult child on the declaration of their parents does "
    "not count.",
    "Les résultats sont en foyers fiscaux, c'est-à-dire les personnes d'une même déclaration de revenus, et "
    "non en ménages : deux partenaires ni mariés ni pacsés comptent pour deux, un enfant majeur rattaché à "
    "ses parents ne compte pas.",
)
REFERENCE_INCOME = Text(
    "The column income holds the reference tax income (revenu fiscal de référence). Benefits and tax credits "
    "are not counted.",
    "La colonne income contient le revenu fiscal de référence. Les prestations et les crédits d'impôt ne "
    "sont pas comptés.",
)
# The law only looks at which side of 18 and 65 an age is
_CHILD, _ADULT_CHILD, _DECLARANT, _RETIRED = 10, 20, 45, 75


def refuse_rows(name: Text) -> ApiMappingError:
    """Say why the reform *name* cannot be shown on rows that are not tax households."""
    return ApiMappingError(
        Text(
            "This population cannot show a reform of the income tax",
            "Cette population ne permet pas de simuler une réforme de l'impôt sur le revenu",
        ),
        Text(
            f"'{name.en}' changes what each tax declaration pays, and the rows of this population are "
            "households: nothing says who declares with whom, nor their wages and pensions",
            f"« {name.fr} » change ce que paie chaque déclaration de revenus, et les lignes de cette "
            "population sont des ménages : rien ne dit qui déclare avec qui, ni les salaires et les "
            "pensions",
        ),
        Text(
            "Choose a population of tax households, or a carbon tax",
            "Choisissez une population de foyers fiscaux, ou une taxe carbone",
        ),
    )


def as_openfisca_reads_it(households: pa.Table, year: int) -> PopulationData:
    """Return the persons of each tax household, and what it declares.

    The words and numbers follow the rules of ``population/table.py``. The two members of a couple
    share wages and pensions equally: the tax is on their sum.
    """
    situation, box = (np.array(households[name].to_pylist()) for name in ("situation", "half_part_box"))
    status = np.array([_SITUATIONS[word] for word in situation])
    couple = situation == "couple"
    over_65, children, shared, adults = (
        numbers(households, name).astype(int)
        for name in ("over_65", "children", "shared_children", "adult_children")
    )
    row = np.arange(households.num_rows)
    # Each kind of person: how many the tax households have, then their age
    ages = (_RETIRED, _DECLARANT, _CHILD, _CHILD, _ADULT_CHILD)
    counts = (over_65, 1 + couple - over_65, children, shared, adults)
    of = np.concatenate([np.repeat(row, count) for count in counts])
    kind = np.repeat(np.arange(len(ages)), [count.sum() for count in counts])
    age, declares = np.array(ages)[kind], kind < 2
    first = np.zeros(len(of), dtype=bool)
    first[np.unique(of, return_index=True)[1]] = True

    def of_each(name: str) -> np.ndarray:
        return np.where(declares, (numbers(households, name) / (1 + couple))[of], 0.0)

    persons = {
        "date_naissance": (np.datetime64(str(year), "Y") - age).astype("datetime64[D]"),
        "statut_marital": np.where(declares, status[of], _SITUATIONS["single"]),
        "garde_alternee": kind == 3,
        "salaire_imposable": of_each("wages"),
        "chomage_imposable": np.zeros(len(of)),  # OpenFisca would look for it in the taxes of 2017
        "retraite_imposable": of_each("pensions"),
        "foyer_fiscal_role": np.where(declares, "declarants", "personnes_a_charge"),
        "famille_role": np.where(declares, "parents", "enfants"),
        "menage_role": np.where(first, "personne_de_reference", np.where(declares, "conjoint", "enfants")),
        **{f"{group}_id": of for group in ("foyer_fiscal", "famille", "menage")},
    }
    overseas = _optional(households, "overseas_reduction")
    declared = {
        "foyer_fiscal_id": row,
        "revenus_capitaux_prelevement_forfaitaire_unique_ir": numbers(households, "flat_tax_income"),
        "residence_fiscale_guadeloupe": overseas == 30,  # Martinique and La Réunion have the same rate
        "residence_fiscale_guyane": overseas == 40,  # and so has Mayotte
        **{f"case{letter}": box == letter for letter in _BOXES},
        **{variable: _optional(households, name) for name, variable in _OPTIONAL.items()},
    }
    return PopulationData(tables={"individu": pa.table(persons), "foyer_fiscal": pa.table(declared)})


def _optional(households: pa.Table, name: str) -> np.ndarray:
    return numbers(households, name) if name in households.column_names else np.zeros(households.num_rows)


def check_income_and_parts(households: pa.Table, computed: pa.Table) -> None:
    """Refuse an income or parts that do not follow from the declaration: nothing replaces them silently.

    Raises:
        ApiMappingError: With the first tax household concerned, and what the law gives.
    """
    for name, margin in (("income", 1.0), (TAX_PARTS, 0.01)):
        given, right = numbers(households, name), numbers(computed, name)
        wrong = np.flatnonzero(~np.isclose(given, right, rtol=1e-6, atol=margin))
        if len(wrong):
            first = int(wrong[0])
            who, many = households["household_id"][first].as_py(), len(wrong) > 1
            says, gives = number(given[first], ",.2f"), number(right[first], ",.2f")
            concerned = number(len(wrong))
            raise ApiMappingError(
                Text(
                    f"{name} does not agree with the rest of the declaration",
                    f"{name} ne correspond pas au reste de la déclaration",
                ),
                Text(
                    f"Tax household {who} says {says.en}, and its family, wages, pensions and capital income "
                    f"give {gives.en} with the law of {INCOME_YEAR}. This concerns {concerned.en} tax "
                    f"household{'s' if many else ''}",
                    f"Le foyer fiscal {who} indique {says.fr}, alors que sa famille, ses salaires, ses "
                    f"pensions et ses revenus du capital donnent {gives.fr} avec la loi de {INCOME_YEAR}. "
                    + (
                        f"{concerned.fr} foyers fiscaux sont dans ce cas"
                        if many
                        else "C'est le seul foyer fiscal dans ce cas"
                    ),
                ),
                Text(
                    f"Correct {name}, or the other columns. The column income holds the reference tax income "
                    "(revenu fiscal de référence), after the allowances on wages and pensions",
                    f"Corrigez {name}, ou les autres colonnes. La colonne income contient le revenu fiscal "
                    "de référence, après les abattements sur les salaires et les pensions",
                ),
            )


def assumptions(reform: LawReform) -> dict[str, Any]:
    """Return what the manifest must say of a reform: the comparison, and what the words mean here."""
    return {
        **comparison(
            reform,
            Text(
                f"French income tax on the incomes of {INCOME_YEAR}, on the same tax households",
                f"Impôt sur le revenu de {INCOME_YEAR}, pour les mêmes foyers fiscaux",
            ),
        ),
        "tax_reform.unit": TAX_HOUSEHOLD,
        "tax_reform.income": REFERENCE_INCOME,
        "tax_reform.tax": Text(
            "The column disposable_income holds the column income minus the income tax. The column "
            "income_tax includes the flat tax of 12.8% on capital income, and the contribution on high "
            "incomes.",
            "La colonne disposable_income contient la colonne income moins l'impôt sur le revenu. La "
            "colonne income_tax comprend le prélèvement forfaitaire de 12,8 % sur les revenus du capital et "
            "la contribution exceptionnelle sur les hauts revenus.",
        ),
        "tax_reform.behaviour": Text(
            "Nobody works, declares or gives more or less because of the reform.",
            "La réforme ne change pas les comportements : personne ne travaille, ne déclare ni ne donne "
            "plus ou moins.",
        ),
    }
