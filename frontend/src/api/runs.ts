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

/** Say whether a run would need more memory than the server has. */
export async function checkMemory(request: RunRequest): Promise<MemoryCheckResponse> {
  return apiFetch<MemoryCheckResponse>("/api/runs/memory-check", {
    method: "POST",
    body: JSON.stringify(request),
  });
}
