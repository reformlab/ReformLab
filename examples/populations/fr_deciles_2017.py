# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Build the ``fr-deciles-2017`` population from published French statistics.

Ten rows, one average household per tenth of the standard of living, each standing
for a tenth of the French households in 2017. National energy use comes from the
SDES energy balance; its split between tenths follows the INSEE household budget
survey. Sources, method and limits: ``data/populations/fr-deciles-2017/_sources.md``.

Run: ``uv run python examples/populations/fr_deciles_2017.py``
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
from french_figures import DECILES_2017, SOURCES, carbon_tax_checks

from reformlab.data.emission_factors import HOUSEHOLD_FUEL_FACTORS
from reformlab.population.synthesis import Assumption, Recipe, Step, write_recipe

FOLDER = DECILES_2017
_GJ_PER_TOE = 41.868


@dataclass(frozen=True)
class Build:
    """The ten households, and the documented alternatives to their energy use."""

    households: list[dict[str, float]]
    variants: list[dict[str, Any]]


def build(folder: Path = FOLDER) -> Build:
    """Compute the population from the published figures."""
    with (folder / "published_national.csv").open(encoding="utf-8") as file:
        national = {row["key"]: float(row["value"]) for row in csv.DictReader(file)}
    with (folder / "published_by_decile.csv").open(encoding="utf-8") as file:
        tenths = [{key: float(value) for key, value in row.items()} for row in csv.DictReader(file)]

    def survey(column: str) -> list[float]:
        return [row[column] for row in tenths]

    def spread(mean: float, profile: list[float]) -> list[float]:
        """Give each tenth its share of a national mean, following a survey profile."""
        average = sum(profile) / len(profile)
        return [mean * value / average for value in profile]

    households = national["households"] * 1000

    # Motor fuel: litres bought by the average household, at the car fleet's mix.
    diesel_share = national["cars_diesel"] / (national["cars_diesel"] + national["cars_petrol"])
    pump_price = (
        diesel_share * national["price_diesel"] + (1 - diesel_share) * national["price_petrol"]
    )
    litres = national["motor_fuel_spending"] / pump_price
    diesel = spread(litres * diesel_share, survey("motor_fuel_eur"))
    petrol = spread(litres * (1 - diesel_share), survey("motor_fuel_eur"))

    # Gas: the survey has joint electricity and gas bills. They are split so that its
    # gas-to-electricity ratio is the one of the energy balance.
    ratio = national["gas_spending"] / national["electricity_spending"]
    joint, gas, power = (
        sum(survey(column))
        for column in ("joint_energy_bills_eur", "gas_eur", "electricity_eur")
    )
    gas_in_joint_bills = (ratio * (power + joint) - gas) / (joint * (1 + ratio))
    gas_profile = [
        row["gas_eur"] + gas_in_joint_bills * row["joint_energy_bills_eur"] for row in tenths
    ]
    gas_mwh = national["gas_consumption"] * 1e6 / households
    gas_m3 = gas_mwh * national["gas_net_per_gross_mwh"] * 1000 / national["gas_net_heat"]

    # Oil products burnt at home, bottled gas included, in litres of heating oil.
    oil_mj = national["oil_products_consumption"] * 1e6 * _GJ_PER_TOE * 1000 / households
    oil_litres = oil_mj / national["heating_oil_net_heat"]

    # Income: standard of living x consumption units, scaled to the national mean.
    units = [
        row["disposable_income_2011_keur"] / row["standard_of_living_2011_keur"] for row in tenths
    ]
    mean_income = (
        national["mean_disposable_income"]
        * national["mean_standard_of_living_at_2017_prices"]
        / national["mean_standard_of_living_at_2018_prices"]
    )
    income = spread(
        mean_income,
        [row["standard_of_living_eur"] * unit for row, unit in zip(tenths, units, strict=True)],
    )

    gas_by_tenth = spread(gas_m3, gas_profile)
    oil_by_tenth = spread(oil_litres, survey("heating_oil_eur"))
    rows = [
        {
            "household_id": int(row["decile"]),
            "household_weight": households / len(tenths),
            "income": round(income[i], 2),
            "energy_transport_fuel": round(petrol[i], 3),
            "energy_transport_diesel": round(diesel[i], 3),
            "energy_heating_fuel": round(oil_by_tenth[i], 3),
            "energy_natural_gas": round(gas_by_tenth[i], 3),
        }
        for i, row in enumerate(tenths)
    ]

    survey_gas_mwh = sum(gas_profile) / len(tenths) / national["price_gas"]
    survey_oil_litres = (
        sum(survey("heating_oil_eur")) / len(tenths) / national["price_heating_oil"]
    )
    survey_fuel = sum(survey("motor_fuel_eur")) / len(tenths) / national["motor_fuel_spending"]
    gas_price_per_m3 = (
        national["price_gas"]
        * national["gas_net_heat"]
        / (national["gas_net_per_gross_mwh"] * 1000)
    )
    transport, housing = national["elasticity_transport"], national["elasticity_housing"]

    def fossil_litres(biofuel: str, fuel: str) -> float:
        """Fossil part of a litre, from the biofuel share of its energy."""
        bio = national[f"biofuel_share_{fuel}"] / 100
        bio_litres = bio / national[f"net_heat_{biofuel}"]
        fuel_litres = (1 - bio) / national[f"net_heat_{fuel}"]
        return round(fuel_litres / (fuel_litres + bio_litres), 4)

    # Litres bought by all households, in thousand m3 (one million litres) as in S4.
    household_petrol, household_diesel = (
        sum(litres) / len(tenths) * households / 1e6 for litres in (petrol, diesel)
    )

    # The same national emissions, shared between tenths as in the OFCE study.
    kg = {name: value for name, value, _, _ in HOUSEHOLD_FUEL_FACTORS}
    emissions = [
        petrol[i] * kg["transport_fuel"]
        + diesel[i] * kg["transport_diesel"]
        + oil_by_tenth[i] * kg["heating_fuel"]
        + gas_by_tenth[i] * kg["natural_gas"]
        for i in range(len(tenths))
    ]
    other_profile = spread(sum(emissions) / len(tenths), survey("direct_emissions_2011_tco2e"))
    other_split = [round(b / a, 4) for a, b in zip(emissions, other_profile, strict=True)]
    variants = [
        {
            "name": "survey_consumption",
            "label": "Energy use as declared in the household survey, which records less than was sold",
            "source": "S1 for spending, S3 for prices",
            "scale": {
                "energy_transport_fuel": round(survey_fuel, 4),
                "energy_transport_diesel": round(survey_fuel, 4),
                "energy_heating_fuel": round(survey_oil_litres / oil_litres, 4),
                "energy_natural_gas": round(survey_gas_mwh / gas_mwh, 4),
            },
        },
        {
            "name": "traffic_statistics",
            "label": "Motor fuel burnt by all cars and two-wheelers, from road traffic statistics",
            "source": "S4 fig. G3-4, mainland France, company and foreign cars included",
            "scale": {
                "energy_transport_fuel": round(
                    (national["cars_petrol"] + national["two_wheelers"]) / household_petrol, 4
                ),
                "energy_transport_diesel": round(national["cars_diesel"] / household_diesel, 4),
            },
        },
        {
            "name": "tariff_factors",
            "label": "Carbon content of motor fuels written in the French tariffs",
            "source": "S14 page 3",
            "scale": {
                "energy_transport_fuel": round(
                    national["tariff_factor_petrol"] / kg["transport_fuel"], 4
                ),
                "energy_transport_diesel": round(
                    national["tariff_factor_diesel"] / kg["transport_diesel"], 4
                ),
            },
        },
        {
            "name": "fossil_carbon_only",
            "label": "Biofuels blended in motor fuels left out of the tax base",
            "source": "S3 section 5.5 for their share of the energy, S13 for the energy per litre",
            "scale": {
                "energy_transport_fuel": fossil_litres("bioethanol", "petrol"),
                "energy_transport_diesel": fossil_litres("biodiesel", "diesel"),
            },
        },
        {
            "name": "other_distribution",
            "label": "Same national total, shared between tenths as in the OFCE study of 2020",
            "source": "S12 table 1, direct emissions by tenth, 2011 survey",
            "scale": {
                column: other_split
                for column in (
                    "energy_transport_fuel",
                    "energy_transport_diesel",
                    "energy_heating_fuel",
                    "energy_natural_gas",
                )
            },
        },
        {
            "name": "normal_weather",
            "label": "Heating needs of a year with normal weather (2017 was mild)",
            "source": "S3 section 5.3 and fig. 5.3.2",
            "scale": {
                "energy_heating_fuel": round(
                    national["residential_oil_normal_weather"] / national["residential_oil_actual"],
                    4,
                ),
                "energy_natural_gas": round(
                    national["residential_gas_normal_weather"] / national["residential_gas_actual"],
                    4,
                ),
            },
        },
        {
            "name": "behavioural_response",
            "label": (
                "Households adjust energy use to the gap between this rate and the "
                f"{national['carbon_rate_2017']} EUR/tCO2 in 2017 prices"
            ),
            "source": "S10 for elasticities, S3 for prices, S9 for the 2017 rate",
            "observed_rate": national["carbon_rate_2017"],
            "vat": national["vat"] / 100,
            "price_response": {
                "energy_transport_fuel": {
                    "elasticity": transport,
                    "price": national["price_petrol"],
                },
                "energy_transport_diesel": {
                    "elasticity": transport,
                    "price": national["price_diesel"],
                },
                "energy_heating_fuel": {
                    "elasticity": housing,
                    "price": national["price_heating_oil"],
                },
                "energy_natural_gas": {
                    "elasticity": housing,
                    "price": round(gas_price_per_m3, 4),
                },
            },
        },
    ]
    return Build(households=rows, variants=variants)


def recipe(households: list[dict[str, float]]) -> Recipe:
    """Say how the population was built, and compare it with the published amounts."""
    litres = (
        "Partly explained: about 0.20 bn EUR comes from litres that road traffic statistics do not count "
        "(S4), and probably 0.31 bn from biofuels, which S9 seems to leave out while the tax falls on them."
    )
    middle = (
        "Partly explained by motor fuels, too high by 15 % for all households. S12 uses the survey of 2011 "
        "and this population the one of 2017: the effect of the year cannot be told from the method."
    )
    return Recipe(
        id="fr-deciles-2017",
        title="French households by standard of living, 2017",
        description="Ten average households, one per tenth of the standard of living, each standing for 2.9 "
        "million French households. Built from published INSEE and SDES statistics.",
        years=[2017],
        sources=[SOURCES[f"S{number}"] for number in range(1, 16)],
        steps=[
            Step(
                "spending / price",
                "Litres bought by an average household: its spending on motor fuels (S3) divided by the "
                "price at the pump, with the petrol and diesel shares of all cars (S4).",
                {},
            ),
            Step(
                "national total / households",
                "Gas and oil products burnt in homes (S3) divided by the number of households (S2).",
                {},
            ),
            Step(
                "split by shares",
                "Each energy is split between tenths like the spending of the household budget survey (S1).",
                {"tenths": len(households)},
            ),
            Step(
                "scale to a total",
                "Income is the mean standard of living of the tenth (S7) times its consumption units (S12), "
                "with one factor so that the mean income is the published one (S6), in 2017 euros (S7, S8).",
                {},
            ),
        ],
        assumptions=[
            Assumption(
                "same_prices",
                "Price of energy",
                "the same for every tenth",
                "",
                "see other_distribution in sensitivity.json: 15 % less to 15 % more energy by tenth",
                source="S1 for spending, S3 for prices",
                assumption="The survey gives what a tenth spends, not how much energy it buys.",
            ),
            Assumption(
                "same_petrol_share",
                "Petrol and diesel shares of motor fuel",
                "the same for every tenth",
                "",
                "all petrol to all diesel: 8 % less to 4 % more CO2 for one litre",
                source="S4 for all cars",
                assumption="The survey has one line for both fuels.",
            ),
            Assumption(
                "oil_products",
                "Bottled and tank gas counted as heating oil",
                "same energy, in litres of heating oil",
                "",
                "0 to 11 % less CO2 from these homes for the part that is bottled or tank gas",
                source="S3 for the quantity, S5 for the CO2: 73.7 tCO2/TJ for heating oil, 65.5 for LPG",
                assumption="The engine has no separate column for these gases.",
            ),
            Assumption(
                "consumption",
                "Energy bought in 2017",
                "national statistics",
                "",
                "20 % less motor fuel, 22 % less oil and 5 % less gas as declared in the survey (S1); "
                "1 % less petrol and 8 % less diesel in road traffic statistics (S4)",
                source="S3",
            ),
            Assumption(
                "income",
                "Income of an average household of each tenth",
                [round(row["income"]) for row in households],
                "EUR a year",
                "in the survey of 2011 (S12, table 1): from 7,462 in tenth 1 to 82,325 in tenth 10",
                source="S6, S7, S12",
                assumption="S7 sorts persons, not households, and the consumption units are those of 2011. "
                "It changes the weight of the tax in the income, not the tax.",
            ),
        ],
        checks=carbon_tax_checks(
            pa.Table.from_pylist(households),
            np.arange(1, len(households) + 1),
            {"Tax paid on motor fuels": litres, "Tax paid by tenth 4": middle},
        ),
        warnings=[
            "Averages only: it cannot show winners and losers within a tenth.",
            "The total is close to the published one partly because two gaps offset each other: too much on "
            "motor fuels, too little at home.",
        ],
    )


def main() -> None:
    built = build()
    rows = built.households
    with (FOLDER / "data.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (FOLDER / "sensitivity.json").write_text(
        json.dumps(built.variants, indent=2) + "\n", encoding="utf-8"
    )
    write_recipe(FOLDER, recipe(rows), "data.csv")
    print(f"{len(rows)} households and {len(built.variants)} variants written to {FOLDER}")


if __name__ == "__main__":
    main()
