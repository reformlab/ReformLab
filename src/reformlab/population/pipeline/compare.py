# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Put each table next to the households, line by line: those that made them, and those kept aside."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

import numpy as np

from reformlab.population.pipeline.add import Add
from reformlab.population.pipeline.conditions import EVERYONE, Condition
from reformlab.population.pipeline.households import Households
from reformlab.population.pipeline.published import MEAN, PublishedTable, read_published
from reformlab.population.pipeline.steps import Amount
from reformlab.population.synthesis import Figure, Step
from reformlab.population.table import column_names
from reformlab.text import Text, in_both, listed, number

if TYPE_CHECKING:
    from reformlab.population.pipeline.description import Description

# Our choice: what a table rounded to the percent, and a few thousand rows, can both give
CLOSE = 2.0


@dataclass(frozen=True)
class Line:
    """What a line of a table says, and what the households give.

    Attributes:
        published: As the table writes it.
        in_percent: The same, in % of its table or of its group, which make 100. None for a mean.
        obtained: In %, or in the unit of a mean. None when no household is concerned.
        gap: In points between two %, in % between two means. None when there is nothing to compare.
    """

    case: Text
    published: float
    in_percent: float | None
    obtained: float | None
    gap: float | None

    @property
    def is_close(self) -> bool:
        return self.gap is not None and abs(self.gap) <= CLOSE


@dataclass(frozen=True)
class Compared:
    """A table and the households.

    Attributes:
        table: Name of the file.
        about: The characteristic or the amount that it gives.
        gives: ``count``: the % of all the households of the table that are in each case. ``share``: the % of
            each group. ``mean``: the mean amount of each group.
        used: Whether it made the households. Without, it was kept aside to check them.
        absent: What it says and no household has, such as ``Heating: mains gas``. Often another word for a
            case of the other tables: its figures are then compared with 0.
    """

    table: str
    about: Text
    gives: Literal["count", "share", "mean"]
    used: bool
    lines: tuple[Line, ...]
    absent: tuple[Text, ...] = ()


@dataclass(frozen=True)
class Closeness:
    """How many figures of the tables the households give, within ``CLOSE`` points or %."""

    used: bool
    close: int
    compared: int
    within: float = CLOSE


@dataclass(frozen=True)
class Check:
    """Compare the households with tables that did not make them. No household changes."""

    name: str
    tables: tuple[str, ...]
    when: Condition = EVERYONE
    counted: str | None = None

    def run(self, homes: Households) -> Step:
        homes.need([self.name, *([self.counted] if self.counted else ())])
        homes.concerned(self.when)
        name, tables = homes.called(self.name), listed(self.tables)
        found = [_compared(homes, {}, {}, asked) for asked in _asked(self)]
        label = Text("largest gap, in points or in %", "plus grand écart, en points ou en %")
        gaps = [abs(line.gap) for one in found for line in one.lines if line.gap is not None]
        return Step(
            Text(f"Check {name.en}", f"Contrôler {name.fr}"),
            Text(
                f"Compare with {tables.en}, which did not make the households.",
                f"Comparer avec {tables.fr}, qui n'a pas servi à faire les ménages."
                if len(self.tables) == 1
                else f"Comparer avec {tables.fr}, qui n'ont pas servi à faire les ménages.",
            ),
            [Figure(label, round(max(gaps, default=0.0), 2))],
        )


def compare(homes: Households, description: Description) -> tuple[Compared, ...]:
    """Compare every table of a description with the finished households, once each."""
    asked = [_Asked(one, name) for name, some in description.start.margins.items() for one in some]
    asked += [one for _, step in description.steps for one in _asked(step)]
    # The last step that reads a table reads all of it
    whole = {(one.table, one.used): one for one in asked}
    return tuple(_compared(homes, description.names, description.values, one) for one in whole.values())


def closeness(tables: Sequence[Compared]) -> tuple[Closeness, ...]:
    """Say in a few numbers how good the whole is, apart for the tables kept aside."""
    found = []
    for used in (True, False):
        lines = [line for one in tables if one.used is used for line in one.lines if line.gap is not None]
        if lines:
            found.append(Closeness(used, sum(line.is_close for line in lines), len(lines)))
    return tuple(found)


@dataclass(frozen=True)
class _Asked:
    """A table to read, and the households that it is about."""

    table: str
    about: str
    when: Condition = EVERYONE
    counted: str | None = None
    used: bool = True


def _asked(step: object) -> Iterator[_Asked]:
    if isinstance(step, (Add, Check)):
        for one in step.tables:
            yield _Asked(one, step.name, step.when, step.counted, isinstance(step, Add))
    elif isinstance(step, Amount):
        yield from (_Asked(one, step.name, step.when) for one in step.means)


def _compared(
    homes: Households, names: Mapping[str, Text], values: Mapping[str, Mapping[str, Text]], asked: _Asked
) -> Compared:
    met = asked.when.met(homes.columns, len(homes))
    mine = {name: column[met] for name, column in homes.columns.items()}
    counts = mine[asked.counted].astype(float) if asked.counted else np.ones(int(met.sum()))
    path = homes.folder / asked.table
    of_means = path.is_file() and MEAN in column_names(path)
    known = [name for name in homes.known if name != asked.about]
    table = read_published(path, asked.about, known, mean=of_means)
    group, group_of_line = table.groups(mine, len(counts))
    counts = np.where(group < 0, 0, counts)  # a table can say nothing of some households
    if of_means:
        line = np.argsort(group_of_line)[group]
        obtained = np.bincount(line, counts * mine[asked.about], len(table))
        whole, expected = np.bincount(line, counts, len(table)), table.numbers
    else:
        # A table of counts is read as a whole. In one of shares, each group is a whole
        of_home, of_line = (np.zeros_like(some) if table.counts else some for some in (group, group_of_line))
        whole = np.bincount(np.maximum(of_home, 0), counts, of_line.max() + 1)[of_line]
        line = table.lines_of(mine, asked.about)
        obtained = 100 * np.bincount(line[line >= 0], counts[line >= 0], len(table))
        expected = 100 * table.numbers / np.bincount(of_line, table.numbers)[of_line]
    found = np.divide(obtained, whole, out=np.full(len(table), np.nan), where=whole > 0)
    lines = [
        Line(
            case,
            float(said),
            None if of_means else float(wanted),
            *_with_gap(float(wanted), float(ours), of_means),
        )
        for case, said, wanted, ours in zip(
            _cases(names, values, asked, table), table.numbers, expected, found, strict=True
        )
    ]
    about = in_both(names.get(asked.about, asked.about))
    gives: Literal["count", "share", "mean"] = "mean" if of_means else "count" if table.counts else "share"
    columns = {**table.keys, **({asked.about: table.cases} if len(table.cases) else {})}
    absent = tuple(
        _case(names, values, name, value)
        for name, column in columns.items()
        for value in dict.fromkeys(column.tolist())
        if not np.any(homes.columns[name] == value)
    )
    return Compared(asked.table, about, gives, asked.used, tuple(lines), absent)


def _with_gap(expected: float, obtained: float, relative: bool) -> tuple[float | None, float | None]:
    if np.isnan(obtained):
        return None, None
    if not relative:
        return obtained, obtained - expected
    return obtained, 100 * (obtained / expected - 1) if expected else None


def _cases(
    names: Mapping[str, Text], values: Mapping[str, Mapping[str, Text]], asked: _Asked, table: PublishedTable
) -> Iterator[Text]:
    """Say which households each line is about: ``Persons: 2, Heating: gas``."""
    columns = {**table.keys, **({asked.about: table.cases} if len(table.cases) else {})}
    for place in range(len(table)):
        parts = [_case(names, values, name, column[place]) for name, column in columns.items()]
        if table.has_limits:
            parts.append(_between(float(table.low[place]), float(table.high[place])))
        whole = Text("all", "tous")
        yield Text(*(", ".join(getattr(part, one) for part in parts or [whole]) for one in ("en", "fr")))


def _case(names: Mapping[str, Text], values: Mapping[str, Mapping[str, Text]], name: str, value: Any) -> Text:
    label, said = in_both(names.get(name, name)), values.get(name, {}).get(str(value), Text.same(str(value)))
    return Text(f"{label.en}: {said.en}", f"{label.fr} : {said.fr}")


def _between(low: float, high: float) -> Text:
    least, most = number(low, ",.10g"), number(high, ",.10g")
    if np.isinf(high):
        return Text(f"{least.en} or more", f"{least.fr} ou plus")
    if low == 0:
        return Text(f"less than {most.en}", f"moins de {most.fr}")
    return Text(f"{least.en} to {most.en}", f"de {least.fr} à {most.fr}")
