# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Say which homes are entitled to an aid under an income ceiling: their reference tax income.

No open file gives the reference tax income of a home with the persons who live there. So:

1. the census of 2020 gives the homes, with the tax household that holds the electricity contract
   (``census_2020_tax_households.py``);
2. INSEE publishes the deciles of declared and of disposable income by family, age, tenure and size.
   Each kind of home gets a spread of incomes that respects all of them;
3. in a kind of home, the declared and the disposable incomes rank the homes in the same order. So each
   declared income has its tenth of standard of living;
4. the tax income of the contract holder is a part of the declared income of the home, brought from 2019
   to 2023: the income that gives the voucher of 2025;
5. the aid to buy a car reads the income of the whole home, divided by its tax parts.

``fr_types_2019.py`` and ``fr_households_2019.py`` take their columns ``tax_income``, ``tax_units`` and
``tax_income_per_part`` from here, and ``validation/energy_voucher_2021/`` the homes of the campaign of
2021. The assumptions are in ``Choices``.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from functools import cache
from statistics import NormalDist
from typing import NamedTuple

import numpy as np
import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
from census_2020_tax_households import HOMES_FILE
from french_figures import POPULATIONS, national_figures

from reformlab.data.weights import WEIGHT_COLUMN
from reformlab.templates.energy_voucher import CEILINGS, TAX_INCOME, TAX_UNITS

FOLDER = POPULATIONS / "fr-types-2019"
TAX_INCOME_PER_PART = "tax_income_per_part"  # EUR per year, all the tax households of the home together
Columns = dict[str, np.ndarray]


class Choices(NamedTuple):
    """The assumptions that the range of results changes, one at a time."""

    contract_holder: bool = True  # the rule since 2025; False for the one before, on the whole home
    incomes_of_2023: bool = True  # False for those of 2019
    taxed: float = 0.9  # reference tax income over declared income: wages and pensions less 10 %
    # Income of the contract holder over that of a home with several tax households. None: the number of
    # its persons who work, are unemployed or have a pension, over that of the home
    holder: float | None = None
    same_rank: float = 1.0  # correlation between the ranks in declared and in disposable income


CEILINGS_2021 = (5600.0, 6700.0, 7700.0, 10800.0)
HIGHEST_CEILING = 20_000  # EUR by tax unit: a table cannot say who a higher one would help


def limits_every(step: int) -> np.ndarray:
    """Return the limits of the tax incomes by tax unit that a table tells apart.

    The ceilings of the law are among them. The homes above ``HIGHEST_CEILING`` are together.
    """
    return np.unique(np.r_[np.arange(0, HIGHEST_CEILING + 1, step), CEILINGS_2021, CEILINGS])


def incomes_between(limits: np.ndarray) -> np.ndarray:
    """Return the tax income taken in each cell: the middle, and 25,000 EUR above the last limit."""
    return np.r_[(limits[1:] + limits[:-1]) / 2, 25_000]


# The households of a cell are then spread between its limits: when a ceiling moves, the change is that of
# cells of 10 EUR, to within 20,000 households and 1.3 million EUR. See design/lot-10.md
STEP = 250
LIMITS = limits_every(STEP)
RARE = 1e-4  # a smaller share of the homes of a tenth is left to the others
HEAVIEST = 0.05  # the most that a line can hold of the households alike
# The sizes that the scale tells apart, with the units taken for each: 1, between 1 and 2, 2 or more
UNITS = np.array([1.0, 1.5, 2.1])

# Limits of the cells of declared or disposable income by consumption unit. The published deciles join them
_CELLS = np.r_[np.arange(0, 60_001, 250), 70_000, 80_000, 100_000, 150_000, 300_000].astype(float)
_SCORES = np.array([NormalDist().inv_cdf(tenth / 10) for tenth in range(1, 10)])


def share_below(amounts: np.ndarray, deciles: np.ndarray) -> np.ndarray:
    """Return the share of the households below each amount, from the nine deciles.

    From one decile to the next, the logarithm of income is a straight line of the normal score.
    """
    known, wanted = np.log(deciles), np.log(np.maximum(amounts, 1))
    line = np.clip(np.searchsorted(known, wanted) - 1, 0, 7)
    slope = np.diff(_SCORES) / np.diff(known)
    return np.array([NormalDist().cdf(z) for z in _SCORES[line] + (wanted - known[line]) * slope[line]])


class Spread(NamedTuple):
    """The kinds of homes and their incomes by consumption unit."""

    limits: np.ndarray  # of the cells of declared income
    declared: np.ndarray  # share of the homes of each kind in each cell
    disposable: np.ndarray  # disposable income of these homes, EUR by consumption unit
    homes: np.ndarray  # number of homes of each kind
    kind: np.ndarray  # kind of each line of the census
    worst_gap: float  # to a published decile, as a share of the group


@cache
def census() -> Columns:
    """Return the homes of the census, those of 5 persons or more together."""
    table = pq.read_table(FOLDER / HOMES_FILE)
    lines = {name: np.array(table[name].to_pylist()) for name in table.column_names}
    return lines | {"size": np.minimum(lines["persons"], 5)}


@cache
def spread() -> Spread:
    """Spread the homes of each kind over their declared and disposable incomes of 2019."""
    lines = census()
    age = np.where(np.isin(lines["age"], ("60 to 64", "65 to 74")), "60 to 74", lines["age"])
    size = np.where(lines["size"] == 5, "5 or more", lines["size"].astype(str))
    columns = np.array([lines["family"], age, lines["tenure"], size])
    kinds, kind = np.unique(columns, axis=1, return_inverse=True)
    kind = kind.ravel()
    homes = np.bincount(kind, lines["homes"])
    persons = np.bincount(kind, lines["homes"] * lines["persons"]) / homes

    table = pa_csv.read_csv(FOLDER / "published_deciles.csv")
    rows = [
        (row["income"], row["group"], row["kind"], np.array([row[f"d{tenth}"] for tenth in range(1, 10)]))
        for row in table.to_pylist()
    ]
    limits = np.unique(np.r_[_CELLS, *(deciles for *_, deciles in rows)])
    groups = dict(zip(("family", "age", "tenure", "size"), kinds, strict=True))
    found, gaps = {}, []
    for income in ("declared", "disposable"):
        everyone = next(row[3] for row in rows if row[0] == income and row[1] == "all")
        deciles = [
            (groups[group] == name, nine)
            for kept, group, name, nine in rows
            if kept == income and group != "all"
        ]
        found[income], gap = _fit(homes * persons, limits, everyone, deciles)
        gaps.append(gap)
    disposable = _same_rank(found["declared"], found["disposable"], limits)
    return Spread(limits, found["declared"], disposable, homes, kind, max(gaps))


def _fit(
    persons: np.ndarray,
    limits: np.ndarray,
    everyone: np.ndarray,
    deciles: Sequence[tuple[np.ndarray, np.ndarray]],
) -> tuple[np.ndarray, float]:
    """Return the share of each kind of home in each cell of income, and the worst gap to a decile.

    The number of persons of each kind is that of the census, and a tenth of the persons of each group
    is between two of its deciles: INSEE counts persons. Inside a tenth, the shape is that of all homes,
    and flat under the first decile, where nothing is published.
    """
    first = everyone[0]
    below = np.r_[0, share_below(limits[1:-1], everyone), 1]
    start = np.diff(np.where(limits < first, 0.1 * limits / first, below))
    number = persons[:, None] * start
    middles = (limits[1:] + limits[:-1]) / 2
    groups = [(kinds, np.searchsorted(nine, middles)) for kinds, nine in deciles]
    for _ in range(300):
        for kinds, tenth in groups:
            now = np.bincount(tenth, number[kinds].sum(axis=0), 10)
            number[kinds] *= (now.sum() / 10 / now)[tenth]
        number *= (persons / number.sum(axis=1))[:, None]
    wanted, gaps = np.arange(1, 11) / 10, []
    for kinds, tenth in groups:
        now = np.cumsum(np.bincount(tenth, number[kinds].sum(axis=0), 10))
        gaps.append(np.abs(now / now[-1] - wanted).max())
    return number / persons[:, None], float(max(gaps))


def _same_rank(declared: np.ndarray, disposable: np.ndarray, limits: np.ndarray) -> np.ndarray:
    """Return the disposable income at the middle of each cell of declared income, at the same rank."""
    ranks = np.cumsum(declared, axis=1) - declared / 2
    reached = np.c_[np.zeros(len(disposable)), np.cumsum(disposable, axis=1)]
    grows = np.arange(len(limits)) * 1e-12  # an empty cell has one rank for two incomes
    return np.stack(
        [np.interp(rank, known + grows, limits) for rank, known in zip(ranks, reached, strict=True)]
    )


def growth(declared: np.ndarray) -> np.ndarray:
    """Return by how much to multiply each declared income of 2019 to bring it to 2023."""
    table = pa_csv.read_csv(FOLDER / "published_growth.csv")
    national = national_figures(FOLDER)
    prices = national["consumer_prices_2023"] / national["consumer_prices_2019"]
    by_decile = table["index_2023"].to_numpy() / table["index_2019"].to_numpy() * prices
    deciles = pa_csv.read_csv(FOLDER / "published_deciles.csv").to_pylist()
    everyone = next(row for row in deciles if row["income"] == "declared" and row["group"] == "all")
    return np.interp(declared, [everyone[f"d{tenth}"] for tenth in range(1, 10)], by_decile)


def _tenths(choices: Choices) -> list[np.ndarray]:
    """Return the tenth of standard of living, from 0, of each kind of home and cell of declared income.

    With a correlation between ranks under 1, there are 21 versions, as likely as each other.
    """
    incomes = spread()
    levels = [incomes.disposable]
    if choices.same_rank < 1:
        normal = NormalDist()
        ranks = np.cumsum(incomes.declared, axis=1) - incomes.declared / 2
        scores = np.vectorize(normal.inv_cdf)(np.clip(ranks, 1e-6, 1 - 1e-6))
        noises = [normal.inv_cdf((draw + 0.5) / 21) for draw in range(21)]
        other = (1 - choices.same_rank**2) ** 0.5
        levels = [
            np.stack(
                [
                    np.interp(choices.same_rank * score + other * noise, score, living)
                    for score, living in zip(scores, incomes.disposable, strict=True)
                ]
            )
            for noise in noises
        ]
    number = np.tile((incomes.homes[:, None] * incomes.declared).ravel(), len(levels))
    order = np.argsort(np.concatenate([level.ravel() for level in levels]), kind="stable")
    reached = np.empty(len(number))
    reached[order] = np.cumsum(number[order]) - number[order] / 2
    tenths = np.minimum(reached / number.sum() * 10, 9).astype(np.int64)
    return list(tenths.reshape(len(levels), *incomes.declared.shape))


def _tax_units(persons: np.ndarray) -> np.ndarray:
    """Return the units of a tax household: 1, then 0.5 for the second person and 0.3 for each other."""
    return np.where(persons == 1, 1.0, 1.5 + 0.3 * (persons - 2))


def tax_parts(lines: Columns) -> np.ndarray:
    """Return the tax parts of all the tax households of each home, together.

    An adult has 1 part, a child 0.5, or 1 from the third one, and a parent who lives alone 0.5 more. The
    other tax households of a home are adults without a child: the children go with the reference person.
    A spouse is counted when a couple makes one declaration, or when two persons of a declaration work or
    have a pension. For 6 homes in 100, the census does not tell if there is a spouse or one more child.
    """
    declared, one = lines["persons_declared"], lines["tax_households"] == 1
    couple = np.isin(lines["family"], ("couple", "couple with children"))
    adults = 1 + (declared > 1) * ((couple & one) | (lines["earners_declared"] == 2))
    children = declared - adults
    alone = (lines["family"] == "one parent") & (children > 0)
    parts = adults + 0.5 * children + 0.5 * np.maximum(children - 2, 0) + 0.5 * alone
    return np.asarray(parts + lines["tax_households"] - 1)


def homes_by_tax_income(
    choices: Choices = Choices(), by: np.ndarray | None = None, limits: np.ndarray = LIMITS
) -> np.ndarray:
    """Count the homes by tenth of standard of living, size of the tax household and tax income by unit.

    The last three axes of the answer are the 10 tenths, the 3 sizes of ``UNITS`` and the cells between
    ``limits``. The first one is the group of each line of the census, numbered from 0 in ``by``: one
    without it.
    """
    lines, incomes = census(), spread()
    group = np.zeros(len(lines["homes"]), dtype=np.int64) if by is None else by
    persons, part = lines["persons"], np.ones(len(group))
    if choices.contract_holder:
        persons = lines["persons_declared"]
        by_earners = np.where(
            lines["earners"] > 0,
            lines["earners_declared"] / np.maximum(lines["earners"], 1),
            1 / lines["tax_households"],
        )
        part = np.where(
            lines["tax_households"] == 1, 1.0, by_earners if choices.holder is None else choices.holder
        )
    units = _tax_units(persons)
    size = np.digitize(units, (1 + 1e-9, 2 - 1e-9))
    # Tax income by tax unit of the contract holder, for 1 EUR declared by consumption unit of the home
    rate = np.round(choices.taxed * lines["consumption_units"] * part / units, 9)
    alike, line = np.unique(np.array([group, incomes.kind, size, rate]), axis=1, return_inverse=True)
    homes = np.bincount(line.ravel(), lines["homes"])
    group, kind, size = (column.astype(np.int64) for column in alike[:3])
    rate = alike[3]

    # Cut the cells of declared income where the tax income passes a limit: homes are even in a cell
    declared = incomes.limits
    declared = declared * growth(declared) if choices.incomes_of_2023 else declared
    wide = np.diff(declared)
    passes = np.minimum(limits[1:] / np.maximum(rate, 1e-9)[:, None], declared[-1])
    cuts = np.sort(np.c_[np.tile(declared, (len(rate), 1)), passes], axis=1)
    middles = (cuts[:, 1:] + cuts[:, :-1]) / 2
    cell = np.minimum(np.searchsorted(declared, middles, side="right") - 1, len(wide) - 1)
    number = homes[:, None] * incomes.declared[kind[:, None], cell] * np.diff(cuts, axis=1) / wide[cell]
    income = np.searchsorted(limits, middles * rate[:, None], side="right") - 1

    shape = (int(group.max()) + 1, 10, len(UNITS), len(limits))
    versions = _tenths(choices)
    counted = np.zeros(np.prod(shape))
    for tenths in versions:
        place = np.ravel_multi_index(
            np.broadcast_arrays(group[:, None], tenths[kind[:, None], cell], size[:, None], income), shape
        )
        counted += np.bincount(place.ravel(), number.ravel(), len(counted))
    return counted.reshape(shape) / len(versions)


def split_by_tax_income(types: pa.Table, choices: Choices = Choices()) -> pa.Table:
    """Split each type of household between the tax incomes and sizes of the homes of its tenth.

    The number of households of a type does not change, nor what they burn. Two types of the same tenth
    get the same shares: no open file says more.
    """
    homes = homes_by_tax_income(choices)[0]
    shares = homes / homes.sum(axis=(1, 2), keepdims=True)
    tenth = types["income_decile"].to_numpy() - 1
    row, size, cell = np.nonzero(shares[tenth] > RARE)
    part = shares[tenth[row], size, cell]
    part /= np.bincount(row, part)[row]
    # In tenths of a household, for a file five times smaller. The heaviest line gets what is left
    whole = types[WEIGHT_COLUMN].to_numpy()
    weights = np.round(whole[row] * part, 1)
    row, size, cell, weights = (column[weights > 0] for column in (row, size, cell, weights))
    heaviest = np.lexsort((-weights, row))[np.unique(row, return_index=True)[1]]
    weights[heaviest] += whole - np.bincount(row, weights)

    split = _set(types.take(row), {"household_id": np.arange(1, len(row) + 1), WEIGHT_COLUMN: weights})
    return _with_columns(split, size, cell)


def _set(table: pa.Table, columns: Columns) -> pa.Table:
    """Return the table with new values in some of its columns."""
    for name, values in columns.items():
        table = table.set_column(table.column_names.index(name), name, pa.array(values))
    return table


def draw_tax_income(households: pa.Table, seed: int, choices: Choices = Choices()) -> pa.Table:
    """Give each household the tax income and size of one home like it, drawn at random.

    Alike: same tenth, persons (up to 5), tenure and age of the reference person. Where the census has no
    such home, only the tenth and the persons count.
    """
    lines = census()
    age = np.select(
        [np.isin(lines["age"], ("65 to 74", "75 or more")), np.isin(lines["age"], ("under 30", "30 to 39"))],
        ["65 or more", "under 40"],
        "40 to 64",
    )
    kinds, by = np.unique([lines["size"].astype(str), lines["tenure"], age], axis=1, return_inverse=True)
    homes = homes_by_tax_income(choices, by.ravel())
    number = {tuple(kind): homes[place] for place, kind in enumerate(kinds.T.tolist())}
    persons = np.minimum(households["persons"].to_numpy(), 5).astype(str)
    of_household = np.array([persons, households["tenure"].to_pylist(), households["age_band"].to_pylist()])
    tenth = households["income_decile"].to_numpy() - 1

    draw = np.random.default_rng(seed)
    drawn = np.empty(households.num_rows, dtype=np.int64)
    alike, place = np.unique([*of_household, tenth.astype(str)], axis=1, return_inverse=True)
    rows_of = np.split(np.argsort(place.ravel(), kind="stable"), np.cumsum(np.bincount(place.ravel()))[:-1])
    for (size, tenure, age_band, of_tenth), rows in zip(alike.T.tolist(), rows_of, strict=True):
        counted = number.get((size, tenure, age_band), np.zeros_like(homes[0]))[int(of_tenth)]
        if not counted.sum():
            counted = homes[kinds[0] == size].sum(axis=0)[int(of_tenth)]
        drawn[rows] = draw.choice(counted.size, len(rows), p=counted.ravel() / counted.sum())
    size_drawn, cell = np.unravel_index(drawn, homes.shape[2:])
    return _with_columns(households, size_drawn, cell)


def with_tax_income_per_part(table: pa.Table, alike: Sequence[str]) -> pa.Table:
    """Add the reference tax income of the whole home by tax part, which decides the aid to buy a car.

    The rows with the same values in the columns ``alike`` get together the incomes of all the homes of their
    tenth, in the order of their ``tax_income`` by tax unit. A row with more than 5 % of these households is
    cut into equal ones: the change is then smooth when a ceiling moves. The rest is that of ``Choices()``:
    the range is written in the decision that reads the column.
    """
    group = np.unique([table[name].to_pylist() for name in alike], axis=1, return_inverse=True)[1].ravel()
    weights = table[WEIGHT_COLUMN].to_numpy()
    pieces = np.ceil(weights / (HEAVIEST * np.bincount(group, weights)[group])).astype(np.int64)
    if pieces.max() > 1:
        each = np.floor(weights / pieces * 10) / 10  # in tenths of a household. The first one gets the rest
        first = np.cumsum(pieces) - pieces
        row = np.repeat(np.arange(len(pieces)), pieces)
        weights, group, table = each[row], group[row], table.take(row)
        weights[first] += table[WEIGHT_COLUMN].to_numpy()[first] - each * pieces
        table = _set(table, {"household_id": np.arange(1, len(row) + 1), WEIGHT_COLUMN: weights})

    # The place of each row in its group, from 0 to 1: a point of the share that its weight takes
    rows = np.lexsort((table[TAX_INCOME].to_numpy() / table[TAX_UNITS].to_numpy(), group))
    in_order, group = weights[rows], group[rows]
    before = np.cumsum(in_order) - in_order
    place = before - before[np.searchsorted(group, group)] + in_order * _far_apart(group)
    place /= np.bincount(group, in_order)[group]
    by_part, tenth = np.empty(len(rows)), table["income_decile"].to_numpy()[rows]
    for number, (below, limits) in enumerate(homes_below(), start=1):
        by_part[rows[tenth == number]] = np.interp(place[tenth == number], below, limits)
    return table.append_column(TAX_INCOME_PER_PART, pa.array(np.ceil(by_part)))


def homes_below() -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Give, for each tenth, the share of the homes below some incomes by tax part, and these incomes.

    Homes are even in a cell of declared income. So the share is a straight line between two limits of cells.
    """
    lines, incomes = census(), spread()
    rate = np.round(Choices().taxed * lines["consumption_units"] / tax_parts(lines), 9)
    alike, line = np.unique([incomes.kind, rate], axis=1, return_inverse=True)
    kind = alike[0].astype(np.int64)
    limits = incomes.limits * growth(incomes.limits) * alike[1][:, None]
    homes = np.bincount(line.ravel(), lines["homes"])[:, None] * incomes.declared[kind]
    by_euro, tenth = homes / np.diff(limits, axis=1), _tenths(Choices())[0][kind]
    ends = np.r_[limits[:, :-1].ravel(), limits[:, 1:].ravel()]
    order = np.argsort(ends)
    ends = ends[order]
    for number in range(10):
        here = np.where(tenth == number, by_euro, 0).ravel()
        slopes = np.cumsum(np.r_[here, -here][order])
        below = np.r_[0, np.cumsum(slopes[:-1] * np.diff(ends))]
        yield below / below[-1], ends


def _far_apart(rank: np.ndarray) -> np.ndarray:
    """Return numbers from 0 to 1 that put rows of close ranks far apart: multiples of the golden ratio."""
    return np.asarray(rank * (5**0.5 - 1) / 2 % 1)


def _with_columns(table: pa.Table, size: np.ndarray, cell: np.ndarray) -> pa.Table:
    """Add ``tax_income`` and ``tax_units``, given the size and the cell of income of each row.

    The households of a cell are spread evenly between its limits: all in the middle, they would gain or
    lose a voucher together, and a ceiling raised by 100 EUR would often change nothing. Similar rows,
    which follow each other, are put far apart.
    """
    group = size * len(LIMITS) + cell
    rows = np.argsort(group, kind="stable")
    group = group[rows]
    first = np.searchsorted(group, group)
    rows = rows[np.lexsort((_far_apart(np.arange(len(rows)) - first), group))]
    weights = table[WEIGHT_COLUMN].to_numpy()[rows]
    before = np.r_[0, np.cumsum(weights)]
    last = np.searchsorted(group, group, side="right")
    place = np.empty(len(rows))
    place[rows] = (before[:-1] + weights / 2 - before[first]) / (before[last] - before[first])
    by_unit = np.where(
        cell < len(LIMITS) - 1,
        LIMITS[cell] + place * np.diff(LIMITS, append=LIMITS[-1])[cell],
        incomes_between(LIMITS)[-1],
    )
    tax_income = np.floor(by_unit * UNITS[size])  # whole euros, and never up to the limit above
    return table.append_column(TAX_INCOME, pa.array(tax_income)).append_column(
        TAX_UNITS, pa.array(UNITS[size])
    )
