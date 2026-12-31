# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Make a population on the command line: ``python -m reformlab.population.pipeline DESCRIPTION FOLDER``.

The server starts it too, in a process apart: ``--json`` and ``--memory`` are for it.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from reformlab.population.pipeline import build, closeness, read_description, write_ranges
from reformlab.text import Refusal, Text

REFUSED = 2  # what the process answers when it says why, and 1 when it breaks
_TOO_LARGE = Refusal(
    Text("This population needs too much memory", "Cette population demande trop de mémoire"),
    Text(
        "A table, or several together, tell too many kinds of households apart",
        "Un tableau, ou plusieurs ensemble, distinguent trop de sortes de ménages",
    ),
    Text(
        "Ask for fewer rows, or put cases together in the tables",
        "Demandez moins de lignes, ou réunissez des cas dans les tableaux",
    ),
)


def main(arguments: Sequence[str] | None = None) -> int:
    """Make the population, and say how close it is to its tables, or why it is refused."""
    parser = argparse.ArgumentParser(prog="python -m reformlab.population.pipeline", description=__doc__)
    parser.add_argument("description", type=Path, help="the YAML file, with its tables next to it")
    parser.add_argument("folder", type=Path, help="where to write the population")
    parser.add_argument("--without-ranges", action="store_true", help="faster, and results have no range")
    parser.add_argument(
        "--json", action="store_true", help="say why it is refused in JSON, in both languages"
    )
    parser.add_argument("--memory", type=int, help="the most memory that it can take, in MB")
    asked = parser.parse_args(arguments)
    if asked.memory:
        import resource  # not on Windows

        resource.setrlimit(resource.RLIMIT_AS, (asked.memory * 10**6,) * 2)
    logging.captureWarnings(True)
    try:
        built = build(read_description(asked.description), each_line=True)
        built.write(asked.folder)
        if not asked.without_ranges:
            write_ranges(built, asked.folder)
    except (Refusal, MemoryError) as exc:
        refused = exc if isinstance(exc, Refusal) else _TOO_LARGE
        words = {name: asdict(getattr(refused, name)) for name in ("what", "why", "fix")}
        print(json.dumps(words) if asked.json else refused, file=sys.stderr)
        return REFUSED
    print(f"{built.table.num_rows} rows written to {asked.folder}")
    for one in closeness(built.tables):
        kept = "" if one.used else ", in the tables kept aside"
        print(f"{one.close} of {one.compared} figures within {one.within:g} points or %{kept}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
