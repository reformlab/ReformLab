# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The French income tax cut of 2020 against the official figures: cost, winners and gains.

Published: Sénat, rapport général n° 140 (2019-2020), tome II, article 2, a web page without page
numbers, https://www.senat.fr/rap/l19-140-21-1/l19-140-21-1_mono.html. The Government gave its figures.
INSEE made another estimate: France portrait social 2022, page 91, figure 1,
https://www.insee.fr/fr/statistiques/6535299. The figures and the tolerances, set before any
calculation, are in ``published_results.csv`` of the population ``fr-foyers-2019``.

ReformLab computes the tax of each tax household twice with OpenFisca, on the same incomes of 2019: with
the law in force, then with the changes.

    uv run python validation/income_tax_2020/study.py    # no download, about one minute
"""

from __future__ import annotations

import csv
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from reformlab.computation.adapter import ComputationAdapter
from reformlab.data.weights import weighted_deciles
from reformlab.interfaces.api import ScenarioConfig, create_adapter, load_population, run_scenario
from reformlab.templates.packs import load_template

HERE = Path(__file__).resolve().parent
POPULATION = HERE.parents[1] / "data" / "populations" / "fr-foyers-2019"
YEAR, TEMPLATE = 2019, "income-tax-cut-2020"
PUBLISHERS = {"S": "Sénat", "I": "DGFiP, Ircom", "N": "INSEE"}
# Wages declared a month, adults, children, and what the family gains in a year
FAMILIES = [
    (2000, 1, 0, 549),
    (4600, 2, 0, 886),
    (5100, 2, 1, 898),
    (5600, 2, 2, 908),
    (4200, 2, 0, 786),
    (4300, 2, 1, 865),
    (4600, 2, 2, 836),
]


def families() -> pa.Table:
    """Return the seven families of the report as tax households."""
    wages, adults, children, _ = (np.array(column) for column in zip(*FAMILIES, strict=True))
    none = np.zeros(len(FAMILIES))
    return pa.table(
        {
            "household_id": np.arange(len(FAMILIES)),
            "household_weight": none + 1,
            "income": 12 * 0.9 * wages,
            "tax_parts": adults + children / 2,
            "situation": np.where(adults == 1, "single", "couple"),
            "half_part_box": ["none"] * len(FAMILIES),
            "wages": 12.0 * wages,
            "children": children,
            **dict.fromkeys(("over_65", "shared_children", "adult_children"), none),
            **dict.fromkeys(("pensions", "flat_tax_income"), none),
        }
    )


def results(
    path: Path, adapter: ComputationAdapter, changes: Mapping[str, float] | None = None
) -> dict[str, np.ndarray]:
    """Return the results of ReformLab for each tax household, with what it gains.

    Without ``changes``, those of the reform.
    """
    scenario = ScenarioConfig(TEMPLATE, {} if changes is None else {"changes": dict(changes)}, YEAR, YEAR)
    run = run_scenario(scenario, adapter, population=load_population(path))
    table = {name: np.asarray(run.panel_output.table[name]) for name in run.panel_output.table.column_names}
    return table | {"gain": table["disposable_income"] - table["current_law_disposable_income"]}


def figures() -> list[tuple[str, float, float, int, str]]:
    """Return each figure: its name, the published value, ours, the decimals, and its origin."""
    adapter, population = create_adapter(), POPULATION / "data.parquet"
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "families.parquet"
        pq.write_table(families(), file)
        gains = results(file, adapter)["gain"]

    cut = results(population, adapter)
    # The three parts of the reform, in the order of the report: each is added to those before
    changes = dict(load_template(TEMPLATE).policy.changes)
    del changes["modest_income_reduction"]
    both = results(population, adapter, changes)
    only_scale = results(
        population, adapter, {name: changes[name] for name in changes if not name.startswith("discount")}
    )
    # Without the discount, those who have it today would pay more
    no_discount = results(population, adapter, {"discount_single": 0, "discount_couple": 0})
    weights, gain = cut["household_weight"], cut["gain"]
    today = cut["income"] - cut["current_law_disposable_income"]
    wins = gain > 1  # the report counts the gains above 1 EUR
    tenth = weighted_deciles((cut["income"] / cut["tax_parts"])[wins], weights[wins])
    cost, cost_both, cost_scale = (weights @ run["gain"] / 1e6 for run in (cut, both, only_scale))
    mean_gain = np.average(gain[wins], weights=weights[wins])
    ours = {
        "cost": cost,
        "winners": weights[wins].sum() / 1e6,
        "mean_gain": mean_gain,
        "scale": -cost_scale,
        "discount": cost_scale - cost_both,
        "modest_income_reduction": cost_both - cost,
        **{
            f"gain_tenth_{i}": np.average(gain[wins][tenth == i], weights=weights[wins][tenth == i])
            for i in range(1, 11)
        },
        "taxed": weights[today > 0].sum() / 1e6,
        "income_tax": weights @ today / 1e9,
        "discount_used": weights[no_discount["gain"] < 0].sum() / 1e6,
        "discount_exempts": weights[(no_discount["gain"] < 0) & (today <= 0)].sum() / 1e6,
        "insee_cost": cost,
        "insee_winners": weights[wins].sum() / 1e6,
        "insee_mean_gain": mean_gain,
    }
    with (POPULATION / "published_results.csv").open(encoding="utf-8") as file:
        published = {row["key"]: row for row in csv.DictReader(file)}

    def figure(key: str, label: str, decimals: int) -> tuple[str, float, float, int, str]:
        row = published[key]
        value, gap = float(row["value"]), ours[key] / float(row["value"]) - 1
        verdict = "no tolerance was set"
        if row["tolerance"]:
            allowed = float(row["tolerance"])
            verdict = f"{'within' if abs(gap) <= allowed else '**out of**'} the tolerance of {allowed:.0%}"
        how = f"{PUBLISHERS[row['source']]}; {gap:+.1%}, {verdict}"
        return f"{label}, {row['unit']}", value, float(ours[key]), decimals, how

    return [
        *(
            (
                f"Gain with {wage} EUR a month, adults: {adults}, children: {children}, EUR a year",
                gain_published,
                float(gain_ours),
                0,
                "Sénat",
            )
            for (wage, adults, children, gain_published), gain_ours in zip(FAMILIES, gains, strict=True)
        ),
        figure("cost", "Cost", 0),
        figure("winners", "Winners, gain above 1 EUR", 2),
        figure("mean_gain", "Mean gain of a winner", 0),
        figure("scale", "Cost of the scale alone", 0),
        figure("discount", "Then the discount on low taxes", 0),
        figure("modest_income_reduction", "Then the end of the reduction for modest incomes", 0),
        *(
            figure(f"gain_tenth_{i}", f"Mean gain, tenth {i} of the winners by income per part", 0)
            for i in range(1, 11)
        ),
        figure("taxed", "Law of 2019: with a tax to pay", 2),
        figure("income_tax", "Law of 2019: income tax, ours before tax credits, the published one after", 1),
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
