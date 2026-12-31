# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The step ``add``: one more characteristic for each household, from published shares or deciles.

Households alike in all that the tables read form a *kind*, and the values that the characteristic can take
are its *cases*. Each kind gets the shares of the cases that give every table (``fitting.rake``). Then each
household gets one of the values, or an amount.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any, NoReturn

import numpy as np

from reformlab.population.pipeline.conditions import EVERYONE, Condition, Rule
from reformlab.population.pipeline.fitting import (
    Curve,
    Shape,
    Target,
    even_places,
    linked_places,
    number_alike,
    pareto,
    pick,
    rake,
    tail_with_mean,
)
from reformlab.population.pipeline.households import MOST_MISPLACED, Households, misplaced
from reformlab.population.pipeline.published import CHECK_THE_TABLES, PublishedTable, cases_shown, in_words
from reformlab.population.synthesis import Assumption, Figure, Step
from reformlab.population.table import PopulationError
from reformlab.text import Text, in_both, listed, number

# The households that pass a threshold when it moves are right within about 10 rows, for any size of the table
# (test_pipeline.py). So 100 rows give the change within 10 %
ROWS_FOR_A_THRESHOLD = 100


@dataclass(frozen=True)
class Link:
    """A pair that no table shows: the new characteristic rises, or falls, with the column ``to``.

    Attributes:
        strength: Name of a number from -1 to 1. With a source, the link is estimated. Without, it is assumed.
        order: The words of the new characteristic, from the lowest to the highest. Once is enough: in the
            first link, when there are several.
    """

    to: str
    strength: str
    order: tuple[str, ...] = ()


@dataclass(frozen=True)
class Add:
    """Give each household one more characteristic, or an amount when the tables give limits.

    The shares are the closest to those of all households that give every table. The other columns do not
    count: what no table shows, and no ``link`` says, is taken as having no link.

    Attributes:
        tables: The last one is given exactly, the others as closely as they agree.
        when: The households concerned.
        counted: Column that says what each household counts for in the tables: its persons, or its cars.
        shape: How an amount spreads between two limits, see ``fitting.Curve``. The first table gives the
            curve of all households.
        mean_at_top: Name of the mean of those above the last limit of the first table: the mean income of the
            top tenth. The highest amounts then follow a Pareto curve that gives it.
        highest: Name of the number that ends the last interval, where the source leaves it open.
        partial: Tables that lack some groups on purpose. They then say nothing of the households of these
            groups.
        separately_by: Column whose values are treated one after the other: tables by department.
        link: One link or several, see ``Link``. Without their signs, their strengths add up to 1 at most.
    """

    name: str
    tables: tuple[str, ...]
    when: Condition = EVERYONE
    counted: str | None = None
    shape: Shape = "even"
    mean_at_top: str | None = None
    highest: str | None = None
    link: tuple[Link, ...] = ()
    partial: tuple[str, ...] = ()
    separately_by: str | None = None

    def run(self, homes: Households) -> Step:
        homes.new(self.name)
        concerned = homes.concerned(self.when)
        tables = [homes.read(table, self.name) for table in self.tables]
        homes.need([*([self.counted] if self.counted else ()), *(link.to for link in self.link)])
        if self.highest:
            tables = [table.closed_at(homes.number(self.highest)) for table in tables]
        column = homes.column(self.separately_by) if self.separately_by else np.zeros(len(homes), dtype=int)
        parts = []
        for value in np.unique(column[concerned]):
            rows = concerned & (column == value)
            some = (
                [table.only(self.separately_by, value) for table in tables] if self.separately_by else tables
            )
            parts.append((rows, _Fit(homes, self, rows, some).placed()))

        def values(shift: float = 0.0) -> np.ndarray:
            """Give every value, or those that the households would have further in their kind."""
            found = [placed.values(shift) for _, placed in parts]
            every = np.zeros(len(homes), dtype=np.result_type(*found))
            for (rows, _), its in zip(parts, found, strict=True):
                every[rows] = its
            return every

        homes.write(self.name, concerned, values()[concerned])
        homes.given.append(self.name)
        homes.links |= {frozenset((self.name, link.to)): link.strength for link in self.link}
        figures = self._how_far(homes, tables, parts)
        if tables[0].has_limits:
            homes.elsewhere[self.name] = values
            homes.assumed[self.shape] = _BETWEEN_LIMITS[self.shape]
            if concerned.sum() > 10 * ROWS_FOR_A_THRESHOLD:
                figures.append(smallest_move(homes.columns[self.name][concerned]))
        return self._said(homes, figures)

    def _how_far(
        self, homes: Households, tables: Sequence[PublishedTable], parts: Sequence[tuple[np.ndarray, _Placed]]
    ) -> list[Figure]:
        """Say how far the households are from each table. Stop when it is too far."""
        rows = np.array([concerned.sum() for concerned, _ in parts])
        figures = []
        for place, table in enumerate(tables):
            placed, with_groups = np.transpose([100 * np.array(part.gaps[place]) for _, part in parts])
            if (gap := np.average(placed, weights=rows)) > MOST_MISPLACED:
                homes.refuse(
                    Text(
                        f"With {rows.sum()} rows, {gap:.3g}% of the households are not in the case that "
                        f"{table.name} gives",
                        f"Avec {rows.sum()} lignes, {gap:.3g} % des ménages ne sont pas dans le cas que "
                        f"donne {table.name}",
                    ),
                    Text(
                        "Give more 'rows' in 'start': 20,000 suit most tables",
                        "Donnez plus de « rows » dans « start » : 20 000 conviennent à la plupart des "
                        "tableaux",
                    )
                    if len(homes) < 20_000
                    else Text(
                        "Put the rare cases of the tables together, or give more 'rows' in 'start'",
                        "Réunissez les cas rares des tableaux, ou donnez plus de « rows » dans « start »",
                    ),
                )
            if (gap := np.average(with_groups, weights=rows)) > MOST_MISPLACED:
                raise table.refusal(
                    Text(
                        "Its groups are not as large as those of the households already made: "
                        f"{gap:.3g}% of the households are in another case",
                        "Ses groupes n'ont pas la taille de ceux des ménages déjà faits : "
                        f"{gap:.3g} % des ménages sont dans un autre cas",
                    ),
                    CHECK_THE_TABLES,
                )
            figures.append(misplaced(table.name, gap))
            if self.separately_by:  # a part with few rows is less precise than the whole
                figures.append(misplaced(table.name, with_groups.max(), homes.called(self.separately_by)))
        return figures

    def _said(self, homes: Households, figures: Sequence[Figure]) -> Step:
        name, tables = homes.called(self.name), listed(self.tables)
        english = [f"Give each household its {name.en}, with the shares that come closest to {tables.en}."]
        french = [f"Donner à chaque ménage {name.fr}, avec les parts qui respectent au mieux {tables.fr}."]
        if len(self.tables) > 1:
            english.append("The last one is given exactly, the others as closely as they agree.")
            french.append("Le dernier est respecté exactement, les autres au mieux.")
        if self.mean_at_top:
            mean = homes.called(self.mean_at_top)
            english.append(f"The highest amounts follow a Pareto curve that gives {mean.en}.")
            french.append(f"Les montants les plus élevés suivent une courbe de Pareto qui donne {mean.fr}.")
        if self.highest:
            end = homes.called(self.highest)
            english.append(f"The last interval, open in the source, ends at {end.en}.")
            french.append(f"Le dernier intervalle, ouvert dans la source, s'arrête à {end.fr}.")
        for link in self.link:
            other, strength = homes.called(link.to), number(homes.number(link.strength), "g")
            english.append(f"Linked with {other.en}: strength {strength.en}, on a scale from -1 to 1.")
            french.append(f"Lien avec {other.fr} : force {strength.fr}, sur une échelle de -1 à 1.")
        return Step(
            Text(f"Add {name.en}", f"Ajouter {name.fr}"),
            Text(" ".join(english), " ".join(french)),
            figures,
        )


_LIMITS_SAY = Text(
    "The sources give limits, such as deciles, and not how the households are spread between them.",
    "Les sources donnent des limites, comme les déciles, et non la répartition des ménages entre elles.",
)
_BETWEEN = Text("Amounts between two published limits", "Montants entre deux limites publiées")
_BETWEEN_LIMITS = {
    "logistic": Assumption(
        "logistic_between_limits",
        _BETWEEN,
        Text("a smooth curve, the log-logistic one", "une courbe lisse, la log-logistique"),
        None,
        Text(
            "not tested by the build: another smooth curve, such as the log-normal one, gives the limits too",
            "non testée ici : une autre courbe lisse, comme la log-normale, redonne aussi les limites",
        ),
        assumption=_LIMITS_SAY,
    ),
    "even": Assumption(
        "even_between_limits",
        _BETWEEN,
        Text("spread evenly", "répartis également"),
        None,
        Text("not tested by the build", "non testée ici"),
        assumption=_LIMITS_SAY,
    ),
}


def smallest_move(amounts: np.ndarray) -> Figure:
    """Say how much a threshold on this amount must move for the table to give the change."""
    ranked, half = np.sort(amounts), ROWS_FOR_A_THRESHOLD // 2
    deciles = len(ranked) * np.arange(1, 10) // 10
    move = (ranked[deciles + half] - ranked[deciles - half]).max()
    return Figure(
        Text(
            "smallest move of a threshold that this table can answer, between the first and last deciles",
            "plus petit déplacement d'un seuil auquel ce tableau répond, entre premier et dernier déciles",
        ),
        float(f"{move:.2g}"),
    )


class _Fit:
    """One run of ``add``, for the rows concerned: from the tables to the value of each household."""

    def __init__(
        self, homes: Households, step: Add, rows: np.ndarray, tables: Sequence[PublishedTable]
    ) -> None:
        self.homes, self.step, self.tables = homes, step, tables
        self.size = int(rows.sum())
        self.columns = {name: values[rows] for name, values in homes.columns.items()}
        self.counts = np.ones(self.size)
        if step.counted:
            self.counts = self._counts(step.counted)
        if len({table.has_limits for table in tables}) > 1:
            _refuse_two_sorts(homes, step.name)
        self.rules = self._usable_rules(tables[0].has_limits)
        self.cases: _Values | _Intervals
        if tables[0].has_limits:
            self.cases = _Intervals.of(homes, step, tables, self.rules)
        else:
            self.cases = _Values.of(homes, step, tables)
        # Households alike in all that the tables and the rules read are one kind
        keys = {key for table in tables for key in table.keys}
        keys |= {column for rule in self.rules for column in rule.columns if column != step.name}
        self.kind = number_alike([self.columns[key] for key in sorted(keys)], self.size)
        first = np.unique(self.kind, return_index=True)[1]
        self.kinds = {key: self.columns[key][first] for key in sorted(keys)}
        self.kind_count = len(first)

    def _counts(self, counted: str) -> np.ndarray:
        """Return what each household counts for in the tables. All of them must count."""
        values = self.columns[counted]
        if not np.issubdtype(values.dtype, np.number) or values.min() <= 0:
            self.homes.refuse(
                Text(
                    f"'counted' needs a number above 0 for each household, and {counted} is not one",
                    f"« counted » demande un nombre au-dessus de 0 pour chaque ménage, et {counted} n'en est "
                    "pas toujours un",
                ),
                Text(
                    "Name a column such as the persons. If some have none, such as cars, leave these out "
                    "with 'when'",
                    "Nommez une colonne comme les personnes. Si certains ménages n'en ont pas, comme les "
                    "voitures, écartez-les avec « when »",
                ),
            )
        return np.asarray(values, dtype=float)

    def _usable_rules(self, is_amount: bool) -> list[Rule]:
        """Return the parts of the rules that can forbid a case before a household gets it.

        They must read groups of households already known, and not amounts. A rule with exceptions is only
        checked at the end, and so is an amount limited by another column.
        """
        known = {*self.homes.characteristics, self.step.name}
        parts = [part for rule in self.homes.rules if not rule.tolerated for part in rule.parts()]
        parts = [part for part in parts if self.step.name in part.columns and part.columns <= known]
        return [part for part in parts if not (is_amount and part.compares_columns)]

    def placed(self) -> _Placed:
        """Find the shares that all the tables agree on, and put each household at a place among them."""
        targets = [self._target(table) for table in self.tables]
        shares = self._shares(targets)
        places = even_places(self.kind, [self.columns[name] for name in self.homes.sorting])
        links = [(self.columns[link.to], self.homes.number(link.strength)) for link in self.step.link]
        links = [(other, strength) for other, strength in links if strength]
        if (whole := sum(abs(strength) for _, strength in links)) > 1 + 1e-9:
            self.homes.refuse(
                Text(
                    f"The strengths of its links add up to {whole:g}, without their signs",
                    f"Les forces de ses liens font {whole:g} en tout, sans leur signe",
                ),
                Text(
                    "Give numbers from -1 to 1. Without their signs, they add up to 1 at most",
                    "Donnez des nombres de -1 à 1. Sans leur signe, leur somme ne dépasse pas 1",
                ),
            )
        if links:
            places = linked_places(self.kind, places, links, self.counts)
        case, inside = pick(shares, self.kind, places)
        if self.step.mean_at_top and isinstance(self.cases, _Intervals):
            mean = self.homes.number(self.step.mean_at_top)
            self.cases = self.cases.with_mean_at_top(self.homes, mean, case, inside, self.counts)
        gaps = [self._gaps(*of_table, case) for of_table in zip(self.tables, targets, strict=True)]
        return _Placed(self.cases, shares, self.kind, places, gaps)

    def _gaps(self, table: PublishedTable, target: Target, case: np.ndarray) -> tuple[float, float]:
        """Return the part of the households that are not where the table says, once each has its value.

        A table of counts also says how large each group is, and the steps before can differ from it: the
        second number counts this too.
        """
        placed, ones = Target(target.cell[self.kind, case], target.wanted, self.counts), np.ones(self.size)
        gap = placed.misplaced(ones)
        if not table.counts:
            return gap, gap
        wanted = target.wanted[: len(table)]
        there = np.where((wanted > 0) | (table.numbers == 0), table.numbers, 0.0)
        published = np.append(there * wanted.sum() / there.sum(), target.wanted[len(table) :])
        return gap, replace(placed, wanted=published).misplaced(ones)

    def _target(self, table: PublishedTable) -> Target:
        """Return what a table counts, for each kind of household and each case."""
        group, group_of_line = table.groups(self.kinds, self.kind_count)
        total = np.bincount(group_of_line, table.numbers)
        absent = (group < 0) | (total[group] <= 0)
        if absent.any() and table.name not in self.step.partial:
            raise self._lacks(table, absent)
        counts = np.bincount(self.kind, self.counts, self.kind_count)
        of_group = np.bincount(group[~absent], counts[~absent], len(total))
        scale = np.divide(of_group, total, out=np.zeros(len(total)), where=total > 0)
        # Each line is a cell. Two more: the cases without a line, where nobody is, and those left free
        nobody, anybody = len(table), len(table) + 1
        line = self.cases.lines(table, group_of_line, len(total))
        cell = np.where(line < 0, nobody, line)[group]
        cell[absent] = anybody
        wanted = np.append(table.numbers * scale[group_of_line], [0.0, np.nan])
        return Target(cell, wanted, counts[:, None])

    def _shares(self, targets: Sequence[Target]) -> np.ndarray:
        """Return the share of each case in each kind of household."""
        impossible = self._impossible()
        closed = np.asarray(impossible.all(axis=1))
        if closed.any():
            self._no_case_left(closed)
        start = np.where(impossible, 0, np.maximum(self.cases.shares, 1e-12))
        kinds = np.repeat(np.arange(self.kind_count), start.shape[1]).reshape(start.shape)
        whole = Target(kinds, np.ones(self.kind_count))  # the shares of a kind add up to 1
        shares = rake(start, [whole, *(one for target in targets for one in (target, whole))])
        nothing = np.array(shares.sum(axis=1) < 0.5)
        if nothing.any():
            self._no_case_left(nothing)
        for table, target in zip(self.tables, targets, strict=True):
            if target.misplaced(shares) * 100 > MOST_MISPLACED:
                raise self._contradicted(table, target, shares)
        return shares

    def _impossible(self) -> np.ndarray:
        """Say which cases the rules forbid to each kind of household."""
        sample = self.cases.sample
        every = {key: np.repeat(values, len(sample)) for key, values in self.kinds.items()}
        every[self.step.name] = np.tile(sample, self.kind_count)
        size = self.kind_count * len(sample)
        broken = np.zeros(size, dtype=bool)
        for rule in self.rules:
            broken |= rule.broken(every, size)
        return broken.reshape(self.kind_count, len(sample))

    # What stops the step

    def _lacks(self, table: PublishedTable, absent: np.ndarray) -> PopulationError:
        cases = cases_shown({key: self.kinds[key] for key in table.keys}, absent)
        share = number(100 * absent[self.kind].mean(), ".3g")
        return table.refusal(
            Text(
                f"It counts nobody for some of the households already made: {cases.en}. They are "
                f"{share.en}% of those concerned",
                f"Il ne compte personne pour certains des ménages déjà faits : {cases.fr}. Ils sont "
                f"{share.fr} % de ceux concernés",
            ),
            Text(
                "Add these lines, or write the values as in the other tables. If the source does not give "
                "them, name the table under 'partial': it then says nothing of these households",
                "Ajoutez ces lignes, ou écrivez les valeurs comme dans les autres tableaux. Si la source "
                "ne les donne pas, nommez le tableau dans « partial » : il ne dit alors rien de ces ménages",
            ),
        )

    def _no_case_left(self, closed: np.ndarray) -> NoReturn:
        cases, against = cases_shown(self.kinds, closed), self._sources()
        self.homes.refuse(
            Text(
                f"No value of '{self.step.name}' is possible for these households: {cases.en}. "
                f"Together, {against.en} leave none",
                f"Aucune valeur de « {self.step.name} » n'est possible pour ces ménages : {cases.fr}. "
                f"Ensemble, {against.fr} n'en laissent aucune",
            ),
            Text(
                "Correct the table or the rule that is wrong about them, or leave them out with 'when'",
                "Corrigez le tableau ou la règle qui se trompe à leur sujet, ou écartez-les avec « when »",
            ),
        )

    def _contradicted(self, table: PublishedTable, target: Target, shares: np.ndarray) -> PopulationError:
        """Return the refusal of a table that the others do not allow, with its largest gap."""
        group = number_alike(list(table.keys.values()), len(table))
        wanted, now = target.wanted[: len(table)], target.totals(shares)[: len(table)]
        line = int(np.argmax(np.abs(now - wanted)))
        whole = wanted[group == group[line]].sum()
        given, found = (number(100 * one[line] / whole, ".3g") for one in (wanted, now))
        case = {name: values[line] for name, values in table.keys.items()}
        case |= self.cases.case_of(table, line, self.step.name)
        if apart := self.step.separately_by:
            case = {apart: self.columns[apart][0]} | case
        moved, others = number(100 * target.misplaced(shares), ".3g"), self._sources(without=table.name)
        return table.refusal(
            Text(
                f"It contradicts {others.en}: {moved.en}% of the households are in another case. "
                f"The largest gap is for {in_words(case)}: {given.en}% here, {found.en}% with the rest",
                f"Il contredit {others.fr} : {moved.fr} % des ménages sont dans un autre cas. Le plus grand "
                f"écart est pour {in_words(case)} : {given.fr} % dans ce tableau, {found.fr} % avec le reste",
            ),
            CHECK_THE_TABLES,
        )

    def _sources(self, without: str = "") -> Text:
        """Name the tables and the rules that say which cases are possible."""
        tables = [Text.same(table.name) for table in self.tables if table.name != without]
        rules = dict.fromkeys(in_both(rule.name) for rule in self.rules)
        return listed([*tables, *(Text(f"the rule '{one.en}'", f"la règle « {one.fr} »") for one in rules)])


@dataclass(frozen=True)
class _Placed:
    """The households of one fit: the shares of the cases in their kind, and the place of each one."""

    cases: _Values | _Intervals
    shares: np.ndarray
    kind: np.ndarray
    places: np.ndarray
    gaps: list[tuple[float, float]]  # for each table, see ``_gaps``

    def values(self, shift: float) -> np.ndarray:
        """Return the value of each household, at its place or ``shift`` further in its kind."""
        return self.cases.values(*pick(self.shares, self.kind, (self.places + shift) % 1))


@dataclass(frozen=True)
class _Values:
    """The cases of a characteristic: its values, from the lowest to the highest."""

    sample: np.ndarray  # a value in each case
    shares: np.ndarray  # share of each case before any table is read: all the same

    @classmethod
    def of(cls, homes: Households, step: Add, tables: Sequence[PublishedTable]) -> _Values:
        values = np.unique(np.concatenate([table.cases for table in tables]))
        if step.link and values.dtype.kind == "U":
            order = [str(value) for value in step.link[0].order]
            if sorted(order) != values.tolist():
                words = listed(values.tolist())
                homes.refuse(
                    Text(
                        f"Its link needs the words of '{step.name}' from the lowest to the highest. The "
                        f"tables have {words.en}",
                        f"Son lien a besoin des mots de « {step.name} » du plus bas au plus haut. Les "
                        f"tableaux ont {words.fr}",
                    ),
                    Text(
                        "Write each of them once in 'order'", "Écrivez chacun d'eux une fois dans « order »"
                    ),
                )
            values = np.array(order)
        return cls(values, np.full(len(values), 1 / len(values)))

    def lines(self, table: PublishedTable, group_of_line: np.ndarray, groups: int) -> np.ndarray:
        """Return the line of the table for each group and case, -1 where it has none."""
        order = np.argsort(self.sample)
        case = order[np.searchsorted(self.sample, table.cases.astype(self.sample.dtype), sorter=order)]
        line = np.full((groups, len(self.sample)), -1)
        line[group_of_line, case] = np.arange(len(table))
        return line

    def values(self, case: np.ndarray, inside: np.ndarray) -> np.ndarray:
        """Return the value of each household."""
        return np.asarray(self.sample[case])

    @staticmethod
    def case_of(table: PublishedTable, line: int, name: str) -> dict[str, Any]:
        """Return the case of a line, to name it."""
        return {name: table.cases[line]}


@dataclass(frozen=True)
class _Intervals:
    """The cases of an amount: the intervals between all the limits, of the tables and of the rules."""

    sample: np.ndarray  # an amount in each case
    shares: np.ndarray  # share of each case among all households
    edges: np.ndarray
    curve: Curve
    top_slope: float | None = None  # of the Pareto curve above the last limit of all the tables

    @classmethod
    def of(
        cls, homes: Households, step: Add, tables: Sequence[PublishedTable], rules: Sequence[Rule]
    ) -> _Intervals:
        curve = cls._curve(homes, step, tables[0])
        limits = [np.append(table.low, table.high) for table in tables]
        limits += [np.array(part.limits_of(step.name)) for rule in rules for part in (rule.when, rule.must)]
        edges = np.unique(np.concatenate(limits))
        edges = edges[edges >= 0]
        # A limit is an edge, so any amount inside an interval says whether a rule forbids the interval
        sample = np.where(np.isinf(edges[1:]), edges[:-1] + 1, (edges[:-1] + edges[1:]) / 2)
        return cls(sample, np.diff(curve.share_under(edges)), edges, curve)

    @staticmethod
    def _curve(homes: Households, step: Add, whole: PublishedTable) -> Curve:
        """Return the curve of all households, from the first table. If it counts, its groups are added up."""
        low, high, numbers = whole.low, whole.high, whole.numbers
        if whole.counts:
            (low, high), alike = np.unique(np.stack([low, high]), axis=1, return_inverse=True)
            numbers = np.bincount(alike.ravel(), numbers)
        if whole.keys and (not whole.counts or (low[1:] != high[:-1]).any()):
            groups = listed(list(whole.keys))
            homes.refuse(
                Text(
                    f"Its first table, {whole.name}, tells households apart by {groups.en}",
                    f"Son premier tableau, {whole.name}, distingue les ménages selon {groups.fr}",
                ),
                Text(
                    "Put first a table about all the households concerned: it gives the shape between the "
                    "limits",
                    "Mettez en premier un tableau sur tous les ménages concernés : il donne la forme entre "
                    "les limites",
                ),
            )
        order = np.argsort(low)
        low, high, under = low[order], high[order], np.cumsum(numbers[order])
        under = under / under[-1]
        amounts, shares = np.append(low[0], high), np.append(0.0, under)
        if step.shape == "logistic":  # it finds the two ends by itself
            inside = (amounts > 0) & (shares > 0) & (shares < 1 - 1e-12)
            amounts, shares = amounts[inside], shares[inside]
        if len(amounts) < 2 or np.isinf(amounts).any():
            homes.refuse(
                Text(
                    f"{whole.name} has no highest limit, or too few limits, for the shape '{step.shape}'",
                    f"{whole.name} n'a pas de limite haute, ou trop peu de limites, pour la forme "
                    f"« {step.shape} »",
                ),
                Text(
                    "Write 'shape: logistic' with two limits or more: this curve has no highest amount. Or "
                    "give the end of the last interval in 'assumptions', and its name in 'highest'",
                    "Écrivez « shape: logistic » avec deux limites ou plus : cette courbe n'a pas de montant "
                    "le plus haut. Ou donnez la fin du dernier intervalle dans « assumptions », et son nom "
                    "dans « highest »",
                ),
            )
        return Curve(amounts, shares, step.shape)

    def lines(self, table: PublishedTable, group_of_line: np.ndarray, groups: int) -> np.ndarray:
        """Return the line of the table that holds each interval, for each group, -1 where none does."""
        starts, stops = (np.searchsorted(self.edges, limits) for limits in (table.low, table.high))
        line = np.full((groups, len(self.sample)), -1)
        for place, (group, start, stop) in enumerate(zip(group_of_line, starts, stops, strict=True)):
            line[group, start:stop] = place
        return line

    def values(self, case: np.ndarray, inside: np.ndarray) -> np.ndarray:
        """Return the amount of each household, on the curve between the edges of its interval."""
        under = self.curve.share_under(self.edges)
        amounts = self.curve.amount_at(under[case] + inside * (under[case + 1] - under[case]))
        if self.top_slope:
            top = case == len(self.sample) - 1
            amounts[top] = pareto(self.edges[-2], self.top_slope, inside[top])
        return amounts

    def with_mean_at_top(
        self, homes: Households, mean: float, case: np.ndarray, inside: np.ndarray, counts: np.ndarray
    ) -> _Intervals:
        """Return the same cases, with this mean for all those above the last limit of the first table."""
        start, highest = float(self.curve.amounts[-1]), float(self.edges[-2])
        top, last = self.edges[case] >= start, case == len(self.sample) - 1
        others = (self.values(case, inside) * counts)[top & ~last].sum()
        mean_of_last = (mean * counts[top].sum() - others) / max(counts[last].sum(), 1e-300)
        if not np.isinf(self.edges[-1]) or not highest < mean_of_last < np.inf:
            homes.refuse(
                Text(
                    f"No curve gives a mean of {mean:g} above {start:g} with the limits of these tables",
                    f"Aucune courbe ne donne une moyenne de {mean:g} au-dessus de {start:g} avec les "
                    "limites de ces tableaux",
                ),
                Text(
                    "Check that 'mean_at_top' is about those above the last limit of the first table, and "
                    "that the tables leave their last interval open",
                    "Vérifiez que « mean_at_top » porte sur ceux au-dessus de la dernière limite du premier "
                    "tableau, et que les tableaux laissent ouvert leur dernier intervalle",
                ),
            )
        slope = tail_with_mean(highest, mean_of_last, inside[last], counts[last])
        return replace(self, top_slope=slope)

    @staticmethod
    def case_of(table: PublishedTable, line: int, name: str) -> dict[str, Any]:
        """Return the case of a line, to name it."""
        return {f"{name} from": float(table.low[line]), "to": float(table.high[line])}


def _refuse_two_sorts(homes: Households, name: str) -> NoReturn:
    homes.refuse(
        Text(
            f"Some of its tables have limits (from, to), and the others values of '{name}'",
            f"Certains de ses tableaux ont des limites (from, to), et les autres des valeurs de « {name} »",
        ),
        Text("Give tables of one sort", "Donnez des tableaux d'une seule sorte"),
    )
