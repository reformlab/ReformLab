// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Simulation run API functions. */

import { apiFetch } from "./client";
import type {
  GroupColumnsResponse,
  MemoryCheckResponse,
  RunRequest,
  RunResponse,
} from "./types";

/** Execute a simulation synchronously and return the result. */
export async function runScenario(request: RunRequest): Promise<RunResponse> {
  return apiFetch<RunResponse>("/api/runs", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

/** The columns of a population that can group the results of a run. */
export async function getGroupColumns(populationId: string): Promise<GroupColumnsResponse> {
  return apiFetch<GroupColumnsResponse>(`/api/runs/group-columns?population_id=${encodeURIComponent(populationId)}`);
}

/** How many households meet the conditions of each policy in the first year. Null for a policy without conditions. */
export async function countConcerned(request: RunRequest): Promise<(number | null)[]> {
  return apiFetch<(number | null)[]>("/api/runs/concerned", { method: "POST", body: JSON.stringify(request) });
}


/** Say whether a run would need more memory than the server has. */
export async function checkMemory(request: RunRequest): Promise<MemoryCheckResponse> {
  return apiFetch<MemoryCheckResponse>("/api/runs/memory-check", {
    method: "POST",
    body: JSON.stringify(request),
  });
}
