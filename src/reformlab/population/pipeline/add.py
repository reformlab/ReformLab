# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The step ``add``: one more characteristic for each household, from published shares or deciles.

Households alike in all that the tables read form a *kind*, and the values that the characteristic can take
are its *cases*. Each kind gets the shares of the cases that give every table (``fitting.rake``). Then each
household gets one of the values, or an amount.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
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
    pick,
    rake,
)
from reformlab.population.pipeline.households import MOST_MISPLACED, Households
from reformlab.population.pipeline.published import PublishedTable, cases_shown, in_words
from reformlab.population.synthesis import Figure, Step
from reformlab.population.table import PopulationError
from reformlab.text import Text, Written, in_both, listed, number

# The households that pass a threshold when it moves are right within about 10 rows, for any size of the table
# (test_pipeline.py). So 100 rows give the change within 10 %
ROWS_FOR_A_THRESHOLD = 100


@dataclass(frozen=True)
class Link:
    """A pair that no table shows: the new characteristic rises, or falls, with the column ``to``.

    Attributes:
        strength: Name of a number from -1 to 1. With a source, the link is estimated. Without, it is assumed.
        order: The words of the new characteristic, from the lowest to the highest.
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
        partial: Tables that lack some groups on purpose. They then say nothing of the households of these
            groups.
        separately_by: Column whose values are treated one after the other: tables by department.
        tolerated: Part of the households, in %, that a table can place differently from the others. Above
            the usual one, say ``why``.
    """

    name: str
    tables: tuple[str, ...]
    when: Condition = EVERYONE
    counted: str | None = None
    shape: Shape = "even"
    link: Link | None = None
    partial: tuple[str, ...] = ()
    separately_by: str | None = None
    tolerated: float = MOST_MISPLACED
    why: Written | None = None

    def run(self, homes: Households) -> Step:
        homes.new(self.name)
        homes.accept(self.tolerated, self.why)
        concerned = homes.concerned(self.when)
        tables = [homes.read(table, self.name) for table in self.tables]
        homes.need([name for name in (self.counted, self.link and self.link.to) if name])
        column = homes.column(self.separately_by) if self.separately_by else np.zeros(len(homes))
        found: list[np.ndarray] = []
        parts, misplaced = [], np.zeros(len(tables))
        for value in np.unique(column[concerned]):
            rows = concerned & (column == value)
            some = (
                [table.only(self.separately_by, value) for table in tables] if self.separately_by else tables
            )
            values, gaps = _Fit(homes, self, rows, some).households()
            parts.append(rows)
            found.append(values)
            misplaced += np.array(gaps) * rows.sum() / concerned.sum()
        values = np.empty(len(homes), dtype=np.result_type(*found))
        for rows, its in zip(parts, found, strict=True):
            values[rows] = its
        homes.write(self.name, concerned, values[concerned])
        homes.given.append(self.name)
        if self.link:
            homes.links[frozenset((self.name, self.link.to))] = self.link.strength
        figures = [
            Figure(
                Text(f"% of households misplaced in {table}", f"% de ménages mal placés dans {table}"),
                round(float(gap) * 100, 3),
            )
            for table, gap in zip(self.tables, misplaced, strict=True)
        ]
        if tables[0].has_limits and concerned.sum() > 10 * ROWS_FOR_A_THRESHOLD:
            figures.append(_smallest_move(values[concerned]))
        return self._said(homes, figures)

    def _said(self, homes: Households, figures: Sequence[Figure]) -> Step:
        name, tables = homes.called(self.name), listed(self.tables)
        english = [f"Give each household its {name.en}, with the shares that come closest to {tables.en}."]
        french = [f"Donner à chaque ménage {name.fr}, avec les parts qui respectent au mieux {tables.fr}."]
        if self.link:
            other, strength = homes.called(self.link.to), number(homes.number(self.link.strength), "g")
            english.append(f"Linked with {other.en}: strength {strength.en}, on a scale from -1 to 1.")
            french.append(f"Lien avec {other.fr} : force {strength.fr}, sur une échelle de -1 à 1.")
        if self.why:
            english.append(in_both(self.why).en)
            french.append(in_both(self.why).fr)
        return Step(
            Text(f"Add {name.en}", f"Ajouter {name.fr}"),
            Text(" ".join(english), " ".join(french)),
            figures,
        )


def _smallest_move(amounts: np.ndarray) -> Figure:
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
            self.counts = self.columns[step.counted].astype(float)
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

    def _usable_rules(self, is_amount: bool) -> list[Rule]:
        """Return the parts of the rules that can forbid a case before a household gets it.

        They must read groups of households already known, and not amounts. A rule with exceptions is only
        checked at the end, and so is an amount limited by another column.
        """
        known = {*self.homes.characteristics, self.step.name}
        parts = [part for rule in self.homes.rules if not rule.tolerated for part in rule.parts()]
        parts = [part for part in parts if self.step.name in part.columns and part.columns <= known]
        return [part for part in parts if not (is_amount and part.compares_columns)]

    def households(self) -> tuple[np.ndarray, list[float]]:
        """Return the value of each household, and the part of each table that is misplaced."""
        targets = [self._target(table) for table in self.tables]
        shares = self._shares(targets)
        places = even_places(self.kind, [self.columns[name] for name in self.homes.characteristics])
        link = self.step.link
        if link and (strength := self.homes.number(link.strength)):
            places = linked_places(self.kind, places, self.columns[link.to], strength)
        case, inside = pick(shares, self.kind, places)
        # The same comparison as for the shares, now with whole households
        placed = [Target(target.cell[self.kind, case], target.wanted, self.counts) for target in targets]
        return self.cases.values(case, inside), [target.misplaced(np.ones(self.size)) for target in placed]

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
            if target.misplaced(shares) * 100 > self.step.tolerated:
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
                f"{share.en} % of those concerned",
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
                f"It contradicts {others.en}: {moved.en} % of the households are in another case. "
                f"The largest gap is for {in_words(case)}: {given.en} % here, {found.en} % with the rest",
                f"Il contredit {others.fr} : {moved.fr} % des ménages sont dans un autre cas. Le plus grand "
                f"écart est pour {in_words(case)} : {given.fr} % dans ce tableau, {found.fr} % avec le reste",
            ),
            Text(
                "Check that they are about the same households, in the same year, with the same words. If "
                "the sources do differ, raise 'tolerated' in this step and say 'why'",
                "Vérifiez qu'ils parlent des mêmes ménages, la même année, avec les mêmes mots. Si les "
                "sources diffèrent vraiment, augmentez « tolerated » dans cette étape et dites pourquoi "
                "dans « why »",
            ),
        )

    def _sources(self, without: str = "") -> Text:
        """Name the tables and the rules that say which cases are possible."""
        tables = [Text.same(table.name) for table in self.tables if table.name != without]
        rules = dict.fromkeys(in_both(rule.name) for rule in self.rules)
        return listed([*tables, *(Text(f"the rule '{one.en}'", f"la règle « {one.fr} »") for one in rules)])


@dataclass(frozen=True)
class _Values:
    """The cases of a characteristic: its values, from the lowest to the highest."""

    sample: np.ndarray  # a value in each case
    shares: np.ndarray  # share of each case before any table is read: all the same

    @classmethod
    def of(cls, homes: Households, step: Add, tables: Sequence[PublishedTable]) -> _Values:
        values = np.unique(np.concatenate([table.cases for table in tables]))
        if step.link and values.dtype.kind == "U":
            order = [str(value) for value in step.link.order]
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
        """Return the curve of all households, from the first table."""
        if whole.keys:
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
        order = np.argsort(whole.low)
        low, high, under = whole.low[order], whole.high[order], np.cumsum(whole.numbers[order])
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
                    "Give the last 'to', or write 'shape: logistic' with two limits or more",
                    "Donnez le dernier « to », ou écrivez « shape: logistic » avec deux limites ou plus",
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
        return self.curve.amount_at(under[case] + inside * (under[case + 1] - under[case]))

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
