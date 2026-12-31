# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Run the steps of a description, check each household, and say which pairs of columns a source shows."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pyarrow as pa

from reformlab.data.weights import WEIGHT_COLUMN
from reformlab.population.pipeline.add import Add
from reformlab.population.pipeline.compare import Compared, closeness, compare
from reformlab.population.pipeline.conditions import ALWAYS, Rule
from reformlab.population.pipeline.description import Description
from reformlab.population.pipeline.households import IDENTIFIER, Households
from reformlab.population.pipeline.published import in_words
from reformlab.population.pipeline.steps import Amount
from reformlab.population.synthesis import (
    DATA_FILE,
    Assumption,
    Check,
    Figure,
    Recipe,
    Source,
    Step,
    write_numbered,
    write_recipe,
)
from reformlab.population.table import PopulationError, check_table
from reformlab.text import Text, in_both, listed, number, said

_EXAMPLES = 3
_DIGITS = 5  # of an amount written in the table: 1 EUR for an income of 30,000


@dataclass(frozen=True)
class Pair:
    """Two characteristics, and how it is known that they go together.

    ``seen``: a table or a survey shows both. ``estimated`` or ``assumed``: a link says it, whose strength has
    a source or not. ``apart``: nothing says it, so they go together only through the other columns.
    """

    columns: tuple[str, str]
    known: Literal["seen", "estimated", "assumed", "apart"]
    strength: float | None = None


@dataclass(frozen=True)
class Built:
    """A population, with what its recipe says."""

    description: Description
    table: pa.Table
    steps: tuple[Step, ...]
    assumptions: tuple[Assumption, ...]
    pairs: tuple[Pair, ...]
    tables: tuple[Compared, ...] = ()  # only if asked, see ``build``

    def write(
        self,
        folder: Path,
        checks: Sequence[Check] = (),
        sources: Sequence[Source] = (),
        energy_voucher: Mapping[str, Any] | None = None,
        carbon_tax: Mapping[str, Any] | None = None,
    ) -> None:
        """Write ``data.parquet`` and ``recipe.json``, or refuse a table that cannot be simulated.

        ``checks`` are comparisons with published figures that the description does not use, and ``sources``
        say where these come from. For ``energy_voucher`` and ``carbon_tax``, see ``Recipe``.
        """
        about = self.description
        check_table(self.table)
        recipe = Recipe(
            id=about.id,
            title=in_both(about.title),
            description=in_both(about.description),
            years=about.years,
            sources=(*about.sources, *sources),
            steps=self.steps,
            assumptions=self.assumptions,
            checks=checks,
            warnings=about.warnings,
            values=about.values,
            energy_voucher=energy_voucher or {},
            tables=self.tables,
            closeness=closeness(self.tables),
            pairs=self.pairs if self.tables else (),
            names={
                name: about.names[name]
                for name in self.table.column_names
                if self.tables and name in about.names
            },
            carbon_tax=carbon_tax or {},
        )
        folder.mkdir(parents=True, exist_ok=True)
        write_numbered(folder / DATA_FILE, self.table)
        write_recipe(folder, recipe, DATA_FILE)


def build(
    description: Description, change: Mapping[str, float] | None = None, *, each_line: bool = False
) -> Built:
    """Make the households of a description.

    Args:
        description: What to make, from ``read_description``.
        change: Other values for some assumptions, by name: the ends of their range, for example.
        each_line: Also put each line of each table next to what the households give. It takes up to a half
            more time.

    Raises:
        PopulationError: If a table or a step cannot be used, or if households break a rule.
    """
    change = change or {}
    if unknown := change.keys() - {one.name for one in description.assumptions}:
        raise ValueError(f"no such assumption: {sorted(unknown)}")
    numbers = {
        one.name: description.number(one.name)
        for one in description.assumptions
        if isinstance(one.value, (int, float))
    }
    words = {**description.names, **{one.name: one.label for one in description.assumptions}}
    homes = Households(description.folder, numbers | dict(change), words, (*ALWAYS, *description.rules))
    steps = []
    given = [(step.name, step.tables) for _, step in description.steps if isinstance(step, Add)]
    for homes.now, step in (("start", description.start), *description.steps):
        if isinstance(step, Add):
            given.pop(0)
            homes.later = {one: [name for name, some in given if one in some] for one in step.tables}
        try:
            steps.append(step.run(homes))
        except ValueError as exc:  # a condition that a column cannot meet
            homes.refuse(said(exc), Text("Correct this step", "Corrigez cette étape"))
    steps.append(_check_rules(homes, description.rules))
    pairs = _pairs(homes, description)
    steps.append(_say_pairs(homes, description, pairs))
    homes.now = "columns"
    homes.need(description.columns)
    kept = [name for name in description.columns or homes.known if name != IDENTIFIER]
    table = pa.table(
        {
            IDENTIFIER: homes.columns[IDENTIFIER],
            WEIGHT_COLUMN: np.full(len(homes), homes.weight),
            **{name: _rounded(homes.columns[name]) for name in kept},
        }
    )
    written = {one.name for one in description.assumptions}  # what a step supposes, with a better range
    supposed = [one for one in homes.assumed.values() if one.name not in written]
    assumptions = (*description.assumptions, *supposed)
    tables = compare(homes, description) if each_line else ()
    return Built(description, table, tuple(steps), assumptions, tuple(pairs), tables)


def _rounded(column: np.ndarray) -> np.ndarray:
    """Return an amount with its first digits only. More would say nothing, and the file would be larger."""
    if column.dtype.kind != "f":
        return column
    size = np.floor(np.log10(np.maximum(np.abs(column), 1e-9)))
    return np.asarray(np.round(column * 10.0 ** (_DIGITS - 1 - size)) / 10.0 ** (_DIGITS - 1 - size))


# --- What must be true of each household ---------------------------------------------------------------


def _check_rules(homes: Households, rules: Sequence[Rule]) -> Step:
    """Refuse the population if too many households break a rule. None is corrected."""
    # A rule true everywhere is about numbers: it is left out where these columns hold words
    numbers = [name for name in homes.known if homes.columns[name].dtype.kind != "U"]
    always = [rule.about(numbers) for rule in ALWAYS]
    figures = []
    for rule in (*filter(None, always), *rules):
        homes.now = f"rules: {in_both(rule.name).en}"
        homes.need(rule.columns)
        broken = rule.broken(homes.columns, len(homes))
        share = 100 * float(broken.mean())
        if share > rule.tolerated:
            raise _broken(rule, homes, broken)
        figures.append(
            Figure(
                Text(
                    f"% of households that break '{in_both(rule.name).en}'",
                    f"% de ménages hors de la règle « {in_both(rule.name).fr} »",
                ),
                round(share, 3),
            )
        )
    reasons = [in_both(rule.why) for rule in rules if rule.why]
    return Step(
        Text("Check each household", "Contrôler chaque ménage"),
        Text(
            " ".join(["No household is corrected.", *(f"Exceptions: {why.en}." for why in reasons)]),
            " ".join(["Aucun ménage n'est corrigé.", *(f"Exceptions : {why.fr}." for why in reasons)]),
        ),
        figures,
    )


def _broken(rule: Rule, homes: Households, broken: np.ndarray) -> PopulationError:
    columns, rows = sorted(rule.columns), np.flatnonzero(broken)[:_EXAMPLES]
    cases = [in_words({name: homes.columns[name][row] for name in columns}) for row in rows]
    shown = [f"{homes.columns[IDENTIFIER][row]} ({case})" for row, case in zip(rows, cases, strict=True)]
    count, size = number(int(broken.sum())), number(len(homes))
    share, name = number(100 * broken.mean(), ".3g"), in_both(rule.name)
    return PopulationError(
        Text(
            f"Some households are not possible: '{name.en}'",
            f"Des ménages ne sont pas possibles : « {name.fr} »",
        ),
        Text(
            f"{count.en} rows of {size.en} ({share.en}%) break this rule, such as households "
            f"{listed(shown).en}",
            f"{count.fr} lignes sur {size.fr} ({share.fr} %) ne respectent pas cette règle, comme les "
            f"ménages {listed(shown).fr}",
        ),
        Text(
            "Correct the step or the table that gives them, or the rule. If such households exist, write in "
            "the rule how many are 'tolerated', in %, and 'why'",
            "Corrigez l'étape ou le tableau qui les donne, ou bien la règle. Si de tels ménages existent, "
            "écrivez dans la règle combien sont tolérés (« tolerated », en %) et pourquoi (« why »)",
        ),
    )


# --- What is known of each pair of columns --------------------------------------------------------------


def _pairs(homes: Households, description: Description) -> list[Pair]:
    """Say how each pair of characteristics is known. A class or a tenth counts as what it is made of.

    So does an amount computed from one given by limits: the income of a household as its living standard.
    """
    sourced = {one.name for one in description.assumptions if one.source}
    made_of = dict(homes.made_of)
    for _, step in description.steps:
        if isinstance(step, Amount):
            made_of |= {step.name: one for one in step.multiply if one in homes.elsewhere}

    def origin(name: str) -> str:
        return origin(made_of[name]) if name in made_of else name

    seen = [{origin(name) for name in names} for names in homes.seen]
    links = {frozenset(map(origin, names)): strength for names, strength in homes.links.items()}
    pairs = []
    for one, other in combinations(homes.given, 2):
        if any({one, other} <= names for names in seen):
            pairs.append(Pair((one, other), "seen"))
        elif strength := links.get(frozenset((one, other))):
            known: Literal["estimated", "assumed"] = "estimated" if strength in sourced else "assumed"
            pairs.append(Pair((one, other), known, homes.number(strength)))
        else:
            pairs.append(Pair((one, other), "apart"))
    return pairs


def _say_pairs(homes: Households, description: Description, pairs: Sequence[Pair]) -> Step:
    """Count the pairs by how they are known. Name those linked by hand, and those not known with the income.

    Results are read by tenth of income: what no source shows with it is where they can be wrong.
    ``Built.pairs`` has all the pairs.
    """
    english, french = [], []
    for pair in pairs:
        if pair.strength is not None:
            both, strength = listed([homes.called(name) for name in pair.columns]), number(pair.strength, "g")
            french_word = {"estimated": "estimée", "assumed": "supposée"}[pair.known]
            english.append(f"{both.en}: strength {strength.en}, {pair.known}.")
            french.append(f"{both.fr} : force {strength.fr}, {french_word}.")
    made_from = {step.name: step.multiply for _, step in description.steps if isinstance(step, Amount)}
    for income in ("income", *made_from.get("income", ())):
        apart = [pair.columns for pair in pairs if pair.known == "apart" and income in pair.columns]
        if income in homes.elsewhere and apart:
            others = listed([homes.called(one if other == income else other) for one, other in apart])
            its = homes.called(income)
            english.append(f"No source shows {its.en} with {others.en}: nothing links them directly.")
            french.append(f"Aucune source ne montre {its.fr} avec {others.fr} : rien ne les lie directement.")
    words = {
        "seen": Text("pairs that a source shows", "paires qu'une source montre"),
        "estimated": Text("pairs estimated", "paires estimées"),
        "assumed": Text("pairs assumed, with a range", "paires supposées, avec une fourchette"),
        "apart": Text("pairs that nothing links directly", "paires que rien ne lie directement"),
    }
    return Step(
        Text("What goes with what", "Ce qui va avec quoi"),
        Text(
            " ".join(english) or "Nothing is linked by hand.",
            " ".join(french) or "Rien n'est lié à la main.",
        ),
        [Figure(label, sum(pair.known == how for pair in pairs)) for how, label in words.items()],
    )
