// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The library of populations: list, detail, tables of figures, upload and delete. */

import { apiFetch } from "./client";
import type {
  CountOf,
  InvestmentDecisions,
  PopulationCrosstabResponse,
  PopulationDetail,
  PopulationLibraryItem,
  PopulationPreviewResponse,
  PopulationProfileResponse,
  TableColumn,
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
export async function getTableColumns(): Promise<TableColumn[]> {
  return apiFetch<TableColumn[]>("/api/populations/columns");
}

/** Get a paginated preview of population rows (first N rows with sort/filter). */
export async function getPopulationPreview(
  id: string,
  params?: { offset?: number; limit?: number; sort_by?: string; order?: "asc" | "desc" },
): Promise<PopulationPreviewResponse> {
  const query = new URLSearchParams();
  if (params?.offset !== undefined) query.set("offset", String(params.offset));
  if (params?.limit !== undefined) query.set("limit", String(params.limit));
  if (params?.sort_by) query.set("sort_by", params.sort_by);
  if (params?.order) query.set("order", params.order);
  const qs = query.toString() ? `?${query.toString()}` : "";
  return apiFetch<PopulationPreviewResponse>(`/api/populations/${id}/preview${qs}`);
}

/** Get per-column profile statistics for a population. */
export async function getPopulationProfile(id: string): Promise<PopulationProfileResponse> {
  return apiFetch<PopulationProfileResponse>(`/api/populations/${id}/profile`);
}

/** Say whether households of a population can buy cars and heating systems, and with which values. */
export async function getInvestmentDecisions(id: string): Promise<InvestmentDecisions> {
  return apiFetch<InvestmentDecisions>(`/api/populations/${id}/investment-decisions`);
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

/** Delete a population that a user uploaded. */
export async function deletePopulation(id: string): Promise<void> {
  await apiFetch<void>(`/api/populations/${id}`, { method: "DELETE" });
}
