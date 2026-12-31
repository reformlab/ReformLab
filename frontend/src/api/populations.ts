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

/** Say whether households of a population can buy cars and heating systems, and with which values. */
export async function getInvestmentDecisions(id: string): Promise<InvestmentDecisions> {
  type Described = Omit<InvestmentDecisions, "available" | "why"> & { population: string | null };
  const { decisions } = await apiFetch<{ decisions: Described[] }>("/api/decisions");
  const described = decisions.filter(({ population }) => population === id);
  const available = described.length > 0;
  return {
    available,
    why: available ? null : {
      en: "This population does not describe cars and heating systems.",
      fr: "Cette population ne décrit pas les voitures et les chauffages.",
    },
    first_year: Math.max(...described.map(({ first_year }) => first_year ?? 0)) || null,
    parameters: described.flatMap(({ parameters }) => parameters),
    words: Object.assign({}, ...described.map(({ words }) => words)) as InvestmentDecisions["words"],
    assumptions: [...new Map(described.flatMap(({ assumptions }) => assumptions).map((one) => [one.en, one])).values()],
  };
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
