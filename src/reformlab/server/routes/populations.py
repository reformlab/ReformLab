# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The populations: list, recipe, content, upload and deletion."""

from __future__ import annotations

import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
from fastapi import APIRouter, Depends, File, Query, UploadFile
from pydantic import ValidationError

from reformlab.computation.exceptions import ApiMappingError
from reformlab.computation.types import PopulationData
from reformlab.data.weights import WEIGHT_COLUMN, Unit, household_weights, unit_of, weighted_quantile
from reformlab.orchestrator.panel import meaning
from reformlab.population.library import BUILD_AGAIN, RECIPE_FILE, Population, PopulationLibrary
from reformlab.population.table import PopulationError, columns_by_name, columns_for, extension_of, read_table
from reformlab.server.dependencies import get_adapter, get_population_library
from reformlab.server.models import (
    ColumnProfile,
    ColumnProfileCategorical,
    ColumnProfileEntry,
    ColumnProfileNumeric,
    InvestmentDecisionsResponse,
    InvestmentParameter,
    PopulationCrosstabResponse,
    PopulationDetailResponse,
    PopulationLibraryItem,
    PopulationPreviewColumnInfo,
    PopulationPreviewResponse,
    PopulationProfileResponse,
    Problem,
    TableColumn,
    why_wrong,
)
from reformlab.templates.schema import PolicyConfig, TaxBenefitParameters
from reformlab.templates.tax_benefit import INCOME_YEAR
from reformlab.text import Text, said

if TYPE_CHECKING:
    from reformlab.investment import Decision

CROSSTAB_MAX_COMBINATIONS = 1000
HISTOGRAM_BINS = 20
CATEGORICAL_TOP_VALUES = 50
MAX_UPLOAD_SIZE = 100 * 1024 * 1024
_CHUNK = 1024 * 1024
_PERCENTILES = (1, 5, 10, 25, 50, 75, 90, 95, 99)

router = APIRouter()


@router.get("", response_model=dict[str, list[PopulationLibraryItem]])
def list_populations(
    library: PopulationLibrary = Depends(get_population_library),
) -> dict[str, list[PopulationLibraryItem]]:
    """List the populations. One that cannot be used is in the list, with the reason."""
    items: list[PopulationLibraryItem] = []
    for population_id in library.ids():
        try:
            items.append(_detail(library.find(population_id)))
        except PopulationError as exc:
            items.append(
                PopulationLibraryItem(
                    id=population_id,
                    name=population_id,
                    origin=library.origin(population_id),
                    problem=Problem.model_validate(exc, from_attributes=True),
                )
            )
    return {"populations": items}


@router.get("/columns", response_model=list[TableColumn])
def list_columns(unit: Unit = "household") -> list[TableColumn]:
    """List the columns that a table of households or of tax households can have, with their unit and rule."""
    return [TableColumn.model_validate(column, from_attributes=True) for column in columns_for(unit)]


@router.post("/upload", response_model=PopulationLibraryItem)
def upload_population(
    file: UploadFile = File(...),
    library: PopulationLibrary = Depends(get_population_library),
) -> PopulationLibraryItem:
    """Keep the table of a user, or refuse it with the lines to correct."""
    name = Path(file.filename or "table").name
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"table{extension_of(name)}"
        with path.open("wb") as copy:
            while chunk := file.file.read(_CHUNK):
                if copy.tell() + len(chunk) > MAX_UPLOAD_SIZE:
                    limit = MAX_UPLOAD_SIZE // (1024 * 1024)
                    raise PopulationError(
                        Text("The file is too large", "Le fichier est trop gros"),
                        Text(f"The limit is {limit} MB", f"La limite est de {limit} Mo"),
                        Text(
                            "Save the table as Parquet, which is smaller, or keep fewer columns",
                            "Enregistrez le tableau en Parquet, plus léger, ou gardez moins de colonnes",
                        ),
                        status_code=413,
                    )
                copy.write(chunk)
        return _detail(library.add(path, name, check=_check_tax_households))


def _check_tax_households(households: pa.Table) -> None:
    """Compute the tax in force once: a declaration that does not hold together is refused now."""
    if unit_of(households.column_names) == "tax_household":
        law_in_force = PolicyConfig(TaxBenefitParameters(), "law in force")
        try:
            get_adapter().compute(PopulationData.from_table(households), law_in_force, INCOME_YEAR)
        except ApiMappingError as exc:
            raise PopulationError(exc.what, exc.why, exc.fix) from exc


@router.get("/{population_id}", response_model=PopulationDetailResponse)
def describe_population(
    population_id: str, library: PopulationLibrary = Depends(get_population_library)
) -> PopulationDetailResponse:
    """Say where a population comes from: sources, steps, assumptions, checks and warnings."""
    return _detail(library.find(population_id))


@router.delete("/{population_id}", status_code=204)
def delete_population(
    population_id: str, library: PopulationLibrary = Depends(get_population_library)
) -> None:
    """Delete a table that a user uploaded."""
    library.delete(population_id)


@router.get("/{population_id}/preview", response_model=PopulationPreviewResponse)
def preview_population(
    population_id: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    sort_by: str | None = None,
    order: Literal["asc", "desc"] = "asc",
    library: PopulationLibrary = Depends(get_population_library),
) -> PopulationPreviewResponse:
    """Return some rows of a population."""
    population = library.find(population_id)
    table = read_table(population.data_path).households
    if sort_by:
        _check_columns(table, sort_by)
        table = table.sort_by([(sort_by, "ascending" if order == "asc" else "descending")])
    names = table.column_names
    return PopulationPreviewResponse(
        id=population_id,
        name=population.recipe["title"],
        rows=table.slice(offset, limit).to_pylist(),
        columns=[
            PopulationPreviewColumnInfo(
                name=name, type=_type_name(column.type), description=_about(name, names)
            )
            for name, column in zip(names, table.columns, strict=True)
        ],
        total_rows=table.num_rows,
    )


@router.get("/{population_id}/profile", response_model=PopulationProfileResponse)
def profile_population(
    population_id: str, library: PopulationLibrary = Depends(get_population_library)
) -> PopulationProfileResponse:
    """Describe each column, counting the rows of the file and the households they stand for."""
    table = read_table(library.find(population_id).data_path).households
    rows, households = np.ones(table.num_rows), household_weights(table)
    return PopulationProfileResponse(
        id=population_id,
        columns=[
            ColumnProfileEntry(
                name=name,
                profile=_profile(column, rows),
                households=None if name == WEIGHT_COLUMN else _profile(column, households),
            )
            for name, column in zip(table.column_names, table.columns, strict=True)
        ],
    )


@router.get("/{population_id}/crosstab", response_model=PopulationCrosstabResponse)
def crosstab_population(
    population_id: str,
    col_a: str,
    col_b: str,
    count: Literal["rows", "households"] = "rows",
    library: PopulationLibrary = Depends(get_population_library),
) -> PopulationCrosstabResponse:
    """Count the rows, or the households they stand for, by pair of values of two columns."""
    table = read_table(library.find(population_id).data_path).households
    _check_columns(table, col_a, col_b)
    weights = household_weights(table) if count == "households" else np.ones(table.num_rows)
    pairs = pa.table({"a": table.column(col_a), "b": table.column(col_b), "weight": weights})
    counted = pairs.group_by(["a", "b"]).aggregate([("weight", "sum")])
    order = [("weight_sum", "descending"), ("a", "ascending"), ("b", "ascending")]
    shown = counted.sort_by(order).slice(0, CROSSTAB_MAX_COMBINATIONS).to_pylist()
    return PopulationCrosstabResponse(
        col_a=col_a,
        col_b=col_b,
        data=[
            {col_a: row["a"], col_b: row["b"], f"{col_a}_count": round(row["weight_sum"])} for row in shown
        ],
        truncated=counted.num_rows > CROSSTAB_MAX_COMBINATIONS,
    )


@router.get("/{population_id}/investment-decisions", response_model=InvestmentDecisionsResponse)
def describe_investment_decisions(
    population_id: str, library: PopulationLibrary = Depends(get_population_library)
) -> InvestmentDecisionsResponse:
    """Say whether households can buy cars and heating systems, and with which values."""
    from reformlab.investment import assumptions_of, load_decisions

    decisions = load_decisions(library.find(population_id).data_path.parent)
    if not decisions:
        return InvestmentDecisionsResponse(
            available=False,
            why=Text(
                "This population does not describe cars and heating systems.",
                "Cette population ne décrit pas les voitures et les chauffages.",
            ),
        )
    return InvestmentDecisionsResponse(
        available=True,
        first_year=max(decision.first_year or 0 for decision in decisions) or None,
        parameters=parameters_of(decisions),
        words={key: word for decision in decisions for key, word in decision.words.items()},
        assumptions=[*(one.check for one in decisions if one.check), *assumptions_of(decisions)],
    )


def parameters_of(decisions: Sequence[Decision], *roles: str) -> list[InvestmentParameter]:
    """Return the values behind some decisions, with their source and their range: all, or those of a role."""
    from reformlab.investment import ROLES, values_of

    return [
        InvestmentParameter(**{**entry, "role": ROLES[entry["role"]]}, tested_range=tested)
        for entry, tested in values_of(decisions)
        if not roles or entry["role"] in roles
    ]


def _detail(population: Population) -> PopulationDetailResponse:
    recipe = population.recipe
    checks = recipe.get("checks", [])
    try:
        return PopulationDetailResponse.model_validate(
            {
                **recipe,
                "id": population.id,
                "name": recipe["title"],
                "origin": population.origin,
                "rows": recipe["output"]["rows"],
                "households": recipe["output"]["households"],
                "unit": recipe["output"].get("unit", "household"),
                "checks_passed": sum(1 for check in checks if check.get("passed")),
                "checks_total": len(checks),
            }
        )
    except (ValidationError, AttributeError, TypeError) as exc:
        reason = why_wrong(exc.errors()) if isinstance(exc, ValidationError) else said(exc)
        raise PopulationError(
            Text(
                f"The description of the population '{population.id}' cannot be read",
                f"La description de la population « {population.id} » ne peut pas être lue",
            ),
            Text(f"{RECIPE_FILE}: {reason.en}", f"{RECIPE_FILE} : {reason.fr}"),
            BUILD_AGAIN,
        ) from exc


def _check_columns(table: pa.Table, *names: str) -> None:
    for name in names:
        if name not in table.column_names:
            raise PopulationError(
                Text(
                    f"This population has no column called '{name}'",
                    f"Cette population n'a pas de colonne « {name} »",
                ),
                Text(
                    f"Its columns are {', '.join(table.column_names)}",
                    f"Ses colonnes sont {', '.join(table.column_names)}",
                ),
                Text("Choose one of these columns", "Choisissez une de ces colonnes"),
            )


def _about(name: str, names: list[str]) -> Text | None:
    """Say what a column of a table with these names is, with its unit for one that the simulation reads."""
    column = columns_by_name(names).get(name)
    if column is None:
        return meaning(name)
    label, unit = column.label, column.unit
    return Text(f"{label.en}, {unit.en}", f"{label.fr}, {unit.fr}") if unit else label


def _is_number(kind: pa.DataType) -> bool:
    return any(test(kind) for test in (pa.types.is_integer, pa.types.is_floating, pa.types.is_decimal))


def _type_name(kind: pa.DataType) -> str:
    if pa.types.is_integer(kind):
        return "integer"
    if _is_number(kind):
        return "float"
    return "boolean" if pa.types.is_boolean(kind) else "string"


def _profile(column: pa.ChunkedArray, weights: np.ndarray) -> ColumnProfile:
    """Describe a column, each row counted as many times as its weight."""
    present = column.is_valid().to_numpy()
    held, total = weights[present], float(weights.sum())
    missing = total - float(held.sum())
    counts: dict[str, Any] = {
        "count": round(total),
        "nulls": round(missing),
        "null_pct": missing / total * 100,
    }
    if not _is_number(column.type) or not len(held):
        by_value = pa.table({"value": column, "weight": weights}).filter(pa.array(present)).group_by("value")
        summed = by_value.aggregate([("weight", "sum")])
        summed = summed.sort_by([("weight_sum", "descending"), ("value", "ascending")])
        return ColumnProfileCategorical(
            type="categorical",
            **counts,
            cardinality=summed.num_rows,
            value_counts=[
                {"value": str(entry["value"]), "count": round(entry["weight_sum"])}
                for entry in summed.slice(0, CATEGORICAL_TOP_VALUES).to_pylist()
            ],
        )
    values = pc.cast(column, pa.float64()).to_numpy()[present]
    mean = float(np.average(values, weights=held))
    quantiles = {f"p{p}": cast(float, weighted_quantile(values, held, p / 100)) for p in _PERCENTILES}
    bars, edges = np.histogram(values, bins=HISTOGRAM_BINS, weights=held)
    return ColumnProfileNumeric(
        type="numeric",
        **counts,
        min=float(values.min()),
        max=float(values.max()),
        mean=mean,
        median=quantiles["p50"],
        std=float(np.sqrt(np.average((values - mean) ** 2, weights=held))),
        percentiles=quantiles,
        histogram_buckets=[
            {"bin_start": float(edges[i]), "bin_end": float(edges[i + 1]), "count": round(float(bar))}
            for i, bar in enumerate(bars if values.max() > values.min() else [])
        ],
    )
