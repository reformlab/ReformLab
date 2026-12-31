# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What a user sends to make a population: a description and its tables, read with care, then made elsewhere.

Anyone who can log in can send any file. So nothing here trusts a name or a size, the files stay in a folder
of their own that is then deleted, and the command line makes the population in another process, without the
settings of the server, with a limit of time and of memory.
"""

from __future__ import annotations

import io
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import zipfile
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from reformlab.population import pipeline
from reformlab.population.library import Population
from reformlab.population.pipeline.__main__ import REFUSED
from reformlab.population.table import PopulationError
from reformlab.text import Text, number

DESCRIPTION = "description.yaml"
INPUTS = "inputs"  # beside the data of a population that was made here: its description and its tables
MOST_FILES = 100
MOST_BYTES = 5_000_000  # of all the files together. The 36 tables of France take 0.2 MB
MOST_DESCRIPTION = 200_000  # that of France takes 34 kB
MOST_ROWS = 100_000
MOST_SECONDS = 25  # a proxy waits 30 seconds
MOST_WAITING = 4
MOST_MEGABYTES = 2_000
_DESCRIPTIONS = (".yaml", ".yml", ".json")

_one_at_a_time = threading.Lock()
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Sent:
    """The files of a user. ``description`` is what the text of the description says."""

    text: str
    description: dict[str, Any]
    tables: Mapping[str, str]

    def write(self, folder: Path) -> Path:
        """Write the files in a folder, and return the description."""
        folder.mkdir(exist_ok=True)
        for name, content in {**self.tables, DESCRIPTION: self.text}.items():
            (folder / name).write_text(content, encoding="utf-8", newline="")
        return folder / DESCRIPTION

    def zipped(self) -> bytes:
        """Return the same files in a ZIP: what the command line reads, and what can be sent again."""
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as files:
            for name, content in {DESCRIPTION: self.text, **self.tables}.items():
                files.writestr(name, content)
        return archive.getvalue()


def read_sent(files: Iterable[tuple[str, bytes]]) -> Sent:
    """Read the files of a request, or those of one ZIP.

    Raises:
        PopulationError: If they are not one description and its CSV tables, or if they are too large.
    """
    tables: dict[str, str] = {}
    descriptions: dict[str, str] = {}
    for name, content in _opened(files):
        extension = Path(name).suffix.lower()
        if extension not in (".csv", *_DESCRIPTIONS):
            raise _wrong(
                Text(f"'{name}' is neither a table nor a description",
                     f"« {name} » n'est ni un tableau ni une description"),
                Text("Send tables in CSV and one description in YAML. A survey in Parquet is read by the "
                     "command line only: here, save it as CSV",
                     "Envoyez des tableaux en CSV et une description en YAML. Une enquête en Parquet n'est "
                     "lue que par la ligne de commande : ici, enregistrez-la en CSV"),
            )  # fmt: skip
        held = tables if extension == ".csv" else descriptions
        if name in held:
            raise _wrong(
                Text(f"Two files are called '{name}'", f"Deux fichiers s'appellent « {name} »"),
                Text("Give each file its own name", "Donnez à chaque fichier son propre nom"),
            )
        if held is descriptions and len(content) > MOST_DESCRIPTION:
            most = MOST_DESCRIPTION // 1000
            raise _wrong(
                Text(f"'{name}' is too large: a description takes {most} kB at most",
                     f"« {name} » est trop lourd : une description fait au plus {most} ko"),
                Text("Put the figures in the tables. The command line has no limit",
                     "Mettez les chiffres dans les tableaux. La ligne de commande n'a pas de limite"),
                status_code=413,
            )  # fmt: skip
        held[name] = _text(content)
    if len(descriptions) != 1:
        found = len(descriptions)
        raise _wrong(
            Text(f"There are {found} descriptions, and one is needed",
                 f"Il y a {found} descriptions, et il en faut une"),
            Text(f"Send one file such as {DESCRIPTION}, with its tables",
                 f"Envoyez un seul fichier comme {DESCRIPTION}, avec ses tableaux"),
        )  # fmt: skip
    ((name, text),) = descriptions.items()
    is_json = name.lower().endswith(".json")
    description = _read_values(text, name, json.loads if is_json else _read_plain)
    if is_json:  # what the screen sends: a person reads YAML better
        text = yaml.safe_dump(description, sort_keys=False, allow_unicode=True, width=100)
    return Sent(text, description, tables)


def example() -> Sent:
    """Return the example that the screen, the assistant and the page of the documentation start from."""
    return _read_folder(Path(pipeline.__file__).parent / "example")


def has_inputs(population: Population) -> bool:
    """Say whether a population was made here, so that it can be changed."""
    return (population.data_path.parent / INPUTS / DESCRIPTION).is_file()


def inputs_of(population: Population) -> Sent:
    """Return the files that made a population of this server."""
    if not has_inputs(population):
        raise PopulationError(
            Text(f"'{population.id}' cannot be changed here",
                 f"« {population.id} » ne peut pas être modifiée ici"),
            Text("It was not made from tables on this server",
                 "Elle n'a pas été faite à partir de tableaux sur ce serveur"),
            Text("Make a new population, or start from the example",
                 "Fabriquez une nouvelle population, ou partez de l'exemple"),
            status_code=404,
        )  # fmt: skip
    return _read_folder(population.data_path.parent / INPUTS)


def _read_folder(folder: Path) -> Sent:
    return read_sent((path.name, path.read_bytes()) for path in sorted(folder.iterdir()) if path.is_file())


def _opened(files: Iterable[tuple[str, bytes]]) -> Iterator[tuple[str, bytes]]:
    """Give each file under its own name, without any folder, those of a ZIP included. Stop at the limits."""
    count, size = 0, 0
    for name, content in files:
        inside = _unzipped(name, content) if name.lower().endswith(".zip") else [(name, content)]
        for inner, held in inside:
            count, size = count + 1, size + len(held)
            if count > MOST_FILES or size > MOST_BYTES:
                raise _too_large()
            yield PurePosixPath(inner.replace("\\", "/")).name, held


def _unzipped(name: str, content: bytes) -> Iterator[tuple[str, bytes]]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            left = MOST_BYTES
            for entry in archive.infolist():
                # What a computer adds by itself, such as __MACOSX/._persons.csv
                parts = [part for part in PurePosixPath(entry.filename).parts if part != ".."]
                if entry.is_dir() or any(part.startswith((".", "__")) for part in parts):
                    continue
                with archive.open(entry) as file:
                    held = file.read(left + 1)  # what the ZIP says of its size can be false
                left -= len(held)
                if left < 0:
                    raise _too_large()
                yield entry.filename, held
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, OSError, ValueError) as exc:
        raise _wrong(
            Text(f"'{name}' cannot be opened: {exc}", f"« {name} » ne peut pas être ouvert : {exc}"),
            Text("Make a new ZIP, without a password", "Refaites un ZIP, sans mot de passe"),
        ) from exc


def _too_large() -> PopulationError:
    size = MOST_BYTES // 1_000_000
    return _wrong(
        Text(f"This server reads {MOST_FILES} files at most, and {size} MB in all",
             f"Ce serveur lit au plus {MOST_FILES} fichiers, et {size} Mo en tout"),
        Text("Keep only the columns and the tables that you use. The command line has no limit",
             "Ne gardez que les colonnes et les tableaux utiles. La ligne de commande n'a pas de limite"),
        status_code=413,
    )  # fmt: skip


class _Plain(yaml.SafeLoader):  # type: ignore[misc]
    """Reads values and nothing else. A date stays as it is written."""

    def compose_node(self, parent: Any, index: Any) -> Any:
        if self.check_event(yaml.AliasEvent):  # a few of them can hold billions of values
            raise ValueError(
                Text(
                    "it uses an alias, a word that starts with *", "il emploie un alias, un mot précédé de *"
                )
            )
        return super().compose_node(parent, index)


_Plain.yaml_implicit_resolvers = {
    first: [(tag, pattern) for tag, pattern in some if tag != "tag:yaml.org,2002:timestamp"]
    for first, some in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _read_plain(text: str) -> Any:
    return yaml.load(text, Loader=_Plain)  # noqa: S506 - a safe loader


def _text(content: bytes) -> str:
    """Return the text of a file. A French Excel saves its tables in Windows-1252, and not in UTF-8."""
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        return content.decode("utf-16", "replace")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1252", "replace")


def _read_values(text: str, name: str, read_text: Callable[[str], Any]) -> dict[str, Any]:
    """Read a description as plain values, which can be sent to the screen.

    Raises:
        PopulationError: If it cannot be read, or if it holds something else than names, texts and numbers.
    """
    try:
        read = read_text(text)
        json.dumps(read, allow_nan=False)
        if not isinstance(read, dict):
            raise ValueError(Text("it has no 'steps:'", "il n'a pas « steps: »"))
        return read
    except (yaml.YAMLError, ValueError, TypeError, OverflowError, RecursionError) as exc:
        given = exc.args[0] if exc.args else ""
        why = given if isinstance(given, Text) else Text.same(" ".join(str(exc).split())[:300])
        raise _wrong(
            Text(f"{name} cannot be read: {why.en}", f"{name} est illisible : {why.fr}"),
            Text("Correct this file. The page 'Make a population' of the documentation shows the format",
                 "Corrigez ce fichier. La page « Make a population » de la documentation montre le format"),
        ) from exc  # fmt: skip


@contextmanager
def made(sent: Sent, *, with_ranges: bool) -> Iterator[Path]:
    """Make the population, and give its folder while the caller needs it.

    Raises:
        PopulationError: If the command line refuses the files, or if it takes too much time or memory.
    """
    _check_rows(sent.description)
    with tempfile.TemporaryDirectory(prefix="reformlab-") as folder:
        made_in = Path(folder) / "made"
        made_in.mkdir()
        _run(sent.write(made_in / INPUTS), made_in, with_ranges)
        yield made_in


def _check_rows(description: Mapping[str, Any]) -> None:
    start = description.get("start")
    rows = start.get("rows") if isinstance(start, dict) else None
    if isinstance(rows, int) and rows > MOST_ROWS:
        asked, most = number(rows), number(MOST_ROWS)
        raise PopulationError(
            Text("This population has too many rows", "Cette population a trop de lignes"),
            Text(f"It asks for {asked.en}, and this server makes {most.en} at most",
                 f"Elle en demande {asked.fr}, et ce serveur en fait au plus {most.fr}"),
            Text("Ask for fewer rows: 20,000 suit most tables. The command line has no limit",
                 "Demandez moins de lignes : 20 000 conviennent à la plupart des tableaux. La ligne de "
                 "commande n'a pas de limite"),
        )  # fmt: skip


def _run(description: Path, folder: Path, with_ranges: bool) -> None:
    """Start the command line, one at a time on this server. It gets none of the settings of the server."""
    asked = [
        "-X",
        "utf8",
        "-P",
        "-m",
        "reformlab.population.pipeline",
        str(description),
        str(folder),
        "--json",
    ]
    if not with_ranges:
        asked.append("--without-ranges")
    if sys.platform == "linux":
        asked += ["--memory", str(MOST_MEGABYTES)]
    settings = {name: "1" for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")}
    settings |= {name: os.environ[name] for name in ("SYSTEMROOT",) if name in os.environ}  # for Windows
    if not _one_at_a_time.acquire(timeout=MOST_WAITING):
        raise PopulationError(
            Text("The server is already making a population", "Le serveur fabrique déjà une population"),
            Text("It makes one at a time", "Il en fait une à la fois"),
            Text("Try again in a few seconds", "Réessayez dans quelques secondes"),
            status_code=503,
        )
    try:
        done = subprocess.run(
            [sys.executable, *asked],
            env=settings,
            cwd=folder,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=MOST_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        raise PopulationError(
            Text("This population takes too long to make", "Cette population est trop longue à faire"),
            Text(f"The server stops after {MOST_SECONDS} seconds",
                 f"Le serveur s'arrête au bout de {MOST_SECONDS} secondes"),
            Text("Ask for fewer rows, or put cases together in the tables. The command line has no limit",
                 "Demandez moins de lignes, ou réunissez des cas dans les tableaux. La ligne de commande n'a "
                 "pas de limite"),
        ) from exc  # fmt: skip
    finally:
        _one_at_a_time.release()
    if done.returncode == REFUSED:
        words = json.loads(done.stderr.splitlines()[-1])
        what, why, fix = (Text(**words[name]) for name in ("what", "why", "fix"))
        raise PopulationError(what, why, fix)
    if done.returncode:
        said = done.stderr.decode("utf-8", "replace").strip()
        logger.error("event=population_broken code=%s\n%s", done.returncode, said)
        reason = Text.same((said.splitlines() or [f"code {done.returncode}"])[-1][:200])
        raise PopulationError(
            Text("This population could not be made", "Cette population n'a pas pu être faite"),
            Text(f"ReformLab did not expect this: {reason.en}",
                 f"ReformLab n'avait pas prévu ce cas : {reason.fr}"),
            Text("Undo what you changed last, or make it with the command line, which says more",
                 "Revenez sur votre dernier changement, ou employez la ligne de commande, qui en dit plus"),
            status_code=500,
        )  # fmt: skip


def _wrong(why: Text, fix: Text, status_code: int = 422) -> PopulationError:
    what = Text("These files cannot make a population", "Ces fichiers ne peuvent pas faire une population")
    return PopulationError(what, why, fix, status_code)
