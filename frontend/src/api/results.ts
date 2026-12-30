// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Result persistence API functions. */

import { apiFetch, apiFetchBlob } from "./client";
import type { ResultDetailResponse, ResultListItem } from "./types";

/** List all saved simulation results in reverse chronological order. */
export async function listResults(): Promise<ResultListItem[]> {
  return apiFetch<ResultListItem[]>("/api/results");
}

/** Get the full detail for a single saved simulation result. */
export async function getResult(runId: string): Promise<ResultDetailResponse> {
  return apiFetch<ResultDetailResponse>(`/api/results/${runId}`);
}

/** Delete a saved simulation result from the persistent store. */
export async function deleteResult(runId: string): Promise<void> {
  await apiFetch<void>(`/api/results/${runId}`, { method: "DELETE" });
}

/** Download every row of a run, one per household and year. */
export async function exportResult(runId: string, format: "csv" | "parquet"): Promise<void> {
  const { blob, filename } = await apiFetchBlob(`/api/results/${runId}/export/${format}`);
  const anchor = document.createElement("a");
  anchor.href = URL.createObjectURL(blob);
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(anchor.href);
}
