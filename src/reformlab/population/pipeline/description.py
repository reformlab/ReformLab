# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Read the description of a population, and refuse what is missing, unknown or without a source."""

from __future__ import annotations

import math
from collections.abc import Callable, Collection, Mapping
from dataclasses import MISSING, dataclass, field, fields
from datetime import date
from pathlib import Path
from typing import Any, TypeVar, get_args

import yaml

from reformlab.population.pipeline.add import Add, Link
from reformlab.population.pipeline.compare import Check
from reformlab.population.pipeline.conditions import Condition, Rule
from reformlab.population.pipeline.fitting import Shape
from reformlab.population.pipeline.steps import Amount, Band, Match, Mix, Rank, Start, Word
from reformlab.population.synthesis import Assumption, Source
from reformlab.population.table import COLUMNS, PopulationError
from reformlab.text import Text, Written, in_both, listed, number, read_written, said

WORDS: dict[str, type[Any]] = {
    "add": Add,
    "match": Match,
    "amount": Amount,
    "rank": Rank,
    "band": Band,
    "mix": Mix,
    "check": Check,
}
_TEXTS = ("label", "unit", "range", "source", "assumption", "why", "description")
_NAMES = ("name", "title", "published", "downloaded", "licence")
_Made = TypeVar("_Made")


def _all(kind: type) -> Callable[[Any], bool]:
    return lambda value: isinstance(value, list) and all(type(one) is kind for one in value)


# What each kind of word holds, by its type in the classes of the steps
_HELD: dict[str, tuple[Callable[[Any], bool], Text]] = {
    "int": (
        lambda value: type(value) is int and value > 0,
        Text("a whole number above 0", "un nombre entier au-dessus de 0"),
    ),
    "str": (lambda value: isinstance(value, str), Text("one name", "un seul nom")),
    "tuple[str, ...]": (
        _all(str),
        Text("a list of names, between [ and ]", "une liste de noms, entre [ et ]"),
    ),
    "tuple[int, ...]": (
        _all(int),
        Text("a list of whole numbers, between [ and ]", "une liste de nombres entiers, entre [ et ]"),
    ),
    "list": (
        lambda value: isinstance(value, list) and all(isinstance(one, dict) for one in value),
        Text(
            "a list, one line starting with - for each", "une liste, une ligne commençant par - pour chacun"
        ),
    ),
    "Condition": (
        lambda value: isinstance(value, dict),
        Text("columns with their values, between { and }", "des colonnes avec leurs valeurs, entre { et }"),
    ),
    "Mapping": (
        lambda value: isinstance(value, dict),
        Text(
            "names with what they hold, between { and }", "des noms avec ce qu'ils contiennent, entre { et }"
        ),
    ),
    "Shape": (lambda value: value in get_args(Shape), Text("even, or logistic", "even, ou logistic")),
}


@dataclass(frozen=True)
class Description:
    """A population to make. The package says what each part is for."""

    id: str
    title: Written
    description: Written
    years: tuple[int, ...]
    sources: tuple[Source, ...]
    start: Start
    steps: tuple[tuple[str, Word], ...]  # each step with its first words, such as "add tenure"
    folder: Path
    assumptions: tuple[Assumption, ...] = ()
    rules: tuple[Rule, ...] = ()
    names: Mapping[str, Text] = field(default_factory=dict)
    values: Mapping[str, Mapping[str, Text]] = field(default_factory=dict)
    warnings: tuple[Text, ...] = ()
    columns: tuple[str, ...] = ()
    named: Mapping[str, Text] = field(default_factory=dict)  # the names that the file gives, among all
    ends: Mapping[str, tuple[float, float]] = field(default_factory=dict)  # of ranges given as two numbers

    def number(self, name: str, value: float | None = None) -> float:
        """Return the number of an assumption, or another value for it. One in % is read as a share."""
        one = next(one for one in self.assumptions if one.name == name)
        return float(one.value if value is None else value) / (
            100 if one.unit and one.unit.en.startswith("%") else 1
        )


def read_description(path: Path) -> Description:
    """Read a description.

    Raises:
        PopulationError: If something is missing, unknown or without a source. It says what to correct.
    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise TypeError(
                Text("it has no 'id:', 'start:' and 'steps:'", "il n'a pas id:, start: et steps:")
            )
        return _read(data, path)
    except PopulationError:
        raise
    except (OSError, yaml.YAMLError, ValueError, TypeError, AttributeError) as exc:
        why = said(exc)
        raise _refusal(
            path.name,
            Text(f"{why.en[:1].upper()}{why.en[1:]}", f"{why.fr[:1].upper()}{why.fr[1:]}"),
            Text(
                "Correct the file. The page 'Make a population' of the documentation shows the format",
                "Corrigez le fichier. La page « Make a population » de la documentation montre le format",
            ),
        ) from exc


def _read(data: dict[str, Any], path: Path) -> Description:
    for kind, names in {
        "list": ("sources", "assumptions", "steps", "rules"),
        "Mapping": ("names", "values"),
    }.items():
        for name in names:
            _held(name, data.get(name), kind, path, "")
    made_from: dict[str, str] = {}  # each table with its source
    sources = []
    for entry in data.get("sources", ()):
        made_from |= dict.fromkeys(entry.get("tables", ()), entry.get("id", ""))
        about = {key: value for key, value in entry.items() if key != "tables"}
        sources.append(_made(Source, about, path, "sources"))
    steps = [_step(step, path) for step in data.get("steps", ())]
    start = _made(Start, data.get("start", {}), path, "start")
    for table in _files(start, [step for _, step in steps]):
        if Path(table).name != table or "\\" in table:
            raise _refusal(
                path.name,
                Text(f"'{table}' is the path of a file", f"« {table} » est le chemin d'un fichier"),
                Text(
                    "Put the file next to the description, and write its name alone",
                    "Mettez le fichier à côté de la description, et écrivez seulement son nom",
                ),
            )
        if table not in made_from:
            raise _refusal(
                path.name,
                Text(f"No source gives {table}", f"Aucune source ne donne {table}"),
                Text(
                    f"Write {table} under 'tables' of the source that it comes from, in 'sources'",
                    f"Écrivez {table} dans « tables », sous la source dont il vient, dans « sources »",
                ),
            )
    usual = {column.name: column.label for column in COLUMNS}
    named = {name: _words(words, name) for name, words in data.get("names", {}).items()}
    ready = {
        "folder": path.parent,
        "sources": tuple(sources),
        "start": start,
        "steps": tuple(steps),
        "assumptions": tuple(
            _made(Assumption, one, path, "assumptions") for one in data.get("assumptions", ())
        ),
        "rules": tuple(_made(Rule, one, path, "rules") for one in data.get("rules", ())),
        "names": usual | named,
        "named": named,
        "values": {
            column: {str(value): _words(words, str(value)) for value, words in some.items()}
            for column, some in data.get("values", {}).items()
        },
        "warnings": tuple(_words(words, "warnings") for words in data.get("warnings", ())),
        "ends": {
            one["name"]: tuple(one["range"])
            for one in data.get("assumptions", ())
            if _is_range(one.get("range"))
        },
    }
    description = _made(Description, data | ready, path, "", given=ready)
    for one in description.assumptions:
        low, high = description.ends.get(one.name, (-math.inf, math.inf))
        if isinstance(one.value, (int, float)) and not low <= one.value <= high:
            raise _refusal(
                path.name,
                Text(
                    f"'{one.name}' is {one.value:.10g}, outside its range: {one.range.en}",
                    f"« {one.name} » vaut {one.value:.10g}, hors de sa fourchette : {one.range.fr}",
                ),
                Text("Correct the value or the range", "Corrigez la valeur ou la fourchette"),
            )
    return description


def _step(data: Mapping[str, Any], path: Path) -> tuple[str, Word]:
    """Read a step: its first word is what it does, then the name of the column, or of the file."""
    word = next(iter(data)) if isinstance(data, dict) and data else str(data)
    if word not in WORDS:
        known = listed(list(WORDS))
        raise _refusal(
            path.name,
            Text(f"A step starts with '{word}'", f"Une étape commence par « {word} »"),
            Text(f"Start each step with {known.en}", f"Commencez chaque étape par {known.fr}"),
        )
    title = f"{word} {data[word]}"
    step = _made(WORDS[word], {"name": data[word], **data}, path, title, given=(word,))
    return title, step


def _made(
    kind: type[_Made], data: Mapping[str, Any], path: Path, where: str, given: Collection[str] = ()
) -> _Made:
    """Make an object from the words of the file. Refuse a word that it does not have, or lacks.

    ``given`` are the words already read.
    """
    expected = {one.name: one for one in fields(kind)}  # type: ignore[arg-type]
    needed = [
        name for name, one in expected.items() if one.default is MISSING and one.default_factory is MISSING
    ]
    unknown = [name for name in data if name not in expected and name not in given]
    missing = [name for name in needed if name not in data]
    if unknown or missing:
        place = Text(f" in '{where}'", f" dans « {where} »") if where else Text.same("")
        known = listed([name for name in expected if name not in given])
        raise _refusal(
            path.name,
            Text(
                f"The word '{unknown[0]}' is not known{place.en}",
                f"Le mot « {unknown[0]} » est inconnu{place.fr}",
            )
            if unknown
            else Text(
                f"{listed(missing).en} is missing{place.en}", f"Il manque {listed(missing).fr}{place.fr}"
            ),
            Text(f"The words here are {known.en}", f"Les mots possibles ici sont {known.fr}"),
        )
    read = {}
    for name, value in data.items():
        if name in given and name in expected:
            read[name] = value  # already read
        elif name in expected:
            read[name] = _value(name, _held(name, value, str(expected[name].type), path, where), path)
    return kind(**read)


def _held(name: str, value: Any, kind: str, path: Path, where: str) -> Any:
    """Return a value of the kind that its word needs, or refuse it. A year or a date can be a name."""
    if (
        isinstance(value, (int, float, date))
        and not isinstance(value, bool)
        and kind.startswith(("str", "Written"))
    ):
        value = str(value)
    kind = "Mapping" if kind.startswith("Mapping") else kind.removesuffix(" | None")
    right, needed = _HELD.get(kind, (lambda _: True, Text.same("")))
    if name == "value":
        right = lambda value: not isinstance(value, float) or math.isfinite(value)  # noqa: E731
        needed = Text("a number", "un nombre")
    if value is not None and not right(value):
        place = f"{where}: {name}" if where else name
        raise _refusal(
            path.name,
            Text(f"'{place}' holds {value!r:.60}", f"« {place} » contient {value!r:.60}"),
            Text(f"Write {needed.en}", f"Écrivez {needed.fr}"),
        )
    return value


def _words(value: Any, name: str) -> Text:
    """Read a text: in both languages, or once for a person who only needs one."""
    return in_both(read_written(value, name))


def _value(name: str, value: Any, path: Path) -> Any:
    """Read one value of the file as the classes hold it."""
    if name in ("when", "must") and isinstance(value, dict):
        return Condition(value)
    if name == "link" and isinstance(value, dict):
        return _made(Link, value, path, "link")
    if name == "range" and _is_range(value):
        low, high = (number(one, ",.10g") for one in value)
        return Text(f"{low.en} to {high.en}", f"{low.fr} à {high.fr}")
    if name in _TEXTS and value is not None:
        return _words(value, name)
    if isinstance(value, dict) and value.keys() == {"en", "fr"}:
        return read_written(value, name)
    return tuple(value) if isinstance(value, list) else value


def _is_range(value: Any) -> bool:
    """Say whether a range is given as its lowest and its highest number."""
    return (
        isinstance(value, list)
        and len(value) == 2
        and all(type(one) in (int, float) and math.isfinite(one) for one in value)
    )


def _files(start: Start, steps: Collection[Word]) -> list[str]:
    """Return every file that the steps read."""
    files = [start.file] if start.file else []
    files += [table for some in start.margins.values() for table in some]
    for step in steps:
        if isinstance(step, Match):
            files.append(step.name)
        files += getattr(step, "tables", ()) or getattr(step, "means", ())
    return files


def _refusal(name: str, why: Text, fix: Text) -> PopulationError:
    what = Text(f"The description {name} cannot be used", f"La description {name} ne peut pas être utilisée")
    return PopulationError(what, why, fix)
