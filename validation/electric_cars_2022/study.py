# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The aid to buy an electric car in France: the decision of ``fr-types-2019`` against published figures.

Two checks, with their tolerances in ``published.json``:

- **without the bonus of 2022**, new electric cars fall by 18.9 % (Institut des politiques publiques, June
  2026). Ours: the constants are read on the choices of 2022 with the mean bonus paid, then it is removed;
- **the scale of 2022** gives a mean bonus of 5,375 EUR. Ours: 27 % of the price, 6,000 EUR at most.

Both are weak. The reactions by tenth of the decision come from the same chapter as the first figure. And the
bonus of 2022 had no income condition: 6,000 EUR for every car is all that the second one asks. The
tolerances, 5 points and 15 %, were written in ``design/lot-10.md`` after rough trials.

The other figures have no tolerance. They say what the model misses: who buys under the median income, and in
flats. ``published.json`` gives every source.

    uv run python validation/electric_cars_2022/study.py
"""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq

from reformlab.investment import Decision, load_decisions, with_variant
from reformlab.investment.model import Model, Year
from reformlab.investment.model import Path as Years
from reformlab.investment.reader import with_policy
from reformlab.investment.run import columns_read
from reformlab.investment.situations import Situations

HERE = Path(__file__).resolve().parent
POPULATION = HERE.parents[1] / "data" / "populations" / "fr-types-2019"
PUBLISHED: dict[str, dict[str, Any]] = json.loads((HERE / "published.json").read_text(encoding="utf-8"))
ONLY_THE_STATE = {"certificate_price": {"under the ceiling": 0, "above the ceiling": 0}}


def bonus(under: float, above: float) -> dict[str, Any]:
    """Return the values of the decision for a bonus of the State, under the ceiling and above it."""
    return {"state_aid": {"under the ceiling": under, "above the ceiling": above}}


def decision_on_cars() -> Decision:
    """Return the decision on cars of the population."""
    return next(one for one in load_decisions(POPULATION) if one.id == "car")


class Buyers:
    """The buyers of new cars of 2022 in ``fr-types-2019``, who chose with a bonus and meet another one."""

    def __init__(self, given: Mapping[str, Any], ceiling: float | None = None) -> None:
        """Read the constants of the choices of 2022 with the values ``given``.

        Args:
            ceiling: Highest income by part for the bonus under the ceiling, in the incomes of 2023, which
                are those of the population. None: that of the decision.
        """
        decision = decision_on_cars()
        moved = {"aid_ceiling": ceiling, "income_ratio": 1} if ceiling else {}
        values = {**ONLY_THE_STATE, **given, **moved}
        self.decision: Decision = with_variant(decision, {"set": values})
        table = pq.read_table(POPULATION / "data.parquet")
        columns = columns_read(table, [self.decision])
        weights = table["household_weight"].to_numpy()
        self._model = Model([self.decision], columns, weights)
        self.rows = Situations.of(columns, weights)
        self.new = self.decision.ways[0]
        self.cars = weights * self.new.rate.read(self.rows) * self.decision.count.read(self.rows)

    def electric(self, changes: Mapping[str, Any]) -> np.ndarray:
        """Return how many electric cars each row buys once a policy changes the aid."""
        asked = with_policy(self.decision, changes)
        chances = self._model.chances(asked, asked.ways[0], self.rows, Year(None, self.rows, Years()))
        return np.asarray(self.cars * chances[:, 0])

    def share(self, taken: np.ndarray, column: str, value: str) -> np.ndarray:
        """Return the part of ``taken`` by the households with this value in a column."""
        return np.asarray(taken[self.rows.columns[column] == value].sum())


def without_the_bonus(given: Mapping[str, Any] | None = None) -> float:
    """Return the change of new electric cars, in %, when the mean bonus of 2022 is removed."""
    mean = PUBLISHED["mean_bonus"]["value"]
    buyers = Buyers({**bonus(mean, mean), "aided_cars": 100, **(given or {})})
    return float(100 * (buyers.electric(bonus(0, 0)).sum() / buyers.electric({}).sum() - 1))


def under_the_median(given: Mapping[str, Any] | None = None) -> float:
    """Return the part of the electric cars aided in 2024 that goes to incomes under the median, in %."""
    scale, later = PUBLISHED["scale_of_2022"], PUBLISHED["aid_of_2024"]
    buyers = Buyers({**bonus(scale["most"], scale["most"]), **(given or {})}, later["median_in_2023"])
    bought = buyers.electric(bonus(later["under_the_median"], later["above_the_median"]))
    return float(100 * buyers.share(bought, "aid_income", "under the ceiling") / bought.sum())


def more_for_low_incomes() -> list[int]:
    """Return the electric cars of 2022 by tenth that give low incomes their published part of 2024.

    The same factor in tenths 1 to 5, and another one in the others, for the same total. The decision keeps
    this list as an end of its range, never as its central value: it would be set on the answer.
    """
    name = "new_electric_cars_2022"
    cars = np.array(next(v["value"] for v in decision_on_cars().values if v["name"] == name), dtype=float)
    half = cars[:5].sum(), cars[5:].sum()

    def moved(factor: float) -> np.ndarray:
        return cars * np.repeat([factor, 1 - (factor - 1) * half[0] / half[1]], 5)

    low, high = 1.0, 2.0
    for _ in range(20):
        middle = (low + high) / 2
        enough = under_the_median({name: moved(middle).tolist()}) > PUBLISHED["under_the_median"]["value"]
        low, high = (low, middle) if enough else (middle, high)
    return [round(number) for number in moved(low)]


def figures() -> list[tuple[str, float, float, int]]:
    """Return each figure: its name in ``published.json``, the published value, ours, and the decimals."""
    scale = PUBLISHED["scale_of_2022"]
    buyers = Buyers(bonus(scale["most"], scale["most"]))
    price = next(v["value"] for v in buyers.decision.values if v["name"] == "electric_car_price")
    bought = buyers.electric({})
    ours = {
        "without_the_bonus": without_the_bonus(),
        "mean_bonus": min(scale["share_of_the_price"] * price, scale["most"]),
        "under_the_median": under_the_median(),
        **{
            f"electric_in_{kind}s": 100
            * buyers.share(bought, "dwelling", kind)
            / buyers.share(buyers.cars, "dwelling", kind)
            for kind in ("flat", "house")
        },
    }
    return [
        (name, PUBLISHED[name]["value"], float(value), 0 if name == "mean_bonus" else 1)
        for name, value in ours.items()
    ]


def how(name: str) -> str:
    """Say where a published figure comes from, and that the two with a tolerance prove little."""
    weak = "**weak check**, see `validation/README.md` and " if "tolerance" in PUBLISHED[name] else "see "
    return f"{weak}`published.json`"


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    from report import Figure, write

    write(
        HERE / "result.md",
        "Aid to buy an electric car in France: ours against published figures",
        HERE / "published.json",
        "`reformlab.investment.model`, on `fr-types-2019`",
        [
            Figure(PUBLISHED[name]["label"], *figure, how=how(name))
            for name, *figure in figures()
        ],
    )
    for variant in ("car_buyers_low", "car_buyers_same", "car_buyers_high"):
        given = next(v["set"] for v in decision_on_cars().variants if v["name"] == variant)
        print(f"{variant}: {without_the_bonus(given):+.1f} % of electric cars without the bonus")
    print("Electric cars of 2022 by tenth, with low incomes as published in 2024:", more_for_low_incomes())
