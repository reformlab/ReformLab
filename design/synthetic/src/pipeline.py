"""Whole households from public tables: one description (JSON), the same functions everywhere.

A step gives every household one more characteristic. Its shares are fitted to all the tables
given, then turned into whole households by an even sequence: nothing is drawn at random.
Needs numpy and pyarrow only.
"""

from __future__ import annotations

import csv
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

GOLDEN = (5**0.5 - 1) / 2
Columns = dict[str, np.ndarray]


# --- small helpers -----------------------------------------------------------------------------
def read_table(path: Path) -> Columns:
    """Read a CSV table: numbers as numbers, the rest as text. Empty cells are missing numbers."""
    with path.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    table = {}
    for name in rows[0]:
        values = [row[name] for row in rows]
        if any(len(value) > 1 and value[0] == "0" and value.isdigit() for value in values):
            table[name] = np.array(values)  # 01 is the code of a place, not the number 1
            continue
        try:
            numbers = np.array([float(value) if value else np.nan for value in values])
            whole = name not in ("share", "count", "mean") and np.all(numbers == np.round(numbers))
            table[name] = numbers.astype(np.int64) if whole else numbers
        except ValueError:
            table[name] = np.array(values)
    return table


def numbered(columns: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Number the different combinations: the first row of each, and the number of every row."""
    code = np.zeros(len(columns[0]), dtype=np.int64)
    for column in columns:
        values, index = np.unique(column, return_inverse=True)
        _, code = np.unique(code * len(values) + index, return_inverse=True)
    first = np.unique(code, return_index=True)[1]
    return first, code


def chosen(households: Columns, when: dict[str, Any] | None) -> np.ndarray:
    """Return the households that satisfy every condition: a value, a list, or a minimum and maximum."""
    size = len(next(iter(households.values())))
    kept = np.ones(size, dtype=bool)
    for name, wanted in (when or {}).items():
        column = households[name]
        if isinstance(wanted, dict):
            for word, sign in (("min", 1), ("max", -1)):
                if word in wanted:
                    limit = wanted[word]
                    limit = households[limit] if isinstance(limit, str) else limit
                    kept &= sign * (column - limit) >= -1e-9
        else:
            kept &= np.isin(column, wanted if isinstance(wanted, list) else [wanted])
    return kept


# --- shares of each kind of household, fitted to all the tables ----------------------------------
class Target:
    """One table, as cells of categories for each group of households, with their shares."""

    def __init__(self, name: str, group: np.ndarray, cell: np.ndarray, share: np.ndarray, mass: np.ndarray):
        self.name, self.mass = name, mass  # mass: what the table counts, by kind of household
        self.index = group[:, None] * share.shape[1] + cell[group]
        self.wanted = (share * np.bincount(group, mass, len(share))[:, None]).ravel()
        self.bound = ~np.isnan(self.wanted)

    def now(self, shares: np.ndarray) -> np.ndarray:
        counted = (self.mass[:, None] * shares).ravel()
        return np.bincount(self.index.ravel(), counted, len(self.wanted))

    def gap(self, shares: np.ndarray) -> float:
        """Part of what the table counts that sits in the wrong cell."""
        gaps = np.abs(self.now(shares) - self.wanted)[self.bound]
        return float(gaps.sum() / 2 / self.wanted[self.bound].sum())


def fit(shares: np.ndarray, targets: list[Target], rounds: int = 2000) -> tuple[np.ndarray, int]:
    """Iterative proportional fitting: the shares closest to the first ones that give every table."""
    for turn in range(1, rounds + 1):
        before = shares
        for target in targets:
            now = target.now(shares)
            factor = np.divide(target.wanted, now, out=np.ones_like(now), where=(now > 0) & target.bound)
            shares = shares * factor[target.index]
            shares = shares / shares.sum(axis=1, keepdims=True)
        if np.abs(shares - before).max() < 1e-5:
            break
    return shares, turn


def groups_of(households: Columns, first: np.ndarray, table: Columns, keys: list[str], name: str, partial=False):
    """Find the group of the table of each kind of household. A kind the table does not have is refused,
    or put in one more group that nothing binds when the description says the table is partial."""
    if not keys:
        return np.zeros(len(first), dtype=np.int64), np.zeros(len(next(iter(table.values()))), dtype=np.int64)
    kinds = [np.concatenate([households[key][first], table[key]]) for key in keys]
    _, code = numbered(kinds)
    groups, row = np.unique(code[len(first) :], return_inverse=True)
    place = np.searchsorted(groups, code[: len(first)])
    absent = (place == len(groups)) | (groups[np.minimum(place, len(groups) - 1)] != code[: len(first)])
    if absent.any() and partial:
        return np.where(absent, len(groups), place), row
    if absent.any():
        kind = {key: households[key][first][absent][0] for key in keys}
        raise ValueError(f"{name}: no line for {kind}")
    return place, row


# --- from shares to whole households ---------------------------------------------------------------
def places(households: Columns, kind: np.ndarray, link: dict[str, Any] | None) -> np.ndarray:
    """Give every household a number between 0 and 1, spread evenly inside its kind.

    Without ``link``, also evenly inside every other known characteristic: the new one depends on
    nothing else. A link makes the number rise, or fall, with another column.
    """
    size = len(kind)
    others = [column for column in households.values() if len(np.unique(column[:5000])) <= 60]
    order = np.lexsort([np.arange(size), *others[::-1], kind])
    even = (0.5 + GOLDEN * np.arange(size)) % 1
    if link:
        strength = float(link["strength"])  # -1 weakest, 0 no link, 1 strongest
        chance = np.empty(size)
        chance[order] = even
        start = np.flatnonzero(np.diff(kind[order], prepend=-1))
        count = np.diff(np.append(start, size))
        number = np.arange(size) - np.repeat(start, count)
        wide = np.repeat(count, count)
        for turn in (1, 2):  # first the rank of the other column, then the rank of the mix of both
            if turn == 1:
                order = np.lexsort([chance, households[link["to"]], kind])
                rank = np.empty(size)
                rank[order] = (number + 0.5) / wide
            else:
                score = strength * rank + (1 - abs(strength)) * chance
                order = np.lexsort([score, kind])
        even = (number + np.repeat((0.5 + GOLDEN * np.arange(len(start))) % 1, count)) / wide
    found = np.empty(size)
    found[order] = even
    return np.clip(found, 1e-12, 1 - 1e-12)


def pick(shares: np.ndarray, kind: np.ndarray, place: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return the category of each household and how far it is inside that category, from 0 to 1."""
    upper = np.cumsum(shares, axis=1)
    upper[:, -1] = 1
    flat = (upper + np.arange(len(shares))[:, None]).ravel()
    found = np.searchsorted(flat, kind + place)
    category = np.minimum(found - kind * shares.shape[1], shares.shape[1] - 1)
    high = upper[kind, category]
    low = high - shares[kind, category]
    return category, np.clip((place - low) / np.maximum(high - low, 1e-15), 0, 1)


class Curve:
    """A cumulative distribution read from a table: straight lines, or logistic in logarithms."""

    def __init__(self, amounts: np.ndarray, below: np.ndarray, shape: str):
        self.logistic = shape == "logistic"
        self.x, self.y = (np.log(amounts), np.log(below / (1 - below))) if self.logistic else (amounts, below)

    @staticmethod
    def _line(at: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        i = np.clip(np.searchsorted(x, at) - 1, 0, len(x) - 2)
        with np.errstate(invalid="ignore"):
            return y[i] + (at - x[i]) * (y[i + 1] - y[i]) / (x[i + 1] - x[i])

    def below(self, amount: np.ndarray) -> np.ndarray:
        if not self.logistic:
            return np.clip(self._line(amount, self.x, self.y), 0, 1)
        with np.errstate(divide="ignore", over="ignore"):
            score = self._line(np.log(amount), self.x, self.y)
        return np.where(amount <= 0, 0.0, np.where(np.isinf(amount), 1.0, 1 / (1 + np.exp(-score))))

    def amount(self, below: np.ndarray) -> np.ndarray:
        if not self.logistic:
            return self._line(below, self.y, self.x)
        return np.exp(self._line(np.log(below / (1 - below)), self.y, self.x))


# --- the steps of a description ----------------------------------------------------------------------
class Build:
    def __init__(self, description: dict[str, Any], folder: Path):
        self.about, self.folder = description, folder
        self.households: Columns = {}
        self.weight = 0.0
        self.log: list[dict[str, Any]] = []
        self.known: list[set[str]] = []  # columns seen together in a source
        self.comes_from: dict[str, str] = {}  # classes and tenths, with the column they are made of

    def run(self) -> "Build":
        self.start(self.about["start"])
        for step in self.about["steps"]:
            begun, (word, name) = time.perf_counter(), next(iter(step.items()))
            facts = getattr(self, word)(name, step)
            self.log.append({"step": f"{word} {name}", **facts, "seconds": round(time.perf_counter() - begun, 2)})
        return self

    def start(self, start: dict[str, Any]) -> None:
        """N identical households, or N rows of a file taken at even distance."""
        rows = start["rows"]
        if "file" not in start:
            self.weight = start["households"] / rows
            self.households = {"household_id": np.arange(1, rows + 1)}
            return
        table = pq.read_table(self.folder / start["file"])
        columns, texts = {}, {}
        for name in table.column_names:  # text as numbers until the rows are taken: it is much smaller
            column = table[name].combine_chunks()
            if pa.types.is_string(column.type):
                column = column.dictionary_encode()
            if pa.types.is_dictionary(column.type):
                texts[name], place = np.unique(column.dictionary.to_pylist(), return_inverse=True)
                columns[name] = place.astype(np.int16)[column.indices.to_numpy()]
            else:
                columns[name] = column.to_numpy()
        del table
        weights = columns.pop(start["weight"])
        order = np.lexsort([columns[name] for name in reversed(start["sorted_by"])])
        reached = np.cumsum(weights[order])
        taken = order[np.searchsorted(reached, (np.arange(rows) + 0.5) * reached[-1] / rows)]
        self.weight = float(reached[-1]) / rows
        self.households = {"household_id": np.arange(1, rows + 1)}
        for name, column in columns.items():
            self.households[name] = texts[name][column[taken]] if name in texts else column[taken]
        self.known.append(set(columns))

    def add(self, name: str, step: dict[str, Any]) -> dict[str, Any]:
        """Add a characteristic, or an amount when the tables give intervals or deciles."""
        kept = chosen(self.households, step.get("when"))
        tables = [read_table(self.folder / file) for file in step["tables"]]
        apart = step.get("separately_by")
        parts = np.unique(self.households[apart][kept]) if apart else [None]
        result: np.ndarray | None = None
        gaps, turns, kinds = [], 0, 0
        for part in parts:
            rows = kept & (self.households[apart] == part) if apart else kept
            some = {column: values[rows] for column, values in self.households.items()}
            its = [{c: v[t[apart] == part] for c, v in t.items() if c != apart} if apart else t for t in tables]
            values, gap, turn, kind = self._add(name, step, some, its)
            if result is None:
                empty = step.get("otherwise", 0)
                result = np.full(len(rows), empty, dtype=object if values.dtype.kind == "U" else values.dtype)
            result[rows] = values
            gaps.append(np.array(gap) * rows.sum())
            turns, kinds = max(turns, turn), kinds + kind
        assert result is not None
        self.households[name] = result.astype(str) if result.dtype == object else result
        for table in tables:
            self.known.append({name, *(c for c in table if c in self.households)})
        shown = dict(zip(step["tables"], (np.sum(gaps, axis=0) / kept.sum() * 100).round(3).tolist(), strict=True))
        return {"kinds of households": kinds, "rounds": turns, "gap with each table, % to move": shown}

    def _add(self, name: str, step: dict[str, Any], some: Columns, tables: list[Columns]):
        intervals = [_as_intervals(table) for table in tables]
        amount = intervals[0] is not None
        used = {"count", "share", "from", "to", "decile", name}
        keys = [[column for column in table if column not in used] for table in tables]
        rules = [rule for rule in self.about.get("rules", []) if name in rule["must"]
                 and "tolerated" not in rule and set(rule.get("when", {})) <= set(some)
                 and (not amount or isinstance(rule["must"][name], dict))]
        all_keys = sorted(set().union(*keys, *(rule.get("when", {}) for rule in rules)))
        first, kind = numbered([some[key] for key in all_keys]) if all_keys else (
            np.zeros(1, dtype=np.int64), np.zeros(len(some["household_id"]), dtype=np.int64))
        if amount:
            curve = _curve(intervals[0], step.get("shape", "even"))
            limits = [np.array(list(rule["must"][name].values()), float) for rule in rules]
            edges = np.unique(np.concatenate([*limits, *(np.concatenate([low, high]) for low, high, _ in intervals)]))
            below = curve.below(edges)
            shares, middle = np.diff(below), edges[:-1]
        else:
            middle = np.unique(np.concatenate([table[name] for table in tables]))
            shares = np.ones(len(middle)) / len(middle)
        shares = np.tile(shares / shares.sum(), (len(first), 1))
        shares = np.where(self._forbidden(name, rules, some, first, middle), 0, np.maximum(shares, 1e-12))
        targets: list[Target] = []
        counted = step.get("counted")
        mass = np.bincount(kind, some[counted] if counted else None, len(first)).astype(float)
        for file, table, its, interval in zip(step["tables"], tables, keys, intervals, strict=True):
            group, row = groups_of(some, first, table, its, file, file in step.get("partial", []))
            size = max(row.max(), group.max()) + 1  # a group without a line is bound by nothing
            if amount:
                low, high, share = interval
                position = np.lexsort([low, row])
                number = np.arange(len(row)) - np.searchsorted(row[position], row[position])
                wide = np.zeros((size, number.max() + 1))
                wide[row[position], number] = share[position]
                cell = np.zeros((size, len(middle)), dtype=np.int64)
                for one in range(row.max() + 1):
                    mine = position[row[position] == one]
                    cell[one] = np.searchsorted(low[mine], middle, side="right") - 1
            else:
                category = np.searchsorted(middle, table[name])
                wide = np.zeros((size, len(middle)))
                np.add.at(wide, (row, category), table["share" if "share" in table else "count"])
                cell = np.tile(np.arange(len(middle)), (size, 1))
            total = wide.sum(axis=1, keepdims=True)
            share = np.divide(wide, total, out=np.full_like(wide, np.nan), where=total > 0)
            targets.append(Target(file, group, cell, share, mass))
        shares, turns = fit(shares, targets)
        gaps = [target.gap(shares) for target in targets]
        if "order" in step.get("link", {}):  # names have no order of their own: the description gives it
            sorted_as = np.searchsorted(middle, np.array(step["link"]["order"]))
            shares, middle = shares[:, sorted_as], middle[sorted_as]
        category, inside = pick(shares, kind, places(some, kind, step.get("link")))
        if amount:
            low, high = below[category], below[category + 1]
            values = curve.amount(np.clip(low + inside * (high - low), 1e-9, 1 - 1e-6))
        else:
            values = middle[category]
        return values, gaps, turns, len(first)

    def _forbidden(self, name: str, rules: list, some: Columns, first: np.ndarray, middle: np.ndarray) -> np.ndarray:
        """A rule that ties the new characteristic to known ones makes some cases impossible."""
        no = np.zeros((len(first), len(middle)), dtype=bool)
        sample = {column: values[first] for column, values in some.items()}
        for rule in rules:
            wanted = rule["must"][name]
            if isinstance(wanted, dict):  # the case that starts at the maximum is out too
                inside = (middle >= wanted.get("min", -np.inf)) & (middle < wanted.get("max", np.inf))
            else:
                inside = chosen({name: middle}, {name: wanted})
            no[np.ix_(chosen(sample, rule.get("when")), ~inside)] = True
        return no

    def match(self, file: str, step: dict[str, Any]) -> dict[str, Any]:
        """Copy the columns of a household of a survey that looks the same."""
        table = pq.read_table(self.folder / file)
        donors = {name: table[name].to_numpy(zero_copy_only=False) for name in table.column_names}
        donors = {name: values.astype(str) if values.dtype == object else values for name, values in donors.items()}
        kept = np.flatnonzero(chosen(self.households, step.get("when")))
        some = {column: values[kept] for column, values in self.households.items()}
        ok = np.flatnonzero(chosen(donors, step.get("when")))
        donor, used = np.full(len(kept), -1), {}
        for size in range(len(step["keys"]), -1, -1):
            keys, left = step["keys"][:size], np.flatnonzero(donor < 0)
            both = [np.concatenate([some[key][left], donors[key][ok]]) for key in keys]
            code = numbered(both)[1] if keys else np.zeros(len(left) + len(ok), dtype=np.int64)
            mine, theirs = code[: len(left)], code[len(left) :]
            enough = np.bincount(theirs, minlength=code.max() + 1) >= (step["at_least"] if size else 1)
            order = ok[np.lexsort([ok, theirs])]
            weight, stratum = donors[step["weight"]][order], np.sort(theirs)
            total = np.bincount(stratum, weight, code.max() + 1)
            start = np.searchsorted(stratum, stratum)
            run = np.cumsum(weight)
            upper = (run - np.r_[0, run][start]) / total[stratum] + stratum
            go = enough[mine]
            place = places({c: v[left] for c, v in some.items()}, mine, None)
            found = np.searchsorted(upper, mine[go] + place[go])
            donor[left[go]] = order[np.minimum(found, len(order) - 1)]
            used[f"households with {size} keys"] = int(go.sum())
        for column in step["copy"]:
            text = donors[column].dtype.kind == "U"
            values = np.full(len(self.households["household_id"]), "none" if text else 0, dtype=donors[column].dtype)
            values[kept] = donors[column][donor]
            self.households[column] = values
        self.known.append({*step["keys"], *step["copy"]})
        return {**used, "different donors": len(np.unique(donor)), "donors": len(ok)}

    def amount(self, name: str, step: dict[str, Any]) -> dict[str, Any]:
        """An amount in proportion to a column, brought to a national total or to the mean of groups."""
        kept = chosen(self.households, step.get("when"))
        base = np.ones(len(kept))
        for column in step.get("multiply", []):
            base = base * self.households[column]
        base = np.where(kept, base * step.get("by", 1), 0.0)
        facts: dict[str, Any] = {}
        if "total" in step:
            factor = step["total"] / (base.sum() * self.weight)
            base, facts = base * factor, {"factor": round(float(factor), 6)}
        tables, wanted_by = [read_table(self.folder / file) for file in step.get("means", [])], []
        for file, table in zip(step.get("means", []), tables, strict=True):
            keys = [column for column in table if column != "mean"]
            group, row = groups_of(self.households, np.arange(len(base)), table, keys, file)
            wanted = np.zeros(row.max() + 1)
            wanted[row] = table["mean"]
            wanted_by.append((group, wanted, np.bincount(group, minlength=len(wanted))))
        for turn in range(50 if tables else 0):
            worst = 0.0
            for group, wanted, size in wanted_by:
                now = np.bincount(group, base, len(wanted)) / size
                base = base * np.divide(wanted, now, out=np.ones_like(now), where=now > 0)[group]
                some = (wanted > 0) & (now > 0)
                worst = max(worst, float(np.abs(now[some] / wanted[some] - 1).max()))
            facts = {"rounds": turn + 1, "worst gap in the last round, %": round(worst * 100, 3)}
            if worst < 1e-6:
                break
        for table in tables:
            self.known.append({name, *(c for c in table if c != "mean")})
        self.households[name] = base
        return facts

    def mix(self, name: str, step: dict[str, Any]) -> dict[str, Any]:
        """Add columns up, each times a number, and divide by another if asked."""
        total = sum(self.households[column] * number for column, number in step["of"].items())
        self.households[name] = total / self.households[step["per"]] if "per" in step else total
        return {"mean": round(float(self.households[name].mean()), 4)}

    def rank(self, name: str, step: dict[str, Any]) -> dict[str, Any]:
        """Cut the households, sorted by a column, into equal groups."""
        order = np.argsort(self.households[step["of"]], kind="stable")
        group = np.empty(len(order), dtype=np.int64)
        group[order] = np.arange(len(order)) * step["into"] // len(order) + 1
        self.households[name] = group
        self.comes_from[name] = step["of"]
        return {"groups": step["into"]}

    def band(self, name: str, step: dict[str, Any]) -> dict[str, Any]:
        """Put a column in classes: from these bounds, or from these lists of values."""
        column = self.households[step["of"]]
        labels = np.array(list(step["classes"]))
        if "bounds" in step:
            self.households[name] = labels[np.searchsorted(step["bounds"], column, side="right") - 1]
        else:
            found = np.full(len(column), "", dtype=labels.dtype)
            for label, values in step["classes"].items():
                found[np.isin(column, values)] = label
            if (found == "").any():
                raise ValueError(f"{name}: no class for {np.unique(column[found == ''])[:5]}")
            self.households[name] = found
        self.comes_from[name] = step["of"]
        return {"classes": len(labels)}

    # --- what must be true of every household -----------------------------------------------------------
    def check(self) -> list[dict[str, Any]]:
        """Count the households that break each rule. Nothing is corrected."""
        found = []
        for rule in self.about.get("rules", []):
            concerned = chosen(self.households, rule.get("when"))
            some = {name: values[concerned] for name, values in self.households.items()}
            broken = np.zeros(len(self.households["household_id"]), dtype=bool)
            broken[concerned] = ~chosen(some, rule["must"])
            share = float(broken.mean())
            found.append({"rule": rule["name"], "concerned": int(concerned.sum()), "broken": int(broken.sum()),
                          "share_pct": round(share * 100, 3), "tolerated_pct": rule.get("tolerated", 0),
                          "ok": share * 100 <= rule.get("tolerated", 0),
                          "examples": self.households["household_id"][broken][:3].tolist()})
        return found

    def links(self, columns: list[str]) -> dict[str, str]:
        """Say of each pair whether a source shows both together, or how strong the link was set by hand."""

        def origin(column: str) -> str:
            return origin(self.comes_from[column]) if column in self.comes_from else column

        known = [{origin(column) for column in seen} for seen in self.known]
        by_hand = {frozenset((next(iter(step.values())), origin(step["link"]["to"]))): step["link"]["strength"]
                   for step in self.about["steps"] if "link" in step}
        pairs = {}
        for i, one in enumerate(columns):
            for other in columns[i + 1 :]:
                pair = {origin(one), origin(other)}
                strength = by_hand.get(frozenset(pair), 0)
                pairs[f"{one} x {other}"] = "seen" if any(pair <= seen for seen in known) else f"set: {strength}"
        return pairs

    def table(self, columns: list[str] | None = None) -> pa.Table:
        columns = columns or list(self.households)
        size = len(self.households["household_id"])
        return pa.table({"household_id": self.households["household_id"],
                         "household_weight": np.full(size, self.weight),
                         **{n: self.households[n] for n in columns if n != "household_id"}})


def _as_intervals(table: Columns) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """Lower bound, upper bound and share of each line of a table of amounts; None for characteristics."""
    if "from" not in table:
        return None
    share = table["share"]
    return np.nan_to_num(table["from"], nan=0.0), np.where(np.isnan(table["to"]), np.inf, table["to"]), share


def _curve(interval: tuple[np.ndarray, np.ndarray, np.ndarray], shape: str) -> Curve:
    low, high, share = interval
    order = np.argsort(low)
    below = np.cumsum(share[order]) / share.sum()
    if shape == "logistic":
        return Curve(high[order][:-1], below[:-1], shape)
    return Curve(np.r_[low[order][0], high[order]], np.r_[0, below], shape)


def build(path: Path) -> Build:
    return Build(json.loads(path.read_text(encoding="utf-8")), path.parent).run()
