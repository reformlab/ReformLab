# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What ReformLab says to a person, in English and in French.

The screen receives both and shows the one chosen. In Python, ``str()`` gives the English. What a user
wrote, such as the name of a policy, is a plain string: it is never translated.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Text:
    """The same words in both languages. JSON files hold them as ``{"en": ..., "fr": ...}``."""

    en: str
    fr: str

    def __str__(self) -> str:
        return self.en

    @classmethod
    def same(cls, words: str) -> Text:
        """Return what has no translation: the message of a library, the number of a source."""
        return cls(words, words)


# Words of ReformLab, or words of a user
Written = Text | str


def read_text(value: Any, name: str = "text") -> Text:
    """Read a text back from a JSON or YAML file. TypeError if one of the languages is missing."""
    if isinstance(value, Text):
        return value
    if not (isinstance(value, dict) and value.keys() == {"en", "fr"} and all(map(_is_said, value.values()))):
        raise TypeError(
            Text(
                f"{name} is not given in both languages, en and fr: {value!r}",
                f"{name} n'est pas donné dans les deux langues, en et fr : {value!r}",
            )
        )
    return Text(**value)


def read_written(value: Any, name: str = "text") -> Written:
    """Read back a name, which is a plain string when a user gave it."""
    return value if isinstance(value, str) else read_text(value, name)


def _is_said(words: Any) -> bool:
    return isinstance(words, str) and bool(words.strip())


def in_both(value: Written) -> Text:
    """Return a name as a text, to write it inside another one."""
    return value if isinstance(value, Text) else Text.same(value)


def listed(names: Sequence[Written]) -> Text:
    """Join names: ``a``, ``a and b``, ``a, b and c``."""
    if not names:
        return Text.same("")
    first, last = [in_both(name) for name in names[:-1]], in_both(names[-1])
    if not first:
        return last
    return Text(
        f"{', '.join(name.en for name in first)} and {last.en}",
        f"{', '.join(name.fr for name in first)} et {last.fr}",
    )


def number(value: float, form: str = ",") -> Text:
    """Write a number as each language does: 1,234.5 and 1 234,5."""
    english = format(value, form)
    return Text(english, english.translate({ord(","): "\u00a0", ord("."): ","}))


class Refusal(Exception):
    """Something that cannot be done, for the person who asked: what, why, and how to fix it.

    ``where`` is the place of the mistake in what they wrote, such as ``options.1.price``, when it is known.
    """

    where: str = ""

    def __init__(self, what: Text, why: Text, fix: Text, status_code: int = 422) -> None:
        self.what = what
        self.why = why
        self.fix = fix
        self.status_code = status_code
        super().__init__(what, why, fix, status_code)  # what Python needs to copy it to another process

    def __str__(self) -> str:
        return f"{self.what} — {self.why} — {self.fix}"


def said(error: BaseException) -> Text:
    """Return what an error says, in both languages if it was raised with a ``Text``."""
    given = error.args[0] if error.args else None
    return given if isinstance(given, Text) else Text.same(str(error))
