# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Compare ``fr-households-2019`` with published figures. Nothing in the population is chosen to pass them.

The figures and their tolerances were fixed before the first build. A study made before with the same method
(``design/synthetic.md``) had already shown some of the gaps: energy labels by department, poverty, wealth by
age and spending by occupation.

Some checks use figures that the population is made from. They only prove that it is built as said, and their
source says so.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
from energy_voucher_recipe import POLICY, entitled, figures_of_2025
from fr_households_tables import (
    AGES_OF_BUDGET,
    AGES_OF_WEALTH,
    BUDGET,
    FAMILIES_OF_BUDGET,
    GROUPS,
    INCOMES,
    LABELS,
    OCCUPATIONS,
    WEALTH,
    budget,
    lines,
    sheet,
)
from fr_types_2019 import FOLDER as TYPES
from fr_types_2019 import income_figures
from french_figures import Compared, carbon_tax_figures, explained

from reformlab.data.weights import household_weights
from reformlab.population.synthesis import Check
from reformlab.text import Text, number

# Housing aid of tenants in 2019, all schemes: CNAF, copied in design/lot-15.md
HOUSING_AID_OF_TENANTS = 14.3e9
# What is known of the gap of a check that fails, by its English name
EXPLANATIONS: dict[str, Text] = {}

_NOT_EXPLAINED = Text("Not explained.", "Écart non expliqué.")
_PERCENT, _EUROS = Text("%", "%"), Text("EUR a year", "€ par an")
_MADE_FROM_IT = Text(
    ". The population is made from it: this proves the construction only",
    ". La population est faite avec : cela ne prouve que la construction",
)
# English and French words for the groups of the checks
_WORDS = {
    "all": Text("all persons", "toutes les personnes"),
    "owner": Text("owners", "propriétaires"),
    "social tenant": Text("tenants of social housing", "locataires du parc social"),
    "private tenant": Text("private tenants", "locataires du parc privé"),
    "man alone": Text("men alone", "hommes seuls"),
    "woman alone": Text("women alone", "femmes seules"),
    "couple": Text("couples without children", "couples sans enfant"),
    "couple with children": Text("couples with children", "couples avec enfants"),
    "one parent": Text("one-parent families", "familles monoparentales"),
    "other": Text("other households", "autres ménages"),
    "farmer": Text("farmers", "agriculteurs"),
    "shopkeeper or craftsman": Text("shopkeepers and craftsmen", "artisans et commerçants"),
    "manager": Text("managers", "cadres"),
    "intermediate": Text("intermediate occupations", "professions intermédiaires"),
    "employee": Text("employees", "employés"),
    "worker": Text("workers", "ouvriers"),
    "under 30": Text("under 30", "moins de 30 ans"),
    "70 or more": Text("70 or more", "70 ans ou plus"),
    "flat": Text("flats", "appartements"),
    "house": Text("houses", "maisons"),
}


def checks_of(table: pa.Table, files: Path) -> list[Check]:
    """Return every comparison. Those that fail say what is known of the reason."""
    homes = Households(table)
    figures = [
        *income_figures(table),
        *carbon_tax_figures(table, homes["income_decile"]),
        *figures_of_2025(table),
        *_voucher_of_the_types(table),
        *_energy_and_cars(homes, files),
        *_labels(homes, files),
        *_wealth(homes, files),
        *_spending(homes, files),
        *_rents(homes, files),
        *_low_incomes(homes, files),
    ]
    return explained(figures, EXPLANATIONS, _NOT_EXPLAINED)


class Households:
    """The table as columns of numbers and words, with means weighted by household or by person."""

    def __init__(self, table: pa.Table) -> None:
        self.table = table
        self.weights = household_weights(table)
        self.persons = self.weights * self["persons"]

    def __getitem__(self, name: str) -> np.ndarray:
        values = self.table[name].to_numpy()
        return values.astype(str) if values.dtype == object else values

    def mean(self, values: np.ndarray, who: np.ndarray | None = None) -> float:
        """Return the mean by household, of all or of some."""
        who = np.ones(len(values), dtype=bool) if who is None else who
        return float(np.average(values[who], weights=self.weights[who]))

    def split(
        self, name: Text, amounts: np.ndarray, by: np.ndarray, means: Mapping[Any, float], source: Text
    ) -> Compared:
        """Compare how an amount is split between groups with the published mean of each group.

        The result is the % of the amount that is in the right group. Only the split counts, not the total:
        prices and years differ between the sources. The tolerance is half of what would be in the wrong
        group if all the households had the same amount.
        """
        members = np.stack([by == group for group in means])
        published = members @ self.weights * list(means.values())

        def misplaced(some: np.ndarray) -> float:
            ours = members @ (self.weights * some)
            return float(np.abs(ours / ours.sum() - published / published.sum()).sum() / 2)

        found, same_for_all = misplaced(amounts), misplaced(np.ones(len(amounts)))
        return Compared(
            name, round(100 * (1 - found), 1), 100.0, _PERCENT, source, round(same_for_all / 2, 3)
        )


def _voucher_of_the_types(table: pa.Table) -> list[Compared]:
    here, there = (entitled(homes)[1].sum() for homes in (table, pq.read_table(TYPES / "data.parquet")))
    name = Text("Households entitled to the energy voucher in 2025, as in fr-types-2019",
                "Ménages ayant droit au chèque énergie en 2025, comme dans fr-types-2019")  # fmt: skip
    unit = Text("thousand households", "milliers de ménages")
    source = Text("our calculation on fr-types-2019", "notre calcul sur fr-types-2019")
    return [
        Compared(name, round(here / 1e3, 1), round(there / 1e3, 1), unit, source, 0.02, POLICY, ours=True)
    ]


def _energy_and_cars(homes: Households, files: Path) -> list[Compared]:
    """Compare who spends on energy with the budget survey of 2017, and who has the cars with the survey B."""
    motor = Text("Spending on motor fuels", "Dépense en carburants")
    at_home = Text("Spending on gas and oil at home", "Dépense de gaz et de fioul au logement")
    uses = (
        (motor, homes["spending_motor_fuels"], ("0722",)),
        (at_home, homes["spending_gas_and_oil"], ("0452", "0453")),
    )
    groups = {
        6: ("income_decile", range(1, 11), Text("tenth", "dixième")),
        5: ("family_of_budget", FAMILIES_OF_BUDGET, Text("kind of family", "type de famille")),
        2: ("age_of_budget", AGES_OF_BUDGET, Text("age", "tranche d'âge")),
    }
    figures = []
    for number_of_table, (column, names, by) in groups.items():
        for what, amounts, products in uses:
            tables = [budget(files / BUDGET, number_of_table, product) for product in products]
            means = {name: sum(one[str(n)] for one in tables) for n, name in enumerate(names, start=1)}
            placed = Text(
                f"{what.en} that is in the right group, by {by.en}",
                f"{what.fr} : part dans le bon groupe, par {by.fr}",
            )
            source = Text.same(f"Q, TM10{number_of_table}, 2017")
            figures.append(homes.split(placed, amounts, homes[column], means, source))
    tenths = pa_csv.read_csv(TYPES / "published_by_tenth.csv").to_pylist()
    cars = {line["tenth"]: line["cars_per_household"] for line in tenths}
    name = Text("Cars that are in the right tenth", "Voitures : part dans le bon dixième")
    source = Text("B, table 1", "B, tableau 1")
    return [*figures, homes.split(name, homes["cars"], homes["income_decile"], cars, source)]


def _labels(homes: Households, files: Path) -> list[Compared]:
    """Compare the homes labelled F or G by department, that no table gave, and by type of home."""
    leaking = np.isin(homes["energy_label"], ["F", "G"])
    by_department = {
        str(line[0])[:2]: float(line[2])
        for line in sheet(files / LABELS, "PassoiresDepartement")
        if line and str(line[0])[2:5] == " - "
    }
    named = {str(line[0]): line for line in sheet(files / LABELS, "LogementsRésidencesPrincipales") if line}
    where = Text("Homes labelled F or G that are in the right department",
                 "Logements classés F ou G : part dans le bon département")  # fmt: skip
    source = Text("T, by department", "T, par département")
    figures = [homes.split(where, leaking, homes["department"], by_department, source)]
    for ours, theirs in (("flat", "Appartement"), ("house", "Maison individuelle")):
        counts, words = [float(count) for count in named[theirs][1:8]], _WORDS[ours]
        figures.append(
            Compared(
                Text(f"Homes labelled F or G, {words.en}", f"Logements classés F ou G, {words.fr}"),
                round(100 * homes.mean(leaking, homes["dwelling"] == ours), 1),
                round(100 * sum(counts[5:]) / sum(counts), 1),
                Text("% of these homes", "% de ces logements"),
                Text(f"T, 2024{_MADE_FROM_IT.en}", f"T, 2024{_MADE_FROM_IT.fr}"),
                0.10,
            )
        )
    return figures


def _wealth(homes: Households, files: Path) -> list[Compared]:
    """Compare the mean wealth by age. The deciles by age are given, and not these means."""
    means = {str(line[0]): float(line[1]) for line in sheet(files / WEALTH, "Figure 2a")[3:] if len(line) > 4}
    wealth, ages, source = homes["wealth"], homes["age_of_wealth"], Text.same("W, figure 2a, 2021")
    figures = [
        Compared(
            Text(f"Mean wealth, {ours}", f"Patrimoine moyen, {theirs.lower()}"),
            *(round(homes.mean(wealth, ages == ours)), means[theirs], Text("EUR", "€"), source, 0.15),
        )
        for theirs, ours in AGES_OF_WEALTH.items()
    ]
    everyone = Text("Mean wealth of all households", "Patrimoine moyen de tous les ménages")
    return [
        *figures,
        Compared(everyone, round(homes.mean(wealth)), means["Ensemble"], Text("EUR", "€"), source, 0.15),
    ]


def _spending(homes: Households, files: Path) -> list[Compared]:
    """Compare what households spend by occupation, that is not used to give the spending."""
    means, source = budget(files / BUDGET, 3), Text.same("Q, TM103, 2017")
    return [
        Compared(
            Text(f"Mean spending, {_WORDS[name].en}", f"Dépenses moyennes, {_WORDS[name].fr}"),
            round(homes.mean(homes["spending"], homes["occupation"] == name)),
            *(means[str(code)], _EUROS, source, 0.10),
        )
        for code, name in OCCUPATIONS.items()
        if code < 7  # with those retired and without work, "other" is another group
    ]


def _rents(homes: Households, files: Path) -> list[Compared]:
    """Compare the mean rent of tenants with what they pay after housing aid, plus this aid."""
    tenants = np.isin(homes["tenure"], ["social tenant", "private tenant"])
    after_aid = budget(files / BUDGET, 7, "0411")["L"]
    published = after_aid + HOUSING_AID_OF_TENANTS / homes.weights[tenants].sum()
    return [
        Compared(
            Text("Mean rent of tenants, without charges", "Loyer moyen des locataires, sans les charges"),
            *(round(homes.mean(homes["rent"], tenants)), round(published), _EUROS),
            Text(
                "Q, TM107, 2017, after housing aid, plus the aid of 2019 (CNAF): our calculation",
                "Q, TM107, 2017, après aide au logement, plus l'aide de 2019 (CNAF) : notre calcul",
            ),
            0.15,
            ours=True,
        )
    ]


def _low_incomes(homes: Households, files: Path) -> list[Compared]:
    """Compare who is poor, before benefits and taxes and after, by tenure and by family.

    Housing aid needs the first ones: ``design/lot-15.md``, section 2, fixed the lines and the tolerances.
    """
    groups = {"all": "", **GROUPS["tenure"], **GROUPS["family"]}
    figures = []
    for file, column, before, points in (
        ("DEC", "declared_income", True, 3),
        ("DISP", "income", False, 2),
    ):
        (everyone,) = lines(files / INCOMES, f"FILO2019_{file}_METROPOLE.csv")
        (poor,) = lines(files / INCOMES, f"FILO2019_{file}_Pauvres_METROPOLE.csv")
        limit = 0.6 * float(everyone["Q219"])
        most = number(limit, ",.0f")
        by_unit = homes[column] / homes["consumption_units"]
        for group, prefix in groups.items():
            who = np.ones(len(by_unit), dtype=bool)
            for name in ("tenure", "family"):
                who = homes[name] == group if prefix and group in GROUPS[name] else who
            under, words = who & (by_unit < limit), _WORDS[group]
            share, median = float(poor[f"{prefix}TP6019"]), float(poor[f"{prefix}TP60Q219"])
            kind = (
                Text("declared income", "revenu déclaré")
                if before
                else Text("living standard", "niveau de vie")
            )
            source = Text(f"H2, {file}, 2019{_MADE_FROM_IT.en}", f"H2, {file}, 2019{_MADE_FROM_IT.fr}")
            figures.append(
                Compared(
                    Text(
                        f"Persons with a {kind.en} under {most.en} EUR by unit, {words.en}",
                        f"Personnes au {kind.fr} de moins de {most.fr} € par unité, {words.fr}",
                    ),
                    round(float(100 * homes.persons[under].sum() / homes.persons[who].sum()), 1),
                    share,
                    Text("% of these persons", "% de ces personnes"),
                    source,
                    points / share,
                )
            )
            if before:
                order = np.argsort(by_unit[under])
                reached = np.cumsum(homes.persons[under][order])
                found = by_unit[under][order][np.searchsorted(reached, reached[-1] / 2)]
                figures.append(
                    Compared(
                        Text(
                            f"Median {kind.en} under {most.en} EUR by unit, {words.en}",
                            f"{kind.fr.capitalize()} médian sous {most.fr} € par unité, {words.fr}",
                        ),
                        *(
                            round(float(found)),
                            median,
                            Text("EUR a year by unit", "€ par an et par unité"),
                            source,
                        ),
                        0.10,
                    )
                )
    return figures
