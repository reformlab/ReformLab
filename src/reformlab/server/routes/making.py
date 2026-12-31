# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Make a population from a description and its tables, and give these back to change them or to keep them."""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile

from reformlab.population.library import RECIPE_FILE, Population, PopulationLibrary
from reformlab.population.synthesis import DATA_FILE
from reformlab.server.dependencies import get_population_library
from reformlab.server.making import MOST_BYTES, Sent, example, inputs_of, made, read_sent
from reformlab.server.models import PopulationDetailResponse, PopulationInputs
from reformlab.server.routes.populations import detail

router = APIRouter()


def _sent(files: Annotated[list[UploadFile], File(description="A YAML, its CSV tables, or a ZIP")]) -> Sent:
    # One byte more than the limit is enough to refuse
    return read_sent((file.filename or "", file.file.read(MOST_BYTES + 1)) for file in files)


@router.get("/example", response_model=PopulationInputs)
def get_example() -> Sent:
    """Return an example that can be made as it is, with invented figures."""
    return example()


@router.post("/read", response_model=PopulationInputs)
def read_files(sent: Sent = Depends(_sent)) -> Sent:
    """Read files without making anything: the screen then shows and changes them."""
    return sent


@router.get("/{population_id}/inputs", response_model=PopulationInputs)
def get_inputs(population_id: str, library: PopulationLibrary = Depends(get_population_library)) -> Sent:
    """Return the description and the tables of a population that was made on this server."""
    return inputs_of(library.find(population_id))


@router.post("/archive")
def archive_files(sent: Sent = Depends(_sent)) -> Response:
    """Return the files in a ZIP, with the description in YAML: the command line reads them as they are."""
    headers = {"Content-Disposition": 'attachment; filename="population.zip"'}
    return Response(sent.zipped(), media_type="application/zip", headers=headers)


@router.post("/build", response_model=PopulationDetailResponse)
def build_population(
    sent: Sent = Depends(_sent),
    keep: Annotated[bool, Form(description="Put it in the library. Without, it is only tried")] = True,
    library: PopulationLibrary = Depends(get_population_library),
) -> PopulationDetailResponse:
    """Make a population with the command line, or say which line of which file to correct.

    The answer has its whole recipe: each line of each table next to what the households give, and what links
    each pair of columns. A population that is only tried has no range, and is in no list.
    """
    return make(sent, keep, library)


def make(sent: Sent, keep: bool, library: PopulationLibrary) -> PopulationDetailResponse:
    """Make a population, and keep it if asked. The MCP server calls it too."""
    with made(sent, with_ranges=keep) as folder:
        if keep:
            return detail(library.keep(folder))
        recipe = json.loads((folder / RECIPE_FILE).read_text(encoding="utf-8"))
        return detail(Population(recipe["id"], "uploaded", folder / DATA_FILE, recipe))
