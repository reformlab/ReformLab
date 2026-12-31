// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The library of populations: list, detail, tables of figures, upload and delete. */

import { apiFetch, apiFetchBlob } from "./client";
import type {
  CountOf,
  PopulationCrosstabResponse,
  PopulationDetail,
  PopulationInputs,
  PopulationLibraryItem,
  PopulationPreviewResponse,
  PopulationProfileResponse,
  TableColumn,
  Unit,
} from "./types";

export async function listPopulations(): Promise<PopulationLibraryItem[]> {
  const result = await apiFetch<{ populations: PopulationLibraryItem[] }>(
    "/api/populations",
  );
  return result.populations;
}

/** Get a population with its sources, steps, assumptions and checks. */
export async function getPopulation(id: string): Promise<PopulationDetail> {
  return apiFetch<PopulationDetail>(`/api/populations/${id}`);
}

/** List the columns that a table must or can have, with their unit. */
export async function getTableColumns(unit: Unit): Promise<TableColumn[]> {
  return apiFetch<TableColumn[]>(`/api/populations/columns?unit=${unit}`);
}

/** The first rows of a population. */
export async function getPopulationPreview(id: string): Promise<PopulationPreviewResponse> {
  return apiFetch<PopulationPreviewResponse>(`/api/populations/${id}/preview`);
}

/** Get per-column profile statistics for a population. */
export async function getPopulationProfile(id: string): Promise<PopulationProfileResponse> {
  return apiFetch<PopulationProfileResponse>(`/api/populations/${id}/profile`);
}

/** Get cross-tabulation of two columns for a population. */
export async function getPopulationCrosstab(
  id: string,
  colA: string,
  colB: string,
  count: CountOf = "rows",
): Promise<PopulationCrosstabResponse> {
  const query = new URLSearchParams({ col_a: colA, col_b: colB, count });
  return apiFetch<PopulationCrosstabResponse>(`/api/populations/${id}/crosstab?${query.toString()}`);
}

/** Send a CSV or Parquet file. The server checks it, and refuses it with a reason or keeps it. */
export async function uploadPopulation(file: File): Promise<PopulationLibraryItem> {
  const formData = new FormData();
  formData.append("file", file);
  return apiFetch<PopulationLibraryItem>("/api/populations/upload", {
    method: "POST",
    body: formData,
  });
}

// --- To make one ------------------------------------------------------------------------------------------

/** A small population, with invented figures, to start from. */
export const getExampleInputs = () => apiFetch<PopulationInputs>("/api/populations/example");

/** What made a population of the library. */
export const getPopulationInputs = (id: string) => apiFetch<PopulationInputs>(`/api/populations/${id}/inputs`);

/** Read a description in YAML with its tables, or a ZIP of them. */
export function readInputs(files: Iterable<File>): Promise<PopulationInputs> {
  const body = new FormData();
  for (const file of files) body.append("files", file);
  return apiFetch<PopulationInputs>("/api/populations/read", { method: "POST", body });
}

function formOf({ description, tables }: PopulationInputs): FormData {
  const body = new FormData();
  body.append("files", new File([JSON.stringify(description)], "description.json"));
  for (const [name, text] of Object.entries(tables)) body.append("files", new File([text], name));
  return body;
}

/** The description in YAML and its tables, in a ZIP. */
export const getArchive = (inputs: PopulationInputs) => apiFetchBlob("/api/populations/archive", { method: "POST", body: formOf(inputs) });

/** Make the households. They are kept in the library only when asked. */
export function buildPopulation(inputs: PopulationInputs, keep: boolean): Promise<PopulationDetail> {
  const body = formOf(inputs);
  body.append("keep", String(keep));
  return apiFetch<PopulationDetail>("/api/populations/build", { method: "POST", body });
}

/** Delete a population that a user uploaded. */
export async function deletePopulation(id: string): Promise<void> {
  await apiFetch<void>(`/api/populations/${id}`, { method: "DELETE" });
}
