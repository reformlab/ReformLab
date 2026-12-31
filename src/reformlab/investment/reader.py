# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Reads a decision of households, written as a JSON file.

``examples/solar_panels.json`` is a short example, written as a user would. The one of
``examples/populations/fr-households-2019/decisions/``, at the root of the project, has aid by income class
and barriers.

- ``who`` can decide: a condition on the columns of the population. ``rate``: the share of them who do so
  each year. Without it, all of them.
- ``options``: the choices. The ``share`` who took each one in a year observed sets how much households like
  it, all that is not a cost. One option may leave its share out: it takes the rest.
- An option costs its ``price``, less its ``aid``, plus the bills of the energy burnt afterwards (``energy``,
  what it does not name stays as it is) at the ``prices`` of the decision, for each energy it names, plus its
  ``bill``, any other amount paid or earned each year. A cost left out is part of what the share says, as long
  as no policy changes it.
- An ``aid`` is a number, that the State pays, or a list with each payer: ``{"paid_by": "energy_suppliers",
  "amount": "premium"}`` and ``{"paid_by": "state", "amount": "bonus"}``. Households count the sum, and the
  budget of the State its own part only. With a ``share``, a part of those who take the option receive it.
- ``hurdle``: what else holds some households back, such as a flat where a car is hard to charge. In euros, as
  if the option cost that much more: nobody pays it, and a policy can lower it.
- ``only_if``: the households that can take an option, when some cannot.
- ``sales_if_10_percent_cheaper``: how much more is sold when all options cost 10 % less. Or ``sensitivity``:
  how a cost of 1,000 euros changes the choice, in log-odds.
- ``interest``, ``years`` and ``bill_weight`` turn a bill paid every year into a cost paid on the day of the
  choice. ``aid_weight``: how much one euro of aid counts, for one euro of price.
- ``barriers``: a ``share`` of some households chooses as if it had no ``bills``, or no ``aid``.
- ``classes``: groups made from other columns before the first year. A household is in the first one whose
  condition it meets, and the last one takes all others.
- ``check``: what to know before reading the results, such as what was predicted and what was observed.
  ``by_group``: the same for one group of households.
- ``words``: how each of these classes, a column that the decision fills or a word that it holds, is said to a
  person.
- ``start``: columns that the decision fills, with what they hold before the first year when the population
  does not have them.
- ``ways``: several markets for the same thing, such as new and used cars. A thing is replaced once a year at
  most, by one of them. Each has its own rate, options and sensitivity.
- ``owned``: what the average households of a population own, when its table does not say it.
- ``shown``: the shares of households to follow each year. Without it, those who took each option.

Beside these files, ``order.json`` lists their names: each year, households decide in this order, and a
decision sees what the ones before it changed.

A number is written as it is, or by the name of one of the ``values`` of the file, where it has its unit, its
source and its assumption. Only 0, 1 and conversions of units go without a source. It can also be a
``column`` of the population, and have factors (``times``), what divides it (``of``), what is added to it
(``plus``) or taken from it (``minus``), and a ceiling (``at_most``).

- A value whose unit starts with % is read as a share: write 19.2 for 19.2 %.
- A value that is a share of another one, such as an aid of 30 % of the price, names it in ``percent_of``.
  A policy that gives euros instead writes ``null`` there.
- Ten numbers are for the ten tenths of households, from the lowest incomes. One number for each value of a
  column, or for each class, is written ``{"owner": 1000, "tenant": 0}``, with this column in ``by``.
- An energy is in the unit of its column: ``energy_natural_gas`` in m³ a year, ``energy_heating_fuel``,
  ``energy_transport_fuel`` and ``energy_transport_diesel`` in litres. A price is for one of these units, and
  ``times`` converts it: one m³ of gas gives about 0.01037 MWh, so a price for one MWh is ``times`` that.
  Other columns, such as ``energy_electricity``, have the unit that the prices of the decision use.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from math import isclose, isfinite
from pathlib import Path
from typing import Any

import numpy as np

from reformlab.investment.decision import (
    BARRIERS,
    ONE,
    ROLES,
    ZERO,
    Aid,
    Barrier,
    Condition,
    Decision,
    Number,
    Option,
    Owned,
    ShareByYear,
    Shown,
    State,
    Way,
    check_limits,
    refusal,
    wrong,
)
from reformlab.investment.situations import TENTH
from reformlab.orchestrator.panel import meaning
from reformlab.templates.purchase_aid import PAYERS, STATE
from reformlab.text import Refusal, Text, Written, in_both, listed, number, read_written, said

DECISIONS_FOLDER = "decisions"
EXAMPLES = Path(__file__).parent / "examples"
ORDER = "order"  # name of the file that gives the order of the others
_OF_A_CHANGE = ("value", "by", "percent_of")  # what a policy can say of the value that it changes
_WITHOUT_A_SOURCE = {0, 1, 0.001, 0.01, 0.1, 10, 100, 1000}
_SEE_THE_FORMAT = Text(
    "Correct it: the example of solar panels, solar_panels, shows the format",
    "Corrigez-la : l'exemple des panneaux solaires, solar_panels, montre le format",
)
_LIST = Text("a list, between [ ]", "une liste, entre [ ]")
_OBJECT = Text("an object, between { }", "un objet, entre { }")
_SHAPES = {
    **dict.fromkeys(("values", "variants", "options", "ways", "barriers", "assumptions"), _LIST),
    **dict.fromkeys(("who", "only_if", "start", "sets", "energy", "uses", "set"), _OBJECT),
    **dict.fromkeys(("prices", "classes", "shown", "words", "owned", "states"), _OBJECT),
}


def load_decisions(folder: Path) -> tuple[Decision, ...]:
    """Read the decisions of a population, in their order. None: no folder.

    Raises:
        Refusal: If a file cannot be read, or if ``order.json`` does not name each of them once.
    """
    files = {path.stem: path for path in (folder / DECISIONS_FOLDER).glob("*.json")}
    if not files:
        return ()
    order = _content(files.pop(ORDER)) if ORDER in files else []
    if sorted(order) != sorted(files):
        names, file = listed(sorted(files)), f"{DECISIONS_FOLDER}/{ORDER}.json"
        raise refusal(
            f"{ORDER}.json",
            Text("The order of the decisions is not known", "L'ordre des décisions n'est pas connu"),
            Text(
                f"Write in {file} the list of {names.en}, in the order in which households decide",
                f"Écrivez dans {file} la liste de {names.fr}, dans l'ordre où les ménages décident",
            ),
        )
    return tuple(read_decision(_content(files[name])) for name in order)


def list_examples() -> list[str]:
    """Return the decisions that no population has, but that anyone can use or start from."""
    return sorted(path.stem for path in EXAMPLES.glob("*.json"))


def load_example(name: str) -> dict[str, Any]:
    """Return an example of a decision, as JSON: ``read_decision`` reads it once it is adapted.

    Raises:
        Refusal: If there is no such example.
    """
    if name not in list_examples():
        why = Text("There is no example with this name", "Aucun exemple ne porte ce nom")
        raise refusal(name, why, _choose(list_examples()))
    return dict(_content(EXAMPLES / f"{name}.json"))


def _content(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        why = Text(f"It is not a JSON file: {exc}", f"Ce n'est pas un fichier JSON : {exc}")
        raise refusal(path.name, why, _SEE_THE_FORMAT) from exc


def decisions_taken(
    asked: Sequence[str | Mapping[str, Any]], own: Sequence[Decision]
) -> tuple[Decision, ...]:
    """Return the decisions asked for, in the order in which households take them.

    First those that their population describes (``own``), then the examples, then those that a user wrote.

    Args:
        asked: The id of a decision of the population or of an example, or a decision as JSON.

    Raises:
        Refusal: If one cannot be read, or if no decision has this id.
    """
    names = {one for one in asked if isinstance(one, str)}
    known = {decision.id: decision for decision in own}
    examples = [name for name in list_examples() if name not in known]
    for name in sorted(names - {*known, *examples}):
        why = Text("This population does not have it", "Cette population ne l'a pas")
        others = listed([*known, *examples])
        raise refusal(
            name,
            why,
            Text(
                f"Choose among {others.en}, or a population that describes it",
                f"Choisissez parmi {others.fr}, ou une population qui la décrit",
            ),
        )
    return (
        *(decision for name, decision in known.items() if name in names),
        *(read_decision(load_example(name)) for name in examples if name in names),
        *(read_decision(one) for one in asked if not isinstance(one, str)),
    )


def read_decision(data: Mapping[str, Any]) -> Decision:
    """Read a decision written as JSON, and try each of its variants.

    Raises:
        Refusal: If something is missing, unknown or impossible. It says what to correct.
    """
    decision = _read(data)
    _check_ranges(decision)
    for variant in decision.variants:
        with_variant(decision, variant)
    return decision


def _read(data: Mapping[str, Any]) -> Decision:
    reader = _Reader(data)

    def problem(why: Text, fix: Text | None = None) -> Refusal:
        """Name the decision, and the place in the file."""
        return refusal(reader.name, why, fix or _SEE_THE_FORMAT, ".".join(map(str, reader.place)))

    try:
        return reader.decision()
    except KeyError as exc:
        raise problem(Text(f"It does not say {exc}", f"Il manque « {exc.args[0]} »")) from exc
    except ValueError as exc:
        raise problem(said(exc), *exc.args[1:]) from exc
    except (TypeError, AttributeError, IndexError) as exc:
        why = Text("A part does not have the form expected", "Une partie n'a pas la forme prévue")
        # A text in one language has its own words, not those of Python
        raise problem(exc.args[0] if isinstance(exc.args[0], Text) else why) from exc


def _check_ranges(decision: Decision) -> None:
    """Refuse a lowest value above the value itself, or a highest one below: ``_low`` and ``_high``."""
    ends = {variant.get("name"): variant["set"] for variant in decision.variants}
    for i, entry in enumerate(decision.values):
        name, value, label = entry["name"], entry["value"], entry["label"]
        low, high = (ends.get(f"{name}_{end}", {}).get(name) for end in ("low", "high"))
        if isinstance(value, dict | list):
            continue  # one number for each group, and so for its range
        if isinstance(low, int | float) and low > value:
            why = Text(
                f"The lowest value of '{label.en}', {number(low, 'g').en}, is above {number(value, 'g').en}",
                f"La valeur la plus basse de « {label.fr} », {number(low, 'g').fr}, dépasse "
                f"{number(value, 'g').fr}",
            )
        elif isinstance(high, int | float) and high < value:
            why = Text(
                f"The highest value of '{label.en}', {number(high, 'g').en}, is below "
                f"{number(value, 'g').en}",
                f"La valeur la plus haute de « {label.fr} », {number(high, 'g').fr}, est inférieure à "
                f"{number(value, 'g').fr}",
            )
        else:
            continue
        fix = Text("Correct its range, or the value", "Corrigez sa fourchette, ou la valeur")
        raise refusal(decision.name, why, fix, f"values.{i}")


def with_variant(decision: Decision, variant: Mapping[str, Any]) -> Decision:
    """Return the same decision with the values of one variant. A refusal then names the variant too."""
    name = in_both(decision.name)
    if label := variant.get("label"):
        name = Text(f"{name.en}, {label.en}", f"{name.fr}, {label.fr}")
    return _with_values(decision, {key: {"value": new} for key, new in variant["set"].items()}, name)


def with_policy(decision: Decision, changes: Mapping[str, Any]) -> Decision:
    """Return the same decision once a policy changes some of its values.

    A change is the new number or numbers, or an object that holds them in ``value`` and says ``by`` which
    column they go, or ``percent_of`` which other value they are.

    Raises:
        Refusal: If one is not a cost or a barrier: the others are read before any policy. If one is a share
            of the price today, and the change does not say whether it is a share too, or euros.
    """
    possible = [entry["name"] for entry in decision.changeable]
    if others := sorted(changes.keys() - possible):
        names, choice = listed(others), listed(possible)
        raise refusal(
            decision.name,
            Text(f"A policy cannot change {names.en}", f"Une politique ne peut pas changer {names.fr}"),
            Text(
                f"Change a cost or a barrier among its values: {choice.en or 'it has none yet'}",
                f"Changez un coût ou un frein parmi ses valeurs : {choice.fr or 'elle n’en a pas encore'}",
            ),
        )
    changed = {}
    for key, new in changes.items():
        changed[key] = new if isinstance(new, Mapping) and "value" in new else {"value": new}
        if unknown := sorted(changed[key].keys() - set(_OF_A_CHANGE)):
            why = Text(
                f"The change of '{key}' has a '{unknown[0]}'",
                f"Le changement de « {key} » a un « {unknown[0]} »",
            )
            raise refusal(decision.name, why, _choose(_OF_A_CHANGE))
        whole = next(entry for entry in decision.changeable if entry["name"] == key).get("percent_of")
        if whole and "percent_of" not in changed[key]:
            in_percent = f'{{"value": …, "percent_of": "{whole}"}}'
            in_euros = '{"value": …, "percent_of": null}'
            raise refusal(
                decision.name,
                Text(
                    f"'{key}' is a share of '{whole}' today: its new value can be in % or in euros",
                    f"« {key} » est aujourd'hui une part de « {whole} » : sa nouvelle valeur peut être en % "
                    "ou en euros",
                ),
                Text(
                    f"Write {in_percent} for a share in %, or {in_euros} for euros",
                    f"Écrivez {in_percent} pour une part en %, ou {in_euros} pour des euros",
                ),
            )
    return _with_values(decision, changed, decision.name)


def _with_values(decision: Decision, changed: Mapping[str, Mapping[str, Any]], name: Written) -> Decision:
    values = [{**entry, **changed.get(entry["name"], {})} for entry in decision.written["values"]]
    both = in_both(name)
    return _read(
        {**decision.written, "id": decision.id, "values": values, "name": {"en": both.en, "fr": both.fr}}
    )


def check_together(decisions: Sequence[Decision], changed: Collection[str], columns: Iterable[str]) -> None:
    """Refuse decisions that do not go together, or with a population that has these ``columns``.

    Args:
        changed: The decisions that policies change.

    Raises:
        Refusal: If a name is used twice, if a policy changes a decision that is not there, or if a decision
            reads a column, or gives a thing, that nobody knows.
    """
    ids = [decision.id for decision in decisions]
    for twice in _twice(ids) + _twice([share for decision in decisions for share in decision.shown]):
        why = Text("Its name is used twice", "Son nom est utilisé deux fois")
        raise refusal(twice, why, Text("Give each one its own 'id'", "Donnez à chacun son propre « id »"))
    for absent in sorted(set(changed) - set(ids)):
        why = Text(
            "A policy changes it, but it is not there", "Une politique la change, mais elle est absente"
        )
        fix = Text("Turn on these decisions, or give this one", "Activez ces décisions, ou donnez celle-ci")
        raise refusal(absent, why, _choose(ids) if ids else fix)

    known, before = set(columns), set(columns)  # before: what is known when classes are made
    states = {decision.owned.column: decision.owned.states for decision in decisions if decision.owned}
    for i, decision in enumerate(decisions):
        before |= {*decision.start, *decision.classes}
        known |= decision.fills
        if missing := sorted((decision.columns - known) | (decision.for_classes - before)):
            raise _no_column(decision, missing, decisions[i + 1 :])
        for column, thing in (item for option in decision.options for item in option.sets.items()):
            if thing not in states.get(column, {thing}):
                why = Text(f"'{column}' cannot be '{thing}'", f"« {column} » ne peut pas valoir « {thing} »")
                raise refusal(decision.name, why, _choose(list(states[column])))


def _with_its_meaning(column: str) -> Text:
    known = meaning(column)
    return Text(f"{column} ({known.en})", f"{column} ({known.fr})") if known else Text.same(column)


def _choose(names: Sequence[str]) -> Text:
    return Text(f"Choose among {listed(names).en}", f"Choisissez parmi {listed(names).fr}")


def _twice(names: Iterable[str]) -> list[str]:
    return [name for name, count in Counter(names).items() if count > 1]


def _no_column(decision: Decision, missing: list[str], after: Sequence[Decision]) -> Exception:
    """Say that a decision reads columns which are nowhere, or which only a later decision fills."""
    named = {name: meaning(name) for name in missing}
    columns = listed(
        [Text(f"{k} ({m.en})", f"{k} ({m.fr})") if m else Text.same(k) for k, m in named.items()]
    )
    for later in (in_both(other.name) for other in after if other.fills & set(missing)):
        return refusal(
            decision.name,
            Text(
                f"It reads {columns.en}, which '{later.en}' fills after it",
                f"Elle lit {columns.fr}, que « {later.fr} » remplit après elle",
            ),
            Text(f"Put '{later.en}' before it", f"Placez « {later.fr} » avant elle"),
        )
    return refusal(
        decision.name,
        Text(f"The population has no {columns.en}", f"La population n'a pas de colonne {columns.fr}"),
        Text(
            "Choose a population that has it, or say in 'start' what every household has at first",
            "Choisissez une population qui l'a, ou dites dans « start » ce que chaque ménage a au début",
        ),
    )


class _Reader:
    """Reads one decision, looks up the documented values that it names, and notes the columns it needs."""

    REACTION = ("sales_if_10_percent_cheaper", "sensitivity")
    NUMBERS = ("rate", *REACTION, "interest", "years", "bill_weight", "aid_weight")
    WAY = ("id", "name", "group", "observed_in", "options", *NUMBERS)
    COSTS = ("price", "hurdle", "aid", "bill")
    OPTION = ("id", "name", "share", "by_year", *COSTS, "energy", "uses", "sets", "only_if")
    OWN = (
        *("ways", "who", "prices", "barriers", "classes", "start", "first_year", "owned", "shown"),
        *("values", "variants", "assumptions", "check", "by_group", "words"),
    )

    def __init__(self, data: Mapping[str, Any]) -> None:
        self.name: Written = ""
        self.data = data
        self.place: list[str | int] = []  # of what is being read, such as options, 1, price
        self.values: dict[str, dict[str, Any]] = {}
        self.used: set[str] = set()
        self.columns: set[str] = set()

    @contextmanager
    def _at(self, *place: str | int) -> Iterator[None]:
        """Say where the reader is. An error leaves it there."""
        self.place += place
        yield
        del self.place[-len(place) :]

    def decision(self) -> Decision:
        self.name = self._name(self.data)
        data = self._known(self.data, (*self.WAY, *self.OWN))
        for i, entry in enumerate(data.get("values", ())):
            with self._at("values", i):
                _of_shape(_OBJECT, entry)
                self.values[entry["name"]] = self._documented(entry, "label", "unit", "source")
                _one_of("role", entry["role"], ROLES)
        _once("values", [entry["name"] for entry in data.get("values", ())])
        variants = tuple(self._each_of(self._variant, data, "variants")) if "variants" in data else ()
        owned = self._owned(data["owned"]) if "owned" in data else None
        only_way = {key: data[key] for key in self.WAY if key in data}
        ways = tuple(self._each_of(self._way, data, "ways") if "ways" in data else [self._way(only_way)])
        _once("ways", [way.id for way in ways])
        start = data.get("start", {})
        read = Decision(
            id=self._id(data),
            name=self.name,
            ways=ways,
            who=self._if_given(self._condition, data, "who") or Condition({}),
            prices=self._each(self._number, data.get("prices", {})),
            barriers=tuple(self._barrier(barrier) for barrier in data.get("barriers", ())),
            classes={},
            start={key: value if isinstance(value, str) else float(value) for key, value in start.items()},
            first_year=self._if_given(self._year, data, "first_year"),
            owned=owned,
            shown=self._each(self._shown, data["shown"]) if "shown" in data else self._taken(ways),
            values=tuple(self.values.values()),
            variants=variants,
            assumptions=tuple(in_both(read_written(text)) for text in data.get("assumptions", ())),
            check=in_both(read_written(data["check"])) if "check" in data else None,
            by_group=in_both(read_written(data["by_group"])) if "by_group" in data else None,
            words={key: in_both(read_written(word)) for key, word in data.get("words", {}).items()},
            columns=frozenset(self.columns),
            for_classes=frozenset(),
            fills=frozenset({*start, *data.get("classes", ()), *({owned.column} if owned else ())}),
            written=self._completed(),
        )
        self.columns = set()
        read = replace(read, classes=self._each(self._classes, data.get("classes", {})))
        read = replace(read, for_classes=frozenset(self.columns))
        self._check_costs(read)
        for name in sorted(self.values.keys() - self.used):
            raise wrong(f"Nothing uses the value '{name}'", f"Rien n'utilise la valeur « {name} »")
        return read

    def _completed(self) -> dict[str, Any]:
        """Return what was written, with what the format can go without: the ids, and the list of values."""
        written = {"id": self._id(self.data), "values": [], **self.data}
        if "options" in written:
            written["options"] = [{"id": self._id(option), **option} for option in written["options"]]
        return written

    def _check_costs(self, decision: Decision) -> None:
        """Refuse an energy without a price, which would be free, and a choice that no cost can change."""
        energies = listed(sorted(decision.energies))
        if decision.prices and decision.prices.keys() != decision.energies:
            raise wrong(
                f"The options change {energies.en}: give the price of each one and no other",
                f"Les options changent {energies.fr} : donnez le prix de chacune, et aucun autre",
            )
        for energy in (energy for energy in decision.energies if isinstance(decision.start.get(energy), str)):
            raise wrong(f"'{energy}' must start with a number", f"« {energy} » doit commencer par un nombre")
        costs = [
            cost
            for option in decision.options
            for cost in (
                *(option.price, option.hurdle, option.bill),
                *(aid.amount for aid in option.aid.values()),
            )
        ]
        if not decision.energies and all(cost == ZERO for cost in costs):
            raise wrong(
                "No option has a price, an aid, a bill or an energy: no policy can change this choice",
                "Aucune option n'a de prix, d'aide, de facture ou d'énergie : aucune politique ne peut "
                "changer ce choix",
            )

    def _way(self, data: Mapping[str, Any]) -> Way:
        self._known(data, self.WAY)
        if len(data.keys() & set(self.REACTION)) != 1:
            one, other = self.REACTION
            raise wrong(
                f"It must say how a cost changes the choice: either {one} or {other}",
                f"Elle doit dire comment un coût change le choix : soit {one}, soit {other}",
            )
        for i, option in enumerate(data["options"]):
            with self._at("options", i):
                _of_shape(_OBJECT, option)
        by_the_year = [option for option in data["options"] if option.keys() & {"bill", "energy", "uses"}]
        if by_the_year and not {"interest", "years"} <= data.keys():
            raise wrong(
                "Some options change the bills of each year: say with 'years' and 'interest' how they count "
                "on the day of the choice",
                "Des options changent les factures de chaque année : dites avec « years » et « interest » "
                "comment elles comptent le jour du choix",
            )
        group = data.get("group", "")
        self.columns.update({group} - {""})
        options = tuple(self._each_of(self._option, data, "options"))
        _once("options", [option.id for option in options])
        self._check_options(data["options"], options)
        return Way(
            id=self._id(data),
            name=self._name(data),
            options=options,
            group=group,
            observed_in=self._if_given(self._year, data, "observed_in"),
            **{key: given for key in self.NUMBERS if (given := self._if_given(self._within(key), data, key))},
        )

    def _check_options(self, written: Sequence[Mapping[str, Any]], options: Sequence[Option]) -> None:
        """Refuse two options with one name, and shares of more than everybody.

        Shares that depend on the population in other ways are checked with it.
        """
        names = [in_both(option.name) for option in options]
        for i, name in enumerate(names):
            if any(name.en == other.en or name.fr == other.fr for other in names[:i]):
                self.place += ["options", i, "name"]
                raise wrong(
                    f"Two options are called '{name.en}'",
                    f"Deux options s'appellent « {name.fr} »",
                    Text("Give each one its own name", "Donnez à chacune son propre nom"),
                )
        given = [option["share"] for option in written if "share" in option]
        shares = [option.share for option in options if option.share]
        groups = [share.value for share in shares if isinstance(share.value, Mapping)]
        if any(not isinstance(name, str) for name in given) or len({share.by for share in shares} - {""}) > 1:
            return
        for group in groups[0] if groups else [""]:
            values = (one.value for one in shares)
            total = sum(one.get(group, 0) if isinstance(one, Mapping) else one or 0 for one in values)
            everyone = len(given) == len(options)
            if isclose(total, 1, abs_tol=1e-6) or (total < 1 and not everyone):
                continue
            adds_up = number(total * 100, "g")
            expected = Text("100%", "100 %") if everyone else Text("100% at most", "100 % au plus")
            self.place = self._place_of(given[-1])
            raise wrong(
                f"The shares of its options add up to {adds_up.en}%, and must add up to {expected.en}",
                f"Les parts de ses options font {adds_up.fr} % en tout, et doivent faire {expected.fr}",
                Text("Correct one of them", "Corrigez l'une d'elles"),
            )

    def _option(self, data: Mapping[str, Any]) -> Option:
        self._known(data, self.OPTION)
        sets = self._each(self._word, data.get("sets", {}))
        energy = self._each(self._number, data.get("energy", {}))
        uses = self._each(self._number, data["uses"]) if "uses" in data else None
        self.columns.update(sets, energy, uses or ())
        return Option(
            id=self._id(data),
            name=self._name(data),
            share=self._if_given(self._within("share"), data, "share"),
            by_year=self._if_given(self._by_year, data, "by_year"),
            energy=energy,
            uses=uses,
            sets=sets,
            only_if=self._if_given(self._condition, data, "only_if") or Condition({}),
            price=self._if_given(self._within("price"), data, "price") or ZERO,
            hurdle=self._if_given(self._number, data, "hurdle") or ZERO,
            aid=self._if_given(self._aid, data, "aid") or {},
            bill=self._if_given(self._number, data, "bill") or ZERO,
        )

    def _aid(self, data: Any) -> dict[str, Aid]:
        """Read an aid: a number, or what each payer gives."""
        parts = data if isinstance(data, list) else [{"paid_by": STATE, "amount": data}]
        for part in parts:
            _one_of("paid_by", self._known(part, ("paid_by", "amount", "share"))["paid_by"], PAYERS)
        _once("aid", [part["paid_by"] for part in parts])
        shares = [self._if_given(self._within("share"), part, "share") or ONE for part in parts]
        return {
            part["paid_by"]: Aid(self._within("aid")(part["amount"]), share)
            for part, share in zip(parts, shares, strict=True)
        }

    def _barrier(self, data: Mapping[str, Any]) -> Barrier:
        self._known(data, ("name", "who", "share", "ignores"))
        _one_of("ignores", data["ignores"], BARRIERS)
        who = self._condition(data.get("who", {}))
        return Barrier(self._name(data), who, self._within("share")(data["share"]), data["ignores"])

    def _classes(self, data: Sequence[Mapping[str, Any]]) -> tuple[tuple[str, Condition], ...]:
        """Read the classes that a column holds. The last one takes everybody else."""
        rules = [self._known(rule, ("name", "who")) for rule in data]
        if any(("who" in rule) != (rule is not rules[-1]) for rule in rules):
            raise wrong(
                "Each class has a 'who', except the last one, which takes all others",
                "Chaque classe a un « who », sauf la dernière, qui prend tous les autres",
            )
        return tuple((self._word(rule["name"]), self._condition(rule.get("who", {}))) for rule in rules)

    def _shown(self, data: Mapping[str, Any]) -> Shown:
        self._known(data, ("name", "who"))
        return Shown(read_written(data["name"]), self._condition(data["who"]))

    def _taken(self, ways: Sequence[Way]) -> dict[str, Shown]:
        """Return the shares to follow by default: those who own what each option gives, "yes" for some."""
        taken = {}
        for option in (option for way in ways for option in way.options if option.sets):
            decision, thing = in_both(self.name), in_both(option.name)
            name = Text(f"{decision.en}: {thing.en}", f"{decision.fr} : {thing.fr}")
            owners = Condition({column: (thing,) for column, thing in option.sets.items()})
            taken[f"{self._id(self.data)}_{option.id}"] = Shown(name, owners)
        return taken

    def _owned(self, data: Mapping[str, Any]) -> Owned:
        self._known(data, ("column", "count", "states"))
        states = self._each(self._state, data["states"])
        owned = Owned(data["column"], states, self._number(data.get("count", 1)))
        self.columns.update(owned.energies)
        return owned

    def _state(self, data: Mapping[str, Any]) -> State:
        self._known(data, ("share", "in_the_data", "by_year", "burns"))
        return State(
            share=self._if_given(self._number, data, "share"),
            in_the_data=self._if_given(self._number, data, "in_the_data"),
            by_year=self._if_given(self._by_year, data, "by_year"),
            burns=tuple(data.get("burns", ())),
        )

    def _within(self, key: str) -> Callable[[Any], Number]:
        """Return what reads a number that has limits. The population checks those computed from others."""

        def read(data: Any) -> Number:
            found = self._number(data)
            if not isinstance(data, Mapping):
                values = found.value.values() if isinstance(found.value, Mapping) else [found.value]
                reading, label = self.place, key
                if data in self.values:
                    self.place, label = self._place_of(data), self.values[data]["label"]
                check_limits(label, key, np.array([*values], dtype=float))
                self.place = reading
            return found

        return read

    def _place_of(self, name: str) -> list[str | int]:
        return ["values", [*self.values].index(name), "value"]

    def _number(self, data: Any) -> Number:
        """Read a number: as it is, by the name of a value or of a column, or computed from others."""
        if isinstance(data, (int, float)) and not isinstance(data, bool):
            if data not in _WITHOUT_A_SOURCE:
                raise wrong(
                    f"{data} has no source: put it in 'values' with its unit and its source, and write its "
                    "name here",
                    f"{data} n'a pas de source : mettez-le dans « values » avec son unité et sa source, et "
                    "écrivez son nom ici",
                )
            return Number(float(data))
        if isinstance(data, str):
            data = {"value": data}
        self._known(data, ("value", "year", "column", "times", "of", "plus", "minus", "at_most"))
        value, by, column, times = None, "", data.get("column", ""), _several(data, "times")
        if not column:
            value = self._value(data["value"])
            if isinstance(value, dict) and "year" in data:
                value = value[str(data["year"])]
            elif isinstance(value, dict):
                entry = self.values[data["value"]]
                by = TENTH if isinstance(entry["value"], list) else self._word(entry["by"])
            times = [*times, *self._whole(data["value"])]
        self.columns.update({by, column} - {""})

        return Number(
            value,
            by,
            column,
            times=tuple(map(self._number, times)),
            of=self._if_given(self._number, data, "of"),
            plus=tuple(map(self._number, _several(data, "plus"))),
            minus=tuple(map(self._number, _several(data, "minus"))),
            at_most=self._if_given(self._number, data, "at_most"),
        )

    def _whole(self, name: str) -> list[str]:
        """Return the name of the value that this one is a share of, if it is one."""
        whole = self.values[name].get("percent_of")
        if not whole:
            return []
        _one_of("percent_of", whole, self.values)
        if self.values[whole].get("percent_of"):
            raise wrong(
                f"'{whole}' is itself a share of another value", f"« {whole} » est déjà une part d'une autre"
            )
        return [whole]

    def _value(self, name: str) -> float | dict[str, float]:
        """Look up a documented value. A list has one number for each tenth of households."""
        _one_of("value", name, self.values)
        self.used.add(name)
        reading, self.place = self.place, self._place_of(name)
        entry = self.values[name]
        # A policy that turns a share of the price into euros says ``percent_of: null``: the unit stays in %
        in_percent = entry["percent_of"] if "percent_of" in entry else entry["unit"].en.startswith("%")
        value, unit = entry["value"], 100 if in_percent else 1
        if isinstance(value, list):
            value = {str(tenth): amount for tenth, amount in enumerate(value, start=1)}
            if len(value) != 10:
                raise wrong(
                    f"'{name}' has {len(value)} numbers, and there are ten tenths of households",
                    f"« {name} » a {len(value)} nombres, et il y a dix dixièmes de ménages",
                )
        for given in value.values() if isinstance(value, dict) else [value]:
            if isinstance(given, bool) or not isinstance(given, (int, float)) or not isfinite(given):
                raise wrong(
                    f"'{name}' holds {given!r}, which is not a number",
                    f"« {name} » contient {given!r}, qui n'est pas un nombre",
                )
        self.place = reading
        if isinstance(value, dict):
            return {key: float(amount) / unit for key, amount in value.items()}
        return float(value) / unit

    def _by_year(self, data: Mapping[str, Any]) -> ShareByYear:
        self._known(data, ("value", "then"))
        observed, name = self._value(data["value"]), data["value"]
        if not isinstance(observed, dict):
            raise wrong(
                f"'{name}' must give a share for each year", f"« {name} » doit donner une part par année"
            )
        then = self._known(data["then"], ("change", "share", "in", "as_owned"))
        last = max(int(year) for year in observed)
        until = self._if_given(self._year, then, "in")
        possible = (["change"], ["in", "share"], ["as_owned"])
        if sorted(then) not in possible or then.get("as_owned", 1) != 1 or (until and until <= last):
            raise wrong(
                f"After {last}, '{name}' needs one of: 'change', 'as_owned', or 'share' with a later year "
                "'in'",
                f"Après {last}, « {name} » demande l'un de : « change », « as_owned », ou « share » avec une "
                "année suivante « in »",
            )
        change, target = (self._if_given(self._number, then, key) for key in ("change", "share"))
        for given in (change, target):
            if given and not isinstance(given.value, float):
                raise wrong("'then' is one number for all", "« then » est un nombre, le même pour tous")
        if change and change.value <= -1:  # type: ignore[operator]
            raise wrong("'change' must be above -100 %", "« change » doit dépasser -100 %")
        return ShareByYear(
            {int(year): share for year, share in observed.items()},
            change=change.value if change else None,  # type: ignore[arg-type]
            target=target.value if target else None,  # type: ignore[arg-type]
            target_year=until or 0,
            as_owned=then.get("as_owned", False),
        )

    def _condition(self, data: Mapping[str, Any]) -> Condition:
        self.columns.update(data)
        accepted: dict[str, tuple[str | float, ...] | Number] = {}
        for column, given in data.items():
            if isinstance(given, Mapping):
                accepted[column] = self._number(self._known(given, ("at_most",))["at_most"])
            elif isinstance(given, list) and all(isinstance(value, (str, int, float)) for value in given):
                accepted[column] = tuple(given)
            else:
                raise wrong(
                    f"'{column}' needs the list of the values accepted: [{given!r}]",
                    f"« {column} » demande la liste des valeurs acceptées : [{given!r}]",
                )
        return Condition(accepted)

    def _documented(self, entry: Mapping[str, Any], *texts: str) -> dict[str, Any]:
        """Read the texts of a value or of a variant. None goes without a source."""
        if "assumption" in entry:
            texts = (*texts, "assumption")
        for key in texts:
            if not str(entry.get(key, "")).strip():
                name = entry.get("name", "?")
                raise wrong(f"'{name}' has no '{key}'", f"« {name} » n'a pas de « {key} »")
        return {**entry, **{key: in_both(read_written(entry[key], key)) for key in texts}}

    def _variant(self, entry: Mapping[str, Any]) -> dict[str, Any]:
        _of_shape(_OBJECT, entry)
        _of_shape(_OBJECT, entry["set"], "set")
        for name in {**entry["set"]}:
            _one_of("set", name, self.values)
        return self._documented(entry, "label", "source")

    def _known(self, data: Mapping[str, Any], keys: Collection[str]) -> Mapping[str, Any]:
        """Refuse a word that the format does not have: it would be ignored without a warning."""
        _of_shape(_OBJECT, data)
        for word in data:
            if word in _SHAPES:
                _of_shape(_SHAPES[word], data[word], word)
            if word not in keys:
                raise wrong(
                    f"The format has no '{word}' here, only {listed(list(keys)).en}",
                    f"Le format n'a pas de « {word} » ici, seulement {listed(list(keys)).fr}",
                )
        return data

    @staticmethod
    def _each[T](read: Callable[[Any], T], data: Mapping[str, Any]) -> dict[str, T]:
        return {name: read(given) for name, given in data.items()}

    def _each_of[T](self, read: Callable[[Any], T], data: Mapping[str, Any], key: str) -> list[T]:
        found = []
        for i, given in enumerate(data[key]):
            with self._at(key, i):
                found.append(read(given))
        return found

    def _if_given[T](self, read: Callable[[Any], T], data: Mapping[str, Any], key: str) -> T | None:
        if key not in data:
            return None
        with self._at(key):
            return read(data[key])

    @staticmethod
    def _word(data: Any) -> str:
        if not isinstance(data, str) or not data:
            raise wrong(f"{data!r} is not a word", f"{data!r} n'est pas un mot")
        return data

    @staticmethod
    def _year(data: Any) -> int:
        if type(data) is not int:
            raise wrong(f"{data!r} is not a year", f"{data!r} n'est pas une année")
        return data

    def _name(self, data: Mapping[str, Any]) -> Written:
        given = data["name"]
        with self._at("name"):
            words = given.values() if isinstance(given, Mapping) else [given]
            if not any(str(word).strip() for word in words):
                raise wrong("The name is empty", "Le nom est vide", Text("Give it one", "Donnez-en un"))
            return read_written(given, "name")

    @staticmethod
    def _id(data: Mapping[str, Any]) -> str:
        """Return the short name that the rest of the file uses: the name itself if none is given."""
        return str(data.get("id") or read_written(data["name"]))


def _several(data: Mapping[str, Any], key: str) -> list[Any]:
    """Return what is written under a key, one or a list, as a list."""
    given = data.get(key, [])
    return given if isinstance(given, list) else [given]


def _of_shape(shape: Text, given: Any, word: str = "") -> None:
    """Refuse a list where an object is expected, or the reverse. ``word``: what holds it."""
    if not isinstance(given, list if shape is _LIST else Mapping):
        called = Text(f"'{word}'", f"« {word} »") if word else Text("What is here", "Ce qui est écrit ici")
        raise wrong(f"{called.en} must be {shape.en}", f"{called.fr} doit être {shape.fr}")


def _once(word: str, names: Iterable[str]) -> None:
    for name in _twice(names):
        raise wrong(f"'{name}' is twice in '{word}'", f"« {name} » est deux fois dans « {word} »")


def _one_of(word: str, given: Any, possible: Collection[str]) -> None:
    if given not in possible:
        names = listed(list(possible))
        raise wrong(
            f"'{word}' is {given!r}: choose among {names.en}",
            f"« {word} » vaut {given!r} : choisissez parmi {names.fr}",
        )
