# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Build ``fr-types-2019``: 1,680 types of households, from published tables and national averages.

Then each type is split between the tax incomes of the homes of its tenth, for the energy voucher.

For each tenth of the standard of living and number of cars (40 lines), the tables that
SDES publishes with its mobility survey give the households, the energy of their cars and
the kilometres driven. Each line is then split between house or flat, heating energy and
surface, with the shares of the census among households with as many cars. Sources, method
and limits: ``data/populations/fr-types-2019/_sources.md``.

``fr_households_2019.py`` uses the same steps on real households of the survey.

Run: ``uv run python examples/populations/fr_types_2019.py``
"""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
from energy_voucher_recipe import checks_with_published_figures, in_a_cell, with_the_voucher
from french_figures import (
    BOTTLED_GAS,
    DECILES_2017,
    NO_COLUMN_FOR_BOTTLED_GAS,
    OTHER_DISTRIBUTION,
    POPULATIONS,
    SCALE,
    SOURCES,
    SPLIT,
    carbon_tax_checks,
    figures_by_tenth,
    households_adjust,
    in_french,
    national_figures,
)
from tax_income_of_homes import STEP, split_by_tax_income

from reformlab.data.weights import WEIGHT_COLUMN
from reformlab.population.library import RECIPE_FILE
from reformlab.population.synthesis import (
    Assumption,
    Check,
    Figure,
    Recipe,
    Step,
    even_tenths,
    scale_to_total,
    split_by_shares,
)
from reformlab.templates.current_law import CURRENT_LAW_RATE
from reformlab.text import Text, listed, number

ID = "fr-types-2019"
FOLDER = POPULATIONS / ID
NATIONAL = national_figures(FOLDER)

# Surface bands of the census, and the surface taken for each: the middle, 140 for the last one.
SURFACES = {
    "under 30 m2": 25,
    "30 to 39 m2": 35,
    "40 to 59 m2": 50,
    "60 to 79 m2": 70,
    "80 to 99 m2": 90,
    "100 to 119 m2": 110,
    "120 m2 or more": 140,
}
# The words shown for the values of the columns that come from the census.
VALUES = {
    "dwelling": {"house": Text("house", "maison"), "flat": Text("flat", "appartement")},
    "heating": {
        "gas": Text("gas", "gaz"),
        "oil": Text("heating oil or bottled gas", "fioul ou gaz en bouteille"),
        "other": Text("other", "autre"),
    },
    "surface_band": {
        "under 30 m2": Text("under 30 m²", "moins de 30 m²"),
        "30 to 39 m2": Text("30 to 39 m²", "30 à 39 m²"),
        "40 to 59 m2": Text("40 to 59 m²", "40 à 59 m²"),
        "60 to 79 m2": Text("60 to 79 m²", "60 à 79 m²"),
        "80 to 99 m2": Text("80 to 99 m²", "80 à 99 m²"),
        "100 to 119 m2": Text("100 to 119 m²", "100 à 119 m²"),
        "120 m2 or more": Text("120 m² or more", "120 m² ou plus"),
    },
}
CENSUS_ROWS_NEEDED = 100
# Income, conversions and published results, read in the same way for both populations.
SHARED_SOURCES = ("F", "S5", "S6", "S7", "S9", "S10", "S12")
FUELS = {"petrol": "energy_transport_fuel", "diesel": "energy_transport_diesel"}
FUEL_NAMES = {"petrol": Text("petrol", "essence"), "diesel": Text("diesel", "gazole")}
# What makes a household of the census like one of the population
KEYS = {"cars": Text("number of cars", "nombre de voitures")}
# In a tenth, the tax incomes are the same whatever the value of these columns
_SAME_TAX_INCOMES = ("cars", "dwelling", "heating", "surface_band")
RANGE_OF_LITRES = Text(
    "petrol 6.7 to 6.9, diesel 6.0 to 6.34 (E: all cars registered in France in 2019)",
    "essence de 6,7 à 6,9, gazole de 6,0 à 6,34 (E : toutes les voitures immatriculées en France en 2019)",
)
HEATING = ("energy_heating_fuel", "energy_natural_gas")
_HOMES = ("gas", "oil", "lpg")
KM_PER_CAR = {fuel: NATIONAL[f"km_per_{fuel}_car"] for fuel in FUELS}


def households_by_cars(national_km: Mapping[str, float] = KM_PER_CAR) -> tuple[pa.Table, Step]:
    """Return one line per tenth and number of cars, with the litres burnt in a year."""
    table = figures_by_tenth(FOLDER / "published_by_tenth.csv")
    none, one, two, three = (
        table[f"{name}_pct"] / 100 for name in ("no_car", "one_car", "two_cars", "three_cars_or_more")
    )
    # What "three cars or more" means on average, so that the cars of the tenth are all counted.
    three_or_more = (table["cars_per_household"] - one - 2 * two) / three

    # Cars of unknown energy are shared like the others. Electric cars and LPG are not counted.
    petrol_and_diesel = table["petrol_pct"] + table["diesel_pct"]
    share = {
        fuel: table[f"{fuel}_pct"] / petrol_and_diesel * (1 - table["other_energy_pct"] / 100)
        for fuel in FUELS
    }
    # The kilometres of a tenth are published for all its cars, and those of a diesel car for all
    # tenths: a diesel car drives 1.58 times as much as a petrol one in every tenth.
    mean_km = sum(share[fuel] * national_km[fuel] for fuel in FUELS) / sum(share.values())
    driven = table["cars_driven_thousand"] / (table["households_thousand"] * table["cars_per_household"])
    litres_per_car = {
        fuel: driven
        * share[fuel]
        * (table["km_per_car"] * national_km[fuel] / mean_km)
        * (NATIONAL[f"litres_per_100km_{fuel}"] / 100)
        for fuel in FUELS
    }

    units = [NATIONAL[f"consumption_units_tenth_{tenth}"] for tenth in range(1, 11)]
    cars = np.stack([np.zeros(10), np.ones(10), np.full(10, 2.0), three_or_more], axis=1)
    weights = np.stack([none, one, two, three], axis=1) * table["households_thousand"][:, None] * 1000
    lines = pa.table(
        {
            WEIGHT_COLUMN: weights.ravel(),
            "income_decile": np.repeat(np.arange(1, 11), 4),
            "cars": np.tile(np.arange(4), 10),
            "consumption_units": np.repeat(units, 4),
            **{column: (cars * litres_per_car[fuel][:, None]).ravel() for fuel, column in FUELS.items()},
        }
    )
    step = Step(
        Text(
            "Litres = cars x kilometres x litres per 100 km",
            "Litres = voitures x kilomètres x litres aux 100 km",
        ),
        Text(
            "One line per tenth and number of cars, from B. Cars that did not drive in the year and cars "
            "without petrol or diesel burn nothing.",
            "Une ligne par dixième et par nombre de voitures, d'après B. Les voitures qui n'ont pas roulé "
            "dans l'année et celles qui n'utilisent ni essence ni gazole ne consomment rien.",
        ),
        [
            Figure(Text("lines", "lignes"), lines.num_rows),
            Figure(Text("households", "ménages"), round(float(weights.sum()))),
        ],
    )
    return lines, step


def homes_heated_with(year: int) -> dict[str, float]:
    """Return the share of the main homes heated with gas, with oil (or bottled gas), or otherwise."""
    homes = {fuel: NATIONAL[f"homes_{fuel}_{year}"] / NATIONAL[f"homes_all_{year}"] for fuel in _HOMES}
    gas, oil = homes["gas"], homes["oil"] + homes["lpg"]
    return {"gas": gas, "oil": oil, "other": 1 - gas - oil}


def homes_of_2019(census: pa.Table) -> tuple[pa.Table, Step]:
    """Count the homes of the census, those of 2021 to 2025, with the heating energies of 2019."""
    before, after = homes_heated_with(2023), homes_heated_with(2019)
    factors = {energy: after[energy] / before[energy] for energy in before}
    count = census["count"].to_numpy() * [factors[energy] for energy in census["heating"].to_pylist()]
    step = Step(
        Text("Bring the homes back to 2019", "Retour aux logements de 2019"),
        Text(
            "One factor by heating energy on the homes of the census (C), whose middle year is 2023: the "
            "share of this energy among the main homes in 2019, over its share in 2023 (D).",
            "Un coefficient par énergie de chauffage sur les logements du recensement (C), dont l'année "
            "centrale est 2023 : la part de cette énergie parmi les résidences principales en 2019, divisée "
            "par sa part en 2023 (D).",
        ),
        [
            Figure(
                Text(
                    f"factor, {VALUES['heating'][energy].en}", f"coefficient, {VALUES['heating'][energy].fr}"
                ),
                round(factor, 4),
            )
            for energy, factor in factors.items()
        ],
    )
    return census.set_column(census.column_names.index("count"), "count", pa.array(count)), step


def add_heating_and_income(
    households: pa.Table,
    census: pa.Table,
    keys: Mapping[str, Text],
    surfaces: Mapping[str, float] = SURFACES,
) -> tuple[pa.Table, list[Step]]:
    """Give each household a dwelling, its gas and oil, and an income.

    ``households`` has ``income_decile``, ``consumption_units``, its motor fuels and the ``keys``
    of the ``census``, each with its words. The census counts dwellings by case (see ``split_by_shares``).
    """
    weights, tenth_factors = even_tenths(
        households[WEIGHT_COLUMN].to_numpy(), households["income_decile"].to_numpy()
    )
    homes, homes_step = homes_of_2019(census)
    column = households.column_names.index(WEIGHT_COLUMN)
    table, keys_used = split_by_shares(
        households.set_column(column, WEIGHT_COLUMN, pa.array(weights)),
        homes,
        list(keys),
        at_least=CENSUS_ROWS_NEEDED,
    )
    weights = table[WEIGHT_COLUMN].to_numpy()

    heat = national_figures(DECILES_2017)
    mj = 3.6e9  # MJ in a TWh
    totals = {
        "gas": ("energy_natural_gas", NATIONAL["residential_gas"] * mj / heat["gas_net_heat"]),
        "oil": (
            "energy_heating_fuel",
            (NATIONAL["residential_heating_oil"] + NATIONAL["residential_lpg"])
            * mj
            / heat["heating_oil_net_heat"],
        ),
    }
    surface = np.array([surfaces[band] for band in table["surface_band"].to_pylist()], dtype=float)
    heating = np.array(table["heating"].to_pylist())
    energy, per_m2 = {}, {}
    for fuel, (name, total) in totals.items():
        amounts, per_m2[fuel] = scale_to_total(np.where(heating == fuel, surface, 0.0), weights, total)
        energy[name] = np.round(amounts, 3)

    living = figures_by_tenth(DECILES_2017 / "published_by_decile.csv")["standard_of_living_eur"]
    units = table["consumption_units"].to_numpy()
    income, income_factor = scale_to_total(
        living[table["income_decile"].to_numpy() - 1] * units,
        weights,
        NATIONAL["mean_disposable_income"] * float(weights.sum()),
    )

    first = {
        "household_id": np.arange(1, table.num_rows + 1),
        WEIGHT_COLUMN: weights,
        "income": np.round(income, 2),
        "consumption_units": np.round(units, 4),
        **{name: np.round(table[name].to_numpy(), 3) for name in FUELS.values()},
        **energy,
    }
    others = [name for name in table.column_names if name not in first]
    built = pa.table({**first, **{name: table[name] for name in others}})
    alike = listed(list(keys.values()))
    return built, [
        Step(
            Text(
                "Scale each tenth to a tenth of the households",
                "Ajustement de chaque dixième à un dixième des ménages",
            ),
            Text(
                "One factor per tenth on the weights, because the tenths of the survey are uneven.",
                "Un coefficient par dixième sur les poids, car les dixièmes de l'enquête sont inégaux.",
            ),
            [
                Figure(
                    Text(f"factor of tenth {tenth}", f"coefficient du {in_french(tenth)}"), round(factor, 4)
                )
                for tenth, factor in tenth_factors.items()
            ],
        ),
        homes_step,
        Step(
            SPLIT,
            Text(
                "Each line becomes one line per dwelling (house or flat), heating energy and surface band, "
                f"with the shares of these homes among households with the same {alike.en}. The last "
                f"of these is dropped while fewer than {CENSUS_ROWS_NEEDED} census lines are alike.",
                "Chaque ligne devient une ligne par logement (maison ou appartement), énergie de chauffage "
                "et tranche de surface, selon la part de ces logements parmi les ménages qui se ressemblent "
                f"par : {alike.fr}. Le dernier de ces critères est abandonné tant que moins de "
                f"{CENSUS_ROWS_NEEDED} lignes du recensement se ressemblent.",
            ),
            [
                Figure(Text("lines", "lignes"), built.num_rows),
                *(
                    Figure(
                        Text(
                            f"lines split with {size} of these {len(keys)}",
                            f"lignes réparties avec {size} de ces {len(keys)} critères",
                        )
                        if len(keys) > 1
                        else Text("lines split this way", "lignes réparties ainsi"),
                        lines,
                    )
                    for size, lines in keys_used.items()
                    if lines
                ),
            ],
        ),
        Step(
            SCALE,
            Text(
                "Gas and oil are proportional to the surface of the homes heated with them, with one factor "
                "each so that the national total of 2019 is the published one (D).",
                "Le gaz et le fioul sont proportionnels à la surface des logements qu'ils chauffent, avec un "
                "coefficient pour chacun afin que le total national de 2019 soit le total publié (D).",
            ),
            [
                Figure(Text("m³ of gas per m²", "m³ de gaz par m²"), round(per_m2["gas"], 3)),
                Figure(Text("litres of oil per m²", "litres de fioul par m²"), round(per_m2["oil"], 3)),
            ],
        ),
        Step(
            SCALE,
            Text(
                "Income is the mean standard of living of the tenth (S7) times the consumption units of the "
                "household, with one factor so that the mean income is the published one of 2018 (S6).",
                "Le revenu est le niveau de vie moyen du dixième (S7) multiplié par les unités de "
                "consommation du ménage, avec un coefficient afin que le revenu moyen soit celui publié "
                "pour 2018 (S6).",
            ),
            [
                Figure(Text("factor", "coefficient"), round(income_factor, 4)),
                Figure(Text("mean income in EUR", "revenu moyen en €"), NATIONAL["mean_disposable_income"]),
            ],
        ),
    ]


def shared_assumptions(link: Text, link_range: Text) -> list[Assumption]:
    """The assumptions of the steps that both populations share."""
    limits = listed(
        [number(one) for one in (11_210, 14_150, 16_680, 18_990, 21_250, 23_750, 26_680, 30_820, 39_130)]
    )
    return [
        Assumption(
            "heating_link",
            Text(
                "How a home and its heating depend on the household",
                "Lien entre le ménage, son logement et son chauffage",
            ),
            link,
            None,
            link_range,
            source=Text("C for the shares", "C pour les parts"),
            assumption=Text(
                "No public file gives both the income and the heating of a household. Two "
                "households alike in the other columns are supposed to have the same heating and the same "
                "surface whatever their income.",
                "Aucun fichier public ne donne à la fois le revenu et le chauffage d'un ménage. On suppose "
                "que deux ménages semblables dans les autres colonnes ont le même chauffage et la même "
                "surface, quel que soit leur revenu.",
            ),
        ),
        Assumption(
            "homes_of_2019",
            Text(
                "Homes heated with oil, over those of the census of 2021 to 2025",
                "Logements chauffés au fioul en 2019, par rapport au recensement de 2021 à 2025",
            ),
            round(homes_heated_with(2019)["oil"] / homes_heated_with(2023)["oil"], 2),
            Text("times", "fois"),
            Text(
                "1 (homes as counted) to 1.33. With 1, each home heated with oil burns a third more of it; "
                "the total does not move, and tenths by less than 1%",
                "de 1 (logements tels que recensés) à 1,33. Avec 1, chaque logement chauffé au fioul en "
                "consomme un tiers de plus ; le total ne change pas, et chaque dixième change de moins de 1 "
                "%",
            ),
            source=Text("D for the homes of 2019 and 2023", "D pour les logements de 2019 et de 2023"),
            assumption=Text(
                "Oil heating went back as fast in houses and flats, in every department and for "
                "every household.",
                "Le chauffage au fioul a reculé aussi vite dans les maisons et dans les appartements, dans "
                "chaque département et pour chaque ménage.",
            ),
        ),
        Assumption(
            "heating_use",
            Text("Gas and oil used by square metre", "Gaz et fioul consommés par mètre carré"),
            Text(
                "the same in every home heated with that energy",
                "les mêmes dans chaque logement chauffé avec cette énergie",
            ),
            None,
            Text(
                "from the same use by square metre to the same use by home",
                "de la même consommation par mètre carré à la même consommation par logement",
            ),
            source=Text("D for the national totals", "D pour les totaux nationaux"),
            assumption=Text(
                "The census measures no consumption. Gas for cooking or hot water in a home heated "
                "otherwise is counted in the homes heated with gas.",
                "Le recensement ne mesure pas les consommations. Le gaz de la cuisson ou de l'eau chaude, "
                "dans un logement chauffé autrement, est compté dans les logements chauffés au gaz.",
            ),
        ),
        Assumption(
            "surfaces",
            Text(
                "Surface taken for each band of the census",
                "Surface retenue pour chaque tranche du recensement",
            ),
            list(SURFACES.values()),
            Text.same("m²"),
            Text("last band: 130 to 160 m²", "dernière tranche : de 130 à 160 m²"),
            source=Text("C for the bands", "C pour les tranches"),
            assumption=Text(
                "Middle of each band. The last one, 120 m² or more, has no middle.",
                "Milieu de chaque tranche. La dernière, 120 m² ou plus, n'a pas de milieu.",
            ),
        ),
        Assumption(
            "oil_products",
            *BOTTLED_GAS,
            source=Text(
                "D for the quantity, S5 for the CO2: 73.7 tCO2/TJ for heating oil, 65.5 for LPG",
                "D pour la quantité, S5 pour le CO2 : 73,7 tCO2/TJ pour le fioul, 65,5 pour le GPL",
            ),
            assumption=NO_COLUMN_FOR_BOTTLED_GAS,
        ),
        Assumption(
            "income_in_a_tenth",
            Text("Income of the households of a tenth", "Revenu des ménages d'un même dixième"),
            Text(
                "all at the mean standard of living of their tenth",
                "tous au niveau de vie moyen de leur dixième",
            ),
            Text("EUR a year by consumption unit", "€ par an et par unité de consommation"),
            Text(
                f"limits between tenths before scaling: {limits.en}",
                f"limites entre dixièmes avant ajustement : {limits.fr}",
            ),
            source=Text.same("S7, figure 1, 2018"),
            assumption=Text(
                "The survey gives the tenth of a household, not its income. The tenths of S7 are "
                "tenths of persons, those of the survey tenths of households.",
                "L'enquête donne le dixième d'un ménage, pas son revenu. Les dixièmes de S7 sont des "
                "dixièmes de personnes, ceux de l'enquête des dixièmes de ménages.",
            ),
        ),
        Assumption(
            "even_tenths",
            Text("Households in each tenth", "Ménages dans chaque dixième"),
            10,
            Text("% of households", "% des ménages"),
            Text(
                "in the survey: 13.9% in tenth 7, 6.5% in tenth 8, 9.6 to 10.4% in the others",
                "dans l'enquête : 13,9 % dans le 7e dixième, 6,5 % dans le 8e, de 9,6 à 10,4 % dans les "
                "autres",
            ),
            source=Text("B, table 1", "B, tableau 1"),
            assumption=Text(
                "The tenths of the survey come from declared incomes, often rounded. Without this "
                "step the tool would show no household in some tenths.",
                "Les dixièmes de l'enquête viennent de revenus déclarés, souvent arrondis. Sans cette étape, "
                "l'outil ne montrerait aucun ménage dans certains dixièmes.",
            ),
        ),
    ]


def shared_warnings() -> list[Text]:
    return [
        Text(
            "The years are mixed: cars and kilometres from May 2018 to April 2019, energy at home in 2019, "
            "income in 2018, homes from 2021 to 2025 with the heating energies of 2019.",
            "Les années sont mêlées : voitures et kilomètres de mai 2018 à avril 2019, énergie du logement "
            "en 2019, revenus de 2018, logements de 2021 à 2025 avec les énergies de chauffage de 2019.",
        ),
        Text(
            "Mainland France only. Motorcycles are not counted.",
            "France métropolitaine seulement. Les deux-roues motorisés ne sont pas comptés.",
        ),
        Text(
            "Tenths 9 and 10 pay less here than in a published study (S12): do not conclude on them.",
            "Les 9e et 10e dixièmes paient ici moins que dans une étude publiée (S12) : ne tirez pas de "
            "conclusion à leur sujet.",
        ),
        Text(
            "No public file gives both the income and the heating of a household: here, heating does not "
            "depend directly on income. Do not conclude on the two together.",
            "Aucun fichier public ne donne à la fois le revenu et le chauffage d'un ménage : ici, le "
            "chauffage ne dépend pas directement du revenu. Ne tirez pas de conclusion sur les deux à la "
            "fois.",
        ),
    ]


def known_gaps() -> dict[str, Text]:
    """The published amounts that neither population reproduces, with what is known of the reason."""
    rich = Text(
        "Not explained in full. Homes and their heating do not depend directly on income here (see the "
        "first assumptions), which may hide part of what these households burn. S12 describes the "
        "survey of 2011, not 2019.",
        "Écart expliqué en partie seulement. Le logement et son chauffage ne dépendent pas directement du "
        "revenu ici (voir les hypothèses), ce qui peut masquer une partie de la consommation de ces "
        "ménages. S12 décrit l'enquête de 2011, pas l'année 2019.",
    )
    return {
        "Tax paid on energy at home": Text(
            "Not explained. Homes burn here what D measured in 2019. S9 was "
            "written in March 2019, so its amount is a forecast, and its table on homes could not be read.",
            "Écart non expliqué. Les logements consomment ici ce que D a mesuré en 2019. S9 date de mars "
            "2019 : son montant est donc une prévision, et son tableau sur les logements n'a pas pu être lu.",
        ),
        "Tax paid by tenth 9": rich,
        "Tax paid by tenth 10": rich,
    }


def heating_checks(households: pa.Table) -> list[Check]:
    """Compare the homes heated with each fuel with the published ones of 2019."""
    weights, heating = households[WEIGHT_COLUMN].to_numpy(), np.array(households["heating"].to_pylist())
    gas, oil = (
        Text("Homes heated with gas", "Logements chauffés au gaz"),
        Text("Homes heated with oil or bottled gas", "Logements chauffés au fioul ou au gaz en bouteille"),
    )
    published = {
        "gas": (gas, NATIONAL["homes_gas_2019"]),
        "oil": (oil, NATIONAL["homes_oil_2019"] + NATIONAL["homes_lpg_2019"]),
    }
    return [
        Check(
            name,
            round(float(weights[heating == energy].sum()) / 1e6, 4),
            round(homes / 1000, 2),
            Text("million homes", "millions de logements"),
            Text("D, sheet parc_residences, 2019", "D, feuille parc_residences, 2019"),
            0.10,
            Text(
                "Almost true by construction: the shares were brought to those of this source. It checks the "
                "step, not the population.",
                "Presque vrai par construction : les parts ont été ramenées à celles de cette source. Cette "
                "comparaison vérifie l'étape, pas la population.",
            ),
        )
        for energy, (name, homes) in published.items()
    ]


def factors_by_tenth(table: pa.Table, other: pa.Table, columns: Sequence[str]) -> dict[str, list[float]]:
    """Say by how much each tenth burns more or less in another version of the population."""

    def burnt(households: pa.Table, column: str) -> np.ndarray:
        amounts = households[column].to_numpy() * households[WEIGHT_COLUMN].to_numpy()
        return np.bincount(households["income_decile"].to_numpy(), amounts)[1:]

    return {name: np.round(burnt(other, name) / burnt(table, name), 4).tolist() for name in columns}


def shared_variants(
    table: pa.Table,
    checks: Sequence[Check],
    households: pa.Table,
    census: pa.Table,
    keys: Mapping[str, Text],
) -> list[dict[str, Any]]:
    """What else the uncertain inputs of both populations could be: the range of their results.

    The last three arguments are those that gave ``table`` with ``add_heating_and_income``.
    """
    paid = {check.name.en: check for check in checks}
    motor, homes = (paid[f"Tax paid on {name}"] for name in ("motor fuels", "energy at home"))
    tenths = [paid[f"Tax paid by tenth {tenth}"] for tenth in range(1, 11)]
    same_total = sum(check.obtained for check in tenths) / sum(check.published for check in tenths)
    other_split = [round(check.published / check.obtained * same_total, 4) for check in tenths]
    same_homes, _ = add_heating_and_income(households, census.drop_columns(list(keys)), {})
    same_use, _ = add_heating_and_income(households, census, keys, dict.fromkeys(SURFACES, 1.0))

    national_2017 = national_figures(DECILES_2017)
    m3_per_mwh = national_2017["gas_net_per_gross_mwh"] * 1000 / national_2017["gas_net_heat"]
    transport, housing = (national_2017[f"elasticity_{use}"] for use in ("transport", "housing"))
    prices = {
        FUELS["petrol"]: (transport, NATIONAL["price_petrol"]),
        FUELS["diesel"]: (transport, NATIONAL["price_diesel"]),
        "energy_heating_fuel": (housing, NATIONAL["price_heating_oil"]),
        "energy_natural_gas": (housing, round(NATIONAL["price_gas"] / m3_per_mwh, 4)),
    }
    return [
        {
            "name": "all_cars_litres",
            "label": Text(
                "Fuel used per 100 km by all cars registered in France, company cars included",
                "Consommation aux 100 km de toutes les voitures immatriculées en France, voitures "
                "d'entreprise comprises",
            ),
            "source": Text("E, table G3.b, 2019", "E, tableau G3.b, 2019"),
            "scale": {
                column: round(
                    NATIONAL[f"traffic_litres_per_100km_{fuel}"] / NATIONAL[f"litres_per_100km_{fuel}"], 4
                )
                for fuel, column in FUELS.items()
            },
        },
        {
            "name": "official_total",
            "label": Text(
                "Same total as the official estimate for 2019, which is higher",
                "Même total que l'estimation officielle pour 2019, plus élevée",
            ),
            "source": Text(
                "S9, table 3 for motor fuels and part 2.1 for homes",
                "S9, tableau 3 pour les carburants et partie 2.1 pour les logements",
            ),
            "scale": {
                **dict.fromkeys(FUELS.values(), round(motor.published / motor.obtained, 4)),
                **dict.fromkeys(HEATING, round(homes.published / homes.obtained, 4)),
            },
        },
        {
            "name": "other_distribution",
            "label": OTHER_DISTRIBUTION,
            "source": Text("S12, graph 6, survey of 2011", "S12, graphique 6, enquête de 2011"),
            "scale": dict.fromkeys((*FUELS.values(), *HEATING), other_split),
        },
        {
            "name": "same_homes",
            "label": Text(
                "Same kinds of homes and heating in every household, with or without a car",
                "Mêmes logements et mêmes chauffages pour tous les ménages, avec ou sans voiture",
            ),
            "source": Text(
                "C for the shares, all households together", "C pour les parts, tous ménages confondus"
            ),
            "scale": factors_by_tenth(table, same_homes, HEATING),
        },
        {
            "name": "same_use_by_home",
            "label": Text(
                "Same quantity in every home heated with gas, or with oil, whatever its surface",
                "Même quantité dans chaque logement chauffé au gaz, ou au fioul, quelle que soit sa surface",
            ),
            "source": Text("D for the national totals", "D pour les totaux nationaux"),
            "scale": factors_by_tenth(table, same_use, HEATING),
        },
        {
            "name": "behavioural_response",
            "label": households_adjust(CURRENT_LAW_RATE, 2019),
            "source": Text(
                "S10 for elasticities, F for the prices of 2019, S9 for the rate of 2019",
                "S10 pour les élasticités, F pour les prix de 2019, S9 pour le taux de 2019",
            ),
            "observed_rate": CURRENT_LAW_RATE,
            "vat": national_2017["vat"] / 100,
            "price_response": {
                column: {"elasticity": elasticity, "price": price}
                for column, (elasticity, price) in prices.items()
            },
        },
    ]


def build() -> tuple[pa.Table, Recipe, list[dict[str, Any]]]:
    """Compute the population, its recipe and its variants from the tables of the folder."""
    lines, first_step = households_by_cars()
    census = pa_csv.read_csv(FOLDER / "census_2023.csv")
    table, steps = add_heating_and_income(lines, census, KEYS)
    recipe = Recipe(
        id=ID,
        title=Text("French households in 1,680 types, 2019", "Ménages français en 1\u00a0680 types, 2019"),
        description=Text(
            "Households of mainland France by standard of living, number of cars, home and heating. A type "
            "stands for up to 208,000 households that burn as much. Each type is then split between tax "
            "incomes, for the energy voucher: one line for each. Built from tables published by SDES and "
            "INSEE, and from the census, so it does not show the other differences inside a type.",
            "Ménages de France métropolitaine selon leur niveau de vie, leur nombre de voitures, leur "
            "logement et leur chauffage. Un type représente jusqu'à 208\u00a0000 ménages, qui consomment "
            "tous autant. Chaque type est ensuite réparti entre des revenus fiscaux, pour le chèque "
            "énergie : une ligne pour chacun. Construite à partir de tableaux publiés par le SDES et "
            "l'INSEE, et du recensement : elle ne montre donc pas les autres différences à l'intérieur "
            "d'un type.",
        ),
        years=[2019],
        sources=[SOURCES[name] for name in ("A", "B", "C", "D", "E", *SHARED_SOURCES)],
        steps=[first_step, *steps],
        assumptions=[
            Assumption(
                "litres_per_100km",
                Text("Fuel used by the cars of households", "Consommation des voitures des ménages"),
                [Figure(FUEL_NAMES[fuel], NATIONAL[f"litres_per_100km_{fuel}"]) for fuel in FUELS],
                Text("litres per 100 km", "litres aux 100 km"),
                RANGE_OF_LITRES,
                source=Text(
                    "A: mean of the answers of the survey, computed by fr_households_2019.py, because no "
                    "published table of the survey gives it",
                    "A : moyenne des réponses à l'enquête, calculée par fr_households_2019.py, car aucun "
                    "tableau publié de l'enquête ne la donne",
                ),
                assumption=Text("The same for every tenth.", "La même pour chaque dixième."),
            ),
            Assumption(
                "km_by_energy",
                Text(
                    "A diesel car drives more than a petrol one",
                    "Une voiture au gazole roule plus qu'une voiture à essence",
                ),
                round(NATIONAL["km_per_diesel_car"] / NATIONAL["km_per_petrol_car"], 2),
                Text("times the kilometres of a petrol car", "fois les kilomètres d'une voiture à essence"),
                Text(
                    "1 (as much) to 1.58 (as published for all households)",
                    "de 1 (autant) à 1,58 (rapport publié pour l'ensemble des ménages)",
                ),
                source=Text("B, table 4.3", "B, tableau 4.3"),
                assumption=Text(
                    "The same ratio in every tenth: the table by tenth does not tell energies apart.",
                    "Le même rapport dans chaque dixième : le tableau par dixième ne distingue pas les "
                    "énergies.",
                ),
            ),
            Assumption(
                "consumption_units",
                Text(
                    "Consumption units of a household of each tenth",
                    "Unités de consommation d'un ménage de chaque dixième",
                ),
                [NATIONAL[f"consumption_units_tenth_{tenth}"] for tenth in range(1, 11)],
                Text("consumption units", "unités de consommation"),
                Text(
                    "tenths 1 to 10 in the survey of 2011 (S12, table 1): from 1.89 to 1.54",
                    "du 1er au 10e dixième dans l'enquête de 2011 (S12, tableau 1) : de 1,89 à 1,54",
                ),
                source=Text(
                    "A: mean of each tenth, computed by fr_households_2019.py",
                    "A : moyenne de chaque dixième, calculée par fr_households_2019.py",
                ),
                assumption=Text(
                    "The same for every household of a tenth, whatever its number of cars. It changes "
                    "the income, not the tax.",
                    "Les mêmes pour chaque ménage d'un dixième, quel que soit son nombre de voitures. Cela "
                    "change le revenu, pas la taxe.",
                ),
            ),
            Assumption(
                "km_by_car",
                Text(
                    "Every car of a tenth drives as much", "Toutes les voitures d'un dixième roulent autant"
                ),
                Text(
                    "the same for the only car of a household and for each of three",
                    "autant pour l'unique voiture d'un ménage que pour chacune de trois",
                ),
                None,
                Text(
                    "not in the tables of B used here, which give the kilometres by tenth",
                    "absentes des tableaux de B utilisés ici, qui donnent les kilomètres par dixième",
                ),
                source=Text("B, table 4.2", "B, tableau 4.2"),
                assumption=Text(
                    "The tax on motor fuels is therefore proportional to the number of cars. "
                    "fr-households-2019 has the kilometres of each car.",
                    "La taxe sur les carburants est donc proportionnelle au nombre de voitures. "
                    "fr-households-2019 donne les kilomètres de chaque voiture.",
                ),
            ),
            *shared_assumptions(
                Text(
                    "same shares among households with the same number of cars",
                    "mêmes parts pour les ménages qui ont le même nombre de voitures",
                ),
                Text(
                    "from the same shares for all households to the groups of fr-households-2019",
                    "des mêmes parts pour tous les ménages aux groupes de fr-households-2019",
                ),
            ),
        ],
        checks=[
            *carbon_tax_checks(table, table["income_decile"].to_numpy(), known_gaps()),
            *heating_checks(table),
        ],
        warnings=shared_warnings(),
        values=VALUES,
    )
    same_km, _ = households_by_cars(dict.fromkeys(FUELS, 1.0))
    variants = [
        *shared_variants(table, recipe.checks, lines, census, KEYS),
        {
            "name": "same_km",
            "label": Text(
                "A diesel car drives as much as a petrol one",
                "Une voiture au gazole roule autant qu'une voiture à essence",
            ),
            "source": Text(
                "B, table 4.3 for all households, not by tenth",
                "B, tableau 4.3 pour l'ensemble des ménages, pas par dixième",
            ),
            "scale": factors_by_tenth(lines, same_km, list(FUELS.values())),
        },
    ]
    return table, recipe, variants


def about_the_voucher(table: pa.Table) -> tuple[Step, list[Check], list[Text]]:
    """Say how the types were split between tax incomes, and what the result is worth."""
    step = Step(
        Text("Split each type by tax income", "Répartition de chaque type par revenu fiscal"),
        in_a_cell(
            Text(
                "Each type is split like the homes of its tenth: by size of the tax household and by tax "
                f"income, in cells of {STEP} EUR by tax unit. The number of households of a type does not "
                "change, nor what they burn. A share under 0.01 % of a tenth is left to the others.",
                "Chaque type est réparti comme les logements de son dixième : par taille du foyer fiscal et "
                f"par revenu fiscal, en tranches de {STEP} € par unité. Le nombre de ménages d'un type ne "
                "change pas, ni ce qu'ils consomment. Une part inférieure à 0,01 % d'un dixième est laissée "
                "aux autres.",
            )
        ),
        [Figure(Text("lines", "lignes"), table.num_rows)],
    )
    warnings = [
        Text(
            "Energy voucher: in a tenth, all types of households have the same tax incomes. Do not conclude "
            "on who is entitled to it by car, home or heating.",
            "Chèque énergie : dans un dixième, tous les types de ménages ont les mêmes revenus fiscaux. Ne "
            "concluez pas sur ceux qui y ont droit selon la voiture, le logement ou le chauffage.",
        ),
        Text(
            "Energy voucher: a ceiling moved by less than 50 EUR by tax unit means nothing here. Compared "
            "with a calculation every 10 EUR, a change of the ceilings is right to within 20,000 households "
            "and 1.3 million EUR. This is on top of the range.",
            "Chèque énergie : déplacer un plafond de moins de 50 € par unité ne veut rien dire ici. Par "
            "rapport à un calcul tous les 10 €, l'effet d'un changement de plafonds est juste à 20 000 "
            "ménages et 1,3 million d'euros près. Cette erreur s'ajoute à la fourchette.",
        ),
    ]
    return step, checks_with_published_figures(table), warnings


def main(folder: Path = FOLDER) -> None:
    types, recipe, variants = build()
    make = partial(split_by_tax_income, types)
    table = with_the_voucher(folder, recipe, variants, make, about_the_voucher, _SAME_TAX_INCOMES)
    print(f"{types.num_rows} types of households, {table.num_rows} lines written to {folder}")
    for check in json.loads((folder / RECIPE_FILE).read_text(encoding="utf-8"))["checks"]:
        name, gap = check["name"]["en"], check["obtained"] / check["published"] - 1
        print(f"{name:<80} {check['obtained']:9.2f} {check['published']:9.2f} {gap:+.0%} {check['passed']}")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:2]))
