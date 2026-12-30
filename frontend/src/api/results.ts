// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Result persistence API functions. */

import { saveFile } from "@/utils/save-file";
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

/** Every row of a run, one per household and year; or this with the record of the run, to do it again. */
export type ExportFormat = "csv" | "parquet" | "replication";

export async function exportResult(runId: string, format: ExportFormat): Promise<void> {
  const { blob, filename } = await apiFetchBlob(`/api/results/${runId}/export/${format}`);
  saveFile(blob, filename);
}
