# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Build ``fr-types-2019``: 1,680 types of households, from published tables and national averages.

For each tenth of the standard of living and number of cars (40 lines), the tables that
SDES publishes with its mobility survey give the households, the energy of their cars and
the kilometres driven. Each line is then split between house or flat, heating energy and
surface, with the shares of the census among households with as many cars. Sources, method
and limits: ``data/populations/fr-types-2019/_sources.md``.

``fr_households_2019.py`` uses the same steps on real households of the survey.

Run: ``uv run python examples/populations/fr_types_2019.py``
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
from french_figures import (
    DECILES_2017,
    POPULATIONS,
    SOURCES,
    carbon_tax_checks,
    figures_by_tenth,
    national_figures,
)

from reformlab.data.weights import WEIGHT_COLUMN
from reformlab.population.synthesis import (
    Assumption,
    Recipe,
    Step,
    even_tenths,
    scale_to_total,
    split_by_shares,
    write_population,
)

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
CENSUS_ROWS_NEEDED = 100
# Income, conversions and published results, read in the same way for both populations.
SHARED_SOURCES = ("S5", "S6", "S7", "S9", "S12")
FUELS = {"petrol": "energy_transport_fuel", "diesel": "energy_transport_diesel"}


def households_by_cars() -> tuple[pa.Table, Step]:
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
    national_km = {fuel: NATIONAL[f"km_per_{fuel}_car"] for fuel in FUELS}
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
        "litres = cars x kilometres x litres per 100 km",
        "One line per tenth and number of cars, from B. Cars that did not drive in the year and cars "
        "without petrol or diesel burn nothing.",
        {"lines": lines.num_rows, "households": round(float(weights.sum()))},
    )
    return lines, step


def add_heating_and_income(
    households: pa.Table, census: pa.Table, keys: Sequence[str]
) -> tuple[pa.Table, list[Step]]:
    """Give each household a dwelling, its gas and oil, and an income.

    ``households`` has ``income_decile``, ``consumption_units``, its motor fuels and the ``keys``
    of the ``census``, which counts dwellings by case (see ``split_by_shares``).
    """
    weights, tenth_factors = even_tenths(
        households[WEIGHT_COLUMN].to_numpy(), households["income_decile"].to_numpy()
    )
    column = households.column_names.index(WEIGHT_COLUMN)
    table, keys_used = split_by_shares(
        households.set_column(column, WEIGHT_COLUMN, pa.array(weights)),
        census,
        keys,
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
    surface = np.array([SURFACES[band] for band in table["surface_band"].to_pylist()], dtype=float)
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
    return built, [
        Step(
            "scale each tenth to a tenth of the households",
            "One factor per tenth on the weights, because the tenths of the survey are uneven.",
            {f"factor of tenth {tenth}": round(factor, 4) for tenth, factor in tenth_factors.items()},
        ),
        Step(
            "split by shares",
            "Each line becomes one line per dwelling (house or flat), heating energy and surface band, "
            f"with the shares of the census (C) among households with the same {', '.join(keys)}. The last "
            f"of these is dropped while fewer than {CENSUS_ROWS_NEEDED} census lines are alike.",
            {
                "lines": built.num_rows,
                **{f"lines split with {size} of these {len(keys)}": n for size, n in keys_used.items() if n},
            },
        ),
        Step(
            "scale to a total",
            "Gas and oil are proportional to the surface of the homes heated with them, with one factor "
            "each so that the national total of 2019 is the published one (D).",
            {"m3 of gas per m2": round(per_m2["gas"], 3), "litres of oil per m2": round(per_m2["oil"], 3)},
        ),
        Step(
            "scale to a total",
            "Income is the mean standard of living of the tenth (S7) times the consumption units of the "
            "household, with one factor so that the mean income is the published one of 2018 (S6).",
            {"factor": round(income_factor, 4), "mean income in EUR": NATIONAL["mean_disposable_income"]},
        ),
    ]


def shared_assumptions(link: str, link_range: str) -> list[Assumption]:
    """The assumptions of the steps that both populations share."""
    return [
        Assumption(
            "heating_link",
            "How a home and its heating depend on the household",
            link,
            "",
            link_range,
            source="C for the shares",
            assumption="No public file gives both the income and the heating of a household. Two "
            "households alike in the other columns are supposed to have the same heating and the same "
            "surface whatever their income.",
        ),
        Assumption(
            "heating_use",
            "Gas and oil used by square metre",
            "the same in every home heated with that energy",
            "",
            "from the same use by square metre to the same use by home",
            source="D for the national totals",
            assumption="The census measures no consumption. Gas for cooking or hot water in a home heated "
            "otherwise is counted in the homes heated with gas.",
        ),
        Assumption(
            "surfaces",
            "Surface taken for each band of the census",
            list(SURFACES.values()),
            "m2",
            "last band: 130 to 160 m2",
            source="C for the bands",
            assumption="Middle of each band. The last one, 120 m2 or more, has no middle.",
        ),
        Assumption(
            "oil_products",
            "Bottled and tank gas counted as heating oil",
            "same energy, in litres of heating oil",
            "",
            "0 to 11 % less CO2 from these homes for the part that is bottled or tank gas",
            source="D for the quantity, S5 for the CO2: 73.7 tCO2/TJ for heating oil, 65.5 for LPG",
            assumption="The engine has no separate column for these gases.",
        ),
        Assumption(
            "income_in_a_tenth",
            "Income of the households of a tenth",
            "all at the mean standard of living of their tenth",
            "EUR a year by consumption unit",
            "limits between tenths before scaling: 11,210, 14,150, 16,680, 18,990, 21,250, 23,750, "
            "26,680, 30,820 and 39,130",
            source="S7, figure 1, 2018",
            assumption="The survey gives the tenth of a household, not its income. The tenths of S7 are "
            "tenths of persons, those of the survey tenths of households.",
        ),
        Assumption(
            "even_tenths",
            "Households in each tenth",
            10,
            "% of households",
            "in the survey: 13.9 % in tenth 7, 6.5 % in tenth 8, 9.6 to 10.4 % in the others",
            source="B, table 1",
            assumption="The tenths of the survey come from declared incomes, often rounded. Without this "
            "step the tool would show no household in some tenths.",
        ),
    ]


def shared_warnings() -> list[str]:
    return [
        "The years are mixed: cars and kilometres from May 2018 to April 2019, energy at home in 2019, "
        "income in 2018, homes from 2021 to 2025. Oil heating fell quickly in between.",
        "Mainland France only. Motorcycles are not counted.",
        "Tenths 9 and 10 pay 18 to 25 % less here than in a published study (S12): do not conclude on them.",
    ]


def known_gaps() -> dict[str, str]:
    """The published amounts that neither population reproduces, with what is known of the reason."""
    rich = (
        "Not explained in full. Homes and their heating do not depend directly on income here (see the "
        "assumption heating_link), which may hide part of what these households burn. S12 describes the "
        "survey of 2011, not 2019."
    )
    return {
        "Tax paid on energy at home": "Not explained. Homes burn here what D measured in 2019. S9 was "
        "written in March 2019, so its amount is a forecast, and its table on homes could not be read.",
        "Tax paid by tenth 9": rich,
        "Tax paid by tenth 10": rich,
    }


def build() -> tuple[pa.Table, Recipe]:
    """Compute the population and its recipe from the tables of the folder."""
    lines, first_step = households_by_cars()
    census = pa_csv.read_csv(FOLDER / "census_2023.csv")
    table, steps = add_heating_and_income(lines, census, ["cars"])
    recipe = Recipe(
        id=ID,
        title="French households in 1,680 types, 2019",
        description="Households of mainland France by standard of living, number of cars, home and heating. "
        "Each line stands for up to 208,000 households, all alike. Built from tables published by SDES and "
        "INSEE, so it does not show the differences inside a type.",
        years=[2019],
        sources=[SOURCES[name] for name in ("A", "B", "C", "D", "E", *SHARED_SOURCES)],
        steps=[first_step, *steps],
        assumptions=[
            Assumption(
                "litres_per_100km",
                "Fuel used by the cars of households",
                {fuel: NATIONAL[f"litres_per_100km_{fuel}"] for fuel in FUELS},
                "litres per 100 km",
                "petrol 6.7 to 6.9, diesel 6.0 to 6.34 (E: all cars registered in France in 2019)",
                source="A: mean of the answers of the survey, computed by fr_households_2019.py, because no "
                "published table of the survey gives it",
                assumption="The same for every tenth.",
            ),
            Assumption(
                "km_by_energy",
                "A diesel car drives more than a petrol one",
                round(NATIONAL["km_per_diesel_car"] / NATIONAL["km_per_petrol_car"], 2),
                "times the kilometres of a petrol car",
                "1 (as much) to 1.58 (as published for all households)",
                source="B, table 4.3",
                assumption="The same ratio in every tenth: the table by tenth does not tell energies apart.",
            ),
            Assumption(
                "consumption_units",
                "Consumption units of a household of each tenth",
                [NATIONAL[f"consumption_units_tenth_{tenth}"] for tenth in range(1, 11)],
                "consumption units",
                "tenths 1 to 10 in the survey of 2011 (S12, table 1): from 1.89 to 1.54",
                source="A: mean of each tenth, computed by fr_households_2019.py",
                assumption="The same for every household of a tenth, whatever its number of cars. It changes "
                "the income, not the tax.",
            ),
            *shared_assumptions(
                "same shares among households with the same number of cars",
                "from the same shares for all households to the groups of fr-households-2019",
            ),
        ],
        checks=carbon_tax_checks(table, table["income_decile"].to_numpy(), known_gaps()),
        warnings=shared_warnings(),
    )
    return table, recipe


def main(folder: Path = FOLDER) -> None:
    table, recipe = build()
    write_population(folder, table, recipe)
    print(f"{table.num_rows} types of households written to {folder}")
    for check in recipe.checks:
        gap = check.obtained / check.published - 1
        print(f"{check.name:<30} {check.obtained:9.2f} {check.published:9.2f} {check.unit} {gap:+.0%}")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:2]))
