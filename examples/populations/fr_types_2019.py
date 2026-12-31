# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Build ``fr-types-2019``: French households made from published tables only.

``data/populations/fr-types-2019/inputs/description.yaml`` says how, with every source and assumption. This
script writes the tables that it reads, builds the households, compares them with published figures that they
were not made from, and makes them again for the range of the results.

The census needs a download of 532 MB: ``census_2020_tax_households.py`` reads it once and writes its tables
in the same folder. What a person must know: ``data/populations/fr-types-2019/_sources.md``.

Run: ``uv run python examples/populations/fr_types_2019.py``
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
from energy_voucher_recipe import NO_FILE, RANGE, checks_with_published_figures, made_again
from energy_voucher_recipe import SOURCES as VOUCHER_SOURCES
from french_figures import (
    DECILES_2017,
    OTHER_DISTRIBUTION,
    POPULATIONS,
    SOURCES,
    Compared,
    carbon_tax_checks,
    explained,
    households_adjust,
    national_figures,
    write_variants,
)

from reformlab.data.weights import household_weights
from reformlab.population.pipeline import Built, build, read_description
from reformlab.population.synthesis import Check, write_numbered
from reformlab.templates.current_law import CURRENT_LAW_RATE
from reformlab.text import Text

FOLDER = POPULATIONS / "fr-types-2019"
INPUTS = FOLDER / "inputs"
NATIONAL = national_figures(FOLDER)
FUELS = {"petrol": "energy_transport_fuel", "diesel": "energy_transport_diesel"}
HEATING = {"oil": "energy_heating_fuel", "gas": "energy_natural_gas"}
HEATING_RANGE = {
    "heating_without_link": (
        0.0,
        Text("No link between income and heating", "Aucun lien entre le revenu et le chauffage"),
    ),
    "heating_stronger_link": (
        0.4,
        Text(
            "A link between income and heating twice as strong: 0.4",
            "Un lien deux fois plus fort entre le revenu et le chauffage : 0,4",
        ),
    ),
}
# No table gives them with the tax income, so they say little about who is entitled to the voucher
SAYS_LITTLE = {"energy_voucher": ("cars", "dwelling", "heating", "surface_band")}


# --- From the published figures to the tables of the description ------------------------------------------


def income_tables() -> Iterator[tuple[str, list[str], list[tuple[Any, ...]]]]:
    """Give the deciles of H, those of the declared income also brought to 2023: one line for each tenth."""
    lines = pa_csv.read_csv(FOLDER / "published_deciles.csv").to_pylist()
    deciles = {
        (line["income"], line["group"], line["kind"]): np.array([line[f"d{tenth}"] for tenth in range(1, 10)])
        for line in lines
    }
    index = pa_csv.read_csv(FOLDER / "published_growth.csv")
    prices = NATIONAL["consumer_prices_2023"] / NATIONAL["consumer_prices_2019"]
    growth = index["index_2023"].to_numpy() / index["index_2019"].to_numpy() * prices
    everyone = deciles["declared", "all", "all"]
    keys = {"all": [], "family": ["family"], "age": ["age_band"], "tenure": ["tenure"], "size": ["size"]}
    for name, income in (
        ("living_2019", "disposable"),
        ("declared_2019", "declared"),
        ("declared_2023", "declared"),
    ):
        for group, key in keys.items():
            rows: list[tuple[Any, ...]] = []
            for (kept, of_group, kind), nine in deciles.items():
                if (kept, of_group) == (income, group):
                    limits = nine * np.interp(nine, everyone, growth) if name == "declared_2023" else nine
                    edges = [None, *np.round(limits).astype(int).tolist(), None]
                    value = [int(kind[0])] if group == "size" else [kind][: len(key)]
                    rows += [(*value, *limit, 0.1) for limit in zip(edges[:-1], edges[1:], strict=True)]
            yield f"{name}_{group}", [*key, "from", "to", "share"], rows


def car_tables() -> Iterator[tuple[str, list[str], list[tuple[Any, ...]]]]:
    """Give the cars of each tenth, from B. The kilometres by band and the heating were copied by hand."""
    tenths = pa_csv.read_csv(FOLDER / "published_by_tenth.csv").to_pylist()
    cars = ("no_car_pct", "one_car_pct", "two_cars_pct", "three_cars_or_more_pct")
    fuels = {"petrol": "petrol_pct", "diesel": "diesel_pct", "other": "other_energy_pct"}
    by_tenth = ["income_decile"]
    rows = [(line["tenth"], number, line[name]) for line in tenths for number, name in enumerate(cars)]
    yield "tenth_cars", [*by_tenth, "cars", "share"], rows
    rows = [(line["tenth"], fuel, line[name]) for line in tenths for fuel, name in fuels.items()]
    yield "tenth_fuel", [*by_tenth, "car_fuel", "proportion"], rows  # the fuel of 1 to 4 % is not known

    def in_all(line: Mapping[str, float], share: str) -> float:
        return line["households_thousand"] * line[share] / 100

    # What "three cars or more" means on average, so that all cars are counted
    several = sum(
        line["households_thousand"] * line["cars_per_household"]
        - in_all(line, "one_car_pct")
        - 2 * in_all(line, "two_cars_pct")
        for line in tenths
    ) / sum(in_all(line, "three_cars_or_more_pct") for line in tenths)
    yield "cars_counted", ["cars", "mean"], [(0, 0.0), (1, 1.0), (2, 2.0), (3, round(several, 4))]
    # For each household with a car: those driven in the year, and their kilometres together
    driven = [
        line["cars_driven_thousand"] / (line["households_thousand"] - in_all(line, cars[0]))
        for line in tenths
    ]
    rows = [(line["tenth"], round(number, 5)) for line, number in zip(tenths, driven, strict=True)]
    yield "tenth_cars_driven", [*by_tenth, "mean"], rows
    rows = [
        (line["tenth"], round(number * line["km_per_car"], 1))
        for line, number in zip(tenths, driven, strict=True)
    ]
    yield "tenth_km_mean", [*by_tenth, "mean"], rows


def write_tables(folder: Path = INPUTS) -> None:
    for name, columns, rows in (*income_tables(), *car_tables()):
        table = pa.table(dict(zip(columns, map(list, zip(*rows, strict=True)), strict=True)))
        pa_csv.write_csv(table, folder / f"{name}.csv", pa_csv.WriteOptions(quoting_style="needed"))


# --- What the result is worth -----------------------------------------------------------------------------


ENERGY_AT_HOME = "Tax paid on energy at home"


def known_gaps() -> dict[str, Text]:
    """Give the published amounts that the households do not find again, and what is known of the reason."""
    return {
        ENERGY_AT_HOME: Text(
            "Not explained. Homes burn here what D measured in 2019. S9 was written in March 2019, so its "
            "amount is a forecast, and its table on homes could not be read.",
            "Écart non expliqué. Les logements consomment ici ce que D a mesuré en 2019. S9 date de mars "
            "2019 : son montant est donc une prévision, et son tableau sur les logements n'a pas pu être lu.",
        ),
        "Tax paid by tenth 10": Text(
            "Not explained in full. What a household burns by square metre does not depend on its income "
            "here. S12 describes the survey of 2011, not 2019.",
            "Écart expliqué en partie seulement. La consommation par mètre carré ne dépend pas du revenu "
            "ici. S12 décrit l'enquête de 2011, pas l'année 2019.",
        ),
    }


def living_standards(table: pa.Table) -> tuple[float, float, float]:
    """Return the mean living standard, the % of the total of the top fifth, and the mean of the top tenth."""
    living = table["income"].to_numpy() / table["consumption_units"].to_numpy()
    order = np.argsort(living)
    living, persons = living[order], (household_weights(table) * table["persons"].to_numpy())[order]
    above = 1 - (np.cumsum(persons) - persons / 2) / persons.sum()
    total = living * persons
    top_fifth, top_tenth = above < 0.2, above < 0.1
    return (
        float(total.sum() / persons.sum()),
        float(100 * total[top_fifth].sum() / total.sum()),
        float(total[top_tenth].sum() / persons[top_tenth].sum()),
    )


def checks_of(table: pa.Table) -> list[Check]:
    """Compare the households with published figures that they were not made from."""
    return [
        *explained(income_figures(table), {}),
        *carbon_tax_checks(table, table["income_decile"].to_numpy(), known_gaps()),
        *checks_with_published_figures(table),
    ]


def income_figures(table: pa.Table) -> list[Compared]:
    """Compare the incomes with published figures. The deciles are given, and not these means."""
    weights = household_weights(table)
    income = float(np.average(table["income"].to_numpy(), weights=weights))
    euros, survey = Text("EUR a year", "€ par an"), Text("R, figure 1, 2019", "R, figure 1, 2019")
    mean, top_fifth, top_tenth = living_standards(table)
    return [
        Compared(
            Text("Mean disposable income", "Revenu disponible moyen"),
            round(income),
            NATIONAL["mean_disposable_income"],
            euros,
            Text("S6, figure 2, 2018", "S6, figure 2, 2018"),
            0.10,
        ),
        Compared(
            Text("Mean living standard of all persons", "Niveau de vie moyen de toutes les personnes"),
            *(round(mean), NATIONAL["mean_living_standard"], euros, survey, 0.10),
        ),
        Compared(
            Text("Part of the total that the top fifth has", "Part du total qu'a le cinquième le plus aisé"),
            *(round(top_fifth, 1), NATIONAL["top_fifth_of_living_standards"], Text("%", "%"), survey, 0.10),
        ),
        Compared(
            Text("Mean living standard of the top tenth", "Niveau de vie moyen du dixième le plus aisé"),
            *(round(top_tenth), NATIONAL["living_standard_of_top_tenth_2018"], euros),
            Text("S7, figure 1, 2018: not published for 2019", "S7, figure 1, 2018 : non publié pour 2019"),
            0.10,
        ),
    ]


# --- The range of the results -----------------------------------------------------------------------------


def by_tenth(table: pa.Table, amounts: np.ndarray) -> np.ndarray:
    return np.bincount(table["income_decile"].to_numpy(), amounts * household_weights(table))[1:]


def carbon_ranges(table: pa.Table, checks: Sequence[Check]) -> list[dict[str, Any]]:
    """Say what else the energy of the households could be."""
    paid = {check.name.en: check for check in checks}
    motor, homes = (paid[f"Tax paid on {name}"] for name in ("motor fuels", "energy at home"))
    tenths = [paid[f"Tax paid by tenth {tenth}"] for tenth in range(1, 11)]
    same_total = sum(check.obtained for check in tenths) / sum(check.published for check in tenths)
    other_split = [round(check.published / check.obtained * same_total, 4) for check in tenths]
    same_use = {}
    for name in HEATING.values():
        burnt = table[name].to_numpy()
        every_home = by_tenth(table, burnt > 0) / by_tenth(table, burnt)
        same_use[name] = np.round(every_home * np.average(burnt[burnt > 0]), 4).tolist()

    national_2017 = national_figures(DECILES_2017)
    m3_per_mwh = national_2017["gas_net_per_gross_mwh"] * 1000 / national_2017["gas_net_heat"]
    prices = {name: ("transport", NATIONAL[f"price_{fuel}"]) for fuel, name in FUELS.items()} | {
        HEATING["oil"]: ("housing", NATIONAL["price_heating_oil"]),
        HEATING["gas"]: ("housing", round(NATIONAL["price_gas"] / m3_per_mwh, 4)),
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
                name: round(
                    NATIONAL[f"traffic_litres_per_100km_{fuel}"] / NATIONAL[f"litres_per_100km_{fuel}"], 4
                )
                for fuel, name in FUELS.items()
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
                **dict.fromkeys(HEATING.values(), round(homes.published / homes.obtained, 4)),
            },
        },
        {
            "name": "other_distribution",
            "label": OTHER_DISTRIBUTION,
            "source": Text("S12, graph 6, survey of 2011", "S12, graphique 6, enquête de 2011"),
            "scale": dict.fromkeys((*FUELS.values(), *HEATING.values()), other_split),
        },
        {
            "name": "same_use_by_home",
            "label": Text(
                "Same quantity in every home heated with gas, or with oil, whatever its surface",
                "Même quantité dans chaque logement chauffé au gaz, ou au fioul, quelle que soit sa surface",
            ),
            "source": Text("D for the national totals", "D pour les totaux nationaux"),
            "scale": same_use,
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
                name: {"elasticity": national_2017[f"elasticity_{use}"], "price": price}
                for name, (use, price) in prices.items()
            },
        },
    ]


def made_again_up_to(
    column: str, change: Mapping[str, float], rows: int | None = None, inputs: Path = INPUTS
) -> pa.Table:
    """Make the households again with other assumptions, without the steps that come after this amount."""
    description = read_description(inputs / "description.yaml")
    last = [title for title, _ in description.steps].index(f"amount {column}")
    start = replace(description.start, rows=rows or description.start.rows)
    short = replace(description, start=start, steps=description.steps[: last + 1], rules=(), columns=())
    return build(short, change).table


def heating_ranges(table: pa.Table, inputs: Path = INPUTS) -> list[dict[str, Any]]:
    """Say what each tenth burns at home at both ends of the range of the link between income and heating."""
    ranges = []
    for name, (strength, label) in HEATING_RANGE.items():
        other = made_again_up_to(HEATING["oil"], {"income_and_heating": strength}, inputs=inputs)
        scale = {}
        for fuel in HEATING.values():
            burnt, now = (by_tenth(homes, homes[fuel].to_numpy()) for homes in (other, table))
            scale[fuel] = np.round(burnt / now, 4).tolist()
        ranges.append({"name": name, "label": label, "source": NO_FILE, "scale": scale})
    return ranges


def voucher_ranges(folder: Path, inputs: Path = INPUTS) -> list[dict[str, Any]]:
    """Write the tax incomes that each household could have, and say why."""
    ranges = []
    for name, (change, label) in RANGE.items():
        # The file only holds the tax income: the other columns stay those of the main table
        other = made_again_up_to("tax_income", change, inputs=inputs).select(["tax_income"])
        write_numbered(folder / f"{name}.parquet", other)
        ranges.append({"name": name, "label": label, "source": NO_FILE, "data": f"{name}.parquet"})
    return ranges


def write_all(
    folder: Path,
    inputs: Path,
    built: Built,
    checks: Sequence[Check],
    says_little: Mapping[str, Sequence[str]],
    others: str,
) -> None:
    """Write the households with their recipe, their checks and their range, then print the checks.

    The last warning of the description says what a move of a ceiling of the voucher is worth: the results
    show it when a run moves one. ``says_little`` gives, by policy, the columns that say little about its
    results: the screen warns who groups them this way. ``others`` are the sources of the checks that the
    description does not name.
    """
    ranges = [*carbon_ranges(built.table, checks), *heating_ranges(built.table, inputs)]
    write_variants(folder, [*ranges, *voucher_ranges(folder, inputs)])
    complete: Built = replace(built, steps=(*built.steps, made_again(folder)))
    not_by = {policy: {"not_by": columns} for policy, columns in says_little.items()}
    voucher = {**not_by["energy_voucher"], "precision": complete.description.warnings[-1]}
    all_sources = [*(SOURCES[name] for name in others.split()), *VOUCHER_SOURCES]
    complete.write(folder, checks, all_sources, voucher, not_by.get("carbon_tax"))
    print(f"{built.table.num_rows} households written to {folder}")
    for check in checks:
        gap = check.obtained / check.published - 1
        print(f"{check.name.en:<96} {check.obtained:10.2f} {check.published:10.2f} {gap:+.0%} {check.passed}")


def main(folder: Path = FOLDER) -> None:
    built = build(read_description(INPUTS / "description.yaml"))
    folder.mkdir(parents=True, exist_ok=True)
    write_all(folder, INPUTS, built, checks_of(built.table), SAYS_LITTLE, "E F S5 S6 S7 S9 S10 S12")


if __name__ == "__main__":
    write_tables()
    main()
