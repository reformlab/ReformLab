# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The French income tax cut of 2020 against the official figures: cost, winners and gains.

Published: Sénat, rapport général n° 140 (2019-2020), tome II, article 2, a web page without page
numbers, https://www.senat.fr/rap/l19-140-21-1/l19-140-21-1_mono.html. The Government gave its figures.
INSEE made another estimate, on households and incomes brought to 2021: France portrait social 2022,
page 89, figure 1, https://www.insee.fr/fr/statistiques/6535299. The figures are in
``published_results.csv`` of the population ``fr-foyers-2019``, with the tolerances, set before any
calculation. Those of three figures by income came later, equal to that of their total.

ReformLab computes the tax of each tax household twice with OpenFisca, on the same incomes of 2019: with
the law in force, then with the changes.

    uv run python validation/income_tax_2020/study.py    # no download, about one minute
"""

from __future__ import annotations

import csv
import sys
from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pyarrow as pa

from reformlab.computation.adapter import ComputationAdapter
from reformlab.computation.types import PopulationData
from reformlab.data.weights import weighted_deciles
from reformlab.interfaces.api import ScenarioConfig, create_adapter, load_population, run_scenario
from reformlab.templates.packs import load_template

HERE = Path(__file__).resolve().parent
POPULATION = HERE.parents[1] / "data" / "populations" / "fr-foyers-2019"
YEAR, TEMPLATE = 2019, "income-tax-cut-2020"
PUBLISHERS = {"S": "Sénat", "I": "DGFiP, Ircom", "N": "INSEE"}
# Wages or pensions declared a month, adults, children, those over 65, and what the family gains in a year
FAMILIES = [
    (2000, 1, 0, 0, 549),
    (4600, 2, 0, 0, 886),
    (5100, 2, 1, 0, 898),
    (5600, 2, 2, 0, 908),
    (4600, 2, 0, 2, 930),
    (4200, 2, 0, 0, 786),
    (4300, 2, 1, 0, 865),
    (4600, 2, 2, 0, 836),
    (3800, 2, 0, 2, 750),
]
MOST_ON_PENSIONS = 3850  # allowance for a tax household, incomes of 2019: article 158, 5 a, of the tax code


def families() -> pa.Table:
    """Return the nine families of the report as tax households."""
    monthly, adults, children, over_65, _ = (np.array(column) for column in zip(*FAMILIES, strict=True))
    declared, retired, none = 12.0 * monthly, over_65 > 0, np.zeros(len(FAMILIES))
    allowance = np.where(retired, np.minimum(0.1 * declared, MOST_ON_PENSIONS), 0.1 * declared)
    return pa.table(
        {
            "household_id": np.arange(len(FAMILIES)),
            "household_weight": none + 1,
            "income": declared - allowance,
            "tax_parts": adults + children / 2,
            "situation": np.where(adults == 1, "single", "couple"),
            "half_part_box": ["none"] * len(FAMILIES),
            "wages": np.where(retired, 0, declared),
            "pensions": np.where(retired, declared, 0),
            "children": children,
            "over_65": over_65,
            **dict.fromkeys(("shared_children", "adult_children", "flat_tax_income"), none),
        }
    )


def results(
    population: PopulationData, adapter: ComputationAdapter, changes: Mapping[str, float] | None = None
) -> dict[str, np.ndarray]:
    """Return the results of ReformLab for each tax household, with what it gains.

    Without ``changes``, those of the reform.
    """
    scenario = ScenarioConfig(TEMPLATE, {} if changes is None else {"changes": dict(changes)}, YEAR, YEAR)
    run = run_scenario(scenario, adapter, population=population)
    table = {name: np.asarray(run.panel_output.table[name]) for name in run.panel_output.table.column_names}
    return table | {"gain": table["disposable_income"] - table["current_law_disposable_income"]}


def main_figures(cut: Mapping[str, np.ndarray]) -> dict[str, float]:
    """Return the figures of the tax of 2019 and of the cut, from the results by tax household."""
    weights, income, gain = cut["household_weight"], cut["income"], cut["gain"]
    today = income - cut["current_law_disposable_income"]
    taxed, wins = today > 0, gain > 1  # the report counts the gains above 1 EUR
    return {
        "taxed": weights[taxed].sum() / 1e6,
        "taxed_under_15000": weights[taxed & (income <= 15_000)].sum() / 1e6,
        "taxed_30000_50000": weights[taxed & (income > 30_000) & (income <= 50_000)].sum() / 1e6,
        "income_tax": weights @ today / 1e9,
        "tax_above_100000": weights @ np.where(income > 100_000, today, 0) / 1e9,
        "cost": weights @ gain / 1e6,
        "winners": weights[wins].sum() / 1e6,
        "mean_gain": np.average(gain[wins], weights=weights[wins]),
    }


def figures() -> list[tuple[str, float, float, int, str]]:
    """Return each figure: its name, the published value, ours, the decimals, and its origin."""
    adapter, population = create_adapter(), load_population(POPULATION / "data.parquet")
    gains = results(PopulationData.from_table(families()), adapter)["gain"]
    cut = results(population, adapter)
    # The three parts of the reform, in the order of the report: each is added to those before
    changes = dict(load_template(TEMPLATE).policy.changes)
    del changes["modest_income_reduction"]
    both = results(population, adapter, changes)
    del changes["discount_slope"]
    ceilings = results(population, adapter, changes)
    del changes["discount_single"], changes["discount_couple"]
    only_scale = results(population, adapter, changes)
    # Without the discount, those who have it today would pay more
    no_discount = results(population, adapter, {"discount_single": 0, "discount_couple": 0})
    weights, gain, wins = cut["household_weight"], cut["gain"], cut["gain"] > 1
    today = cut["income"] - cut["current_law_disposable_income"]
    per_part = (cut["income"] / cut["tax_parts"])[wins]
    tenth = weighted_deciles(per_part, weights[wins])
    main = main_figures(cut)
    cost_both, cost_ceilings, cost_scale = (
        weights @ run["gain"] / 1e6 for run in (both, ceilings, only_scale)
    )
    ours = main | {
        "scale": -cost_scale,
        "discount_ceilings": cost_scale - cost_ceilings,
        "discount_slope": cost_ceilings - cost_both,
        "discount": cost_scale - cost_both,
        "modest_income_reduction": cost_both - main["cost"],
        "tenth_bounds": np.mean([per_part[tenth == i].max() for i in range(1, 10)]),
        **{
            f"gain_tenth_{i}": np.average(gain[wins][tenth == i], weights=weights[wins][tenth == i])
            for i in range(1, 11)
        },
        "discount_used": weights[no_discount["gain"] < 0].sum() / 1e6,
        "discount_exempts": weights[(no_discount["gain"] < 0) & (today <= 0)].sum() / 1e6,
        **{f"insee_{key}": main[key] for key in ("cost", "winners", "mean_gain")},
    }
    with (POPULATION / "published_results.csv").open(encoding="utf-8") as file:
        published = {row["key"]: row for row in csv.DictReader(file)}

    def figure(key: str, label: str, decimals: int, note: str = "") -> tuple[str, float, float, int, str]:
        row = published[key]
        value, gap = float(row["value"]), ours[key] / float(row["value"]) - 1
        verdict = note or "no tolerance was set"
        if row["tolerance"] and not note:
            allowed = float(row["tolerance"])
            verdict = f"{'within' if abs(gap) <= allowed else '**out of**'} the tolerance of {allowed:.0%}"
        how = f"{PUBLISHERS[row['source']]}; {gap:+.1%}, {verdict}"
        return f"{label}, {row['unit']}", value, float(ours[key]), decimals, how

    return [
        *(
            (
                f"Gain with {monthly} EUR a month{' of pensions' * (over_65 > 0)}, adults: {adults}, "
                f"children: {children}, EUR a year",
                gain_published,
                float(gain_ours),
                0,
                "Sénat",
            )
            for (monthly, adults, children, over_65, gain_published), gain_ours in zip(
                FAMILIES, gains, strict=True
            )
        ),
        figure("cost", "Cost", 0),
        figure("winners", "Winners, gain above 1 EUR", 2),
        figure("mean_gain", "Mean gain of a winner", 0),
        figure("scale", "Cost of the scale alone", 0),
        figure("discount", "Then the discount on low taxes", 0),
        figure("discount_ceilings", "Of which its highest amounts", 0),
        figure("discount_slope", "Of which its slope", 0),
        figure("modest_income_reduction", "Then the end of the reduction for modest incomes", 0),
        *(
            figure(f"gain_tenth_{i}", f"Mean gain, tenth {i} of the winners by income per part", 0)
            for i in range(1, 11)
        ),
        figure("tenth_bounds", "Highest income per part of tenths 1 to 9 of the winners, mean", 0),
        figure("taxed", "Law of 2019: with a tax to pay", 2, "but the two errors below offset each other"),
        figure("taxed_under_15000", "Law of 2019: with a tax to pay, income under 15,000 EUR", 2),
        figure("taxed_30000_50000", "Law of 2019: with a tax to pay, income from 30,000 to 50,000 EUR", 2),
        figure("income_tax", "Law of 2019: income tax, ours before tax credits, the published one after", 1),
        figure("tax_above_100000", "Law of 2019: the same, incomes above 100,000 EUR", 1),
        figure("discount_used", "Law of 2019: with the discount on low taxes", 1),
        figure("discount_exempts", "Law of 2019: without tax thanks to the discount", 1),
        figure("insee_cost", "Cost", 0),
        figure("insee_winners", "Winners", 2),
        figure("insee_mean_gain", "Mean gain of a winner", 0),
    ]


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    from report import Figure, write

    write(
        HERE / "result.md",
        "Income tax cut of 2020 in France: ours against the official figures",
        POPULATION / "data.parquet",
        "ReformLab, `run_scenario` with the policy `income-tax-cut-2020`",
        [Figure(*figure) for figure in figures()],
    )
