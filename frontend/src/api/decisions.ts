// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What households can decide, and what their options cost them. */

import { apiFetch } from "./client";
import type { ChoicesResponse, Decision, Offer, RunRequest, WrittenDecision } from "./types";

/** Every decision, with the populations that can take it. Two populations can each describe the same one. */
export async function listDecisions(): Promise<Decision[]> {
  return (await apiFetch<{ decisions: Decision[] }>("/api/decisions")).decisions;
}

/** Read a decision that the user wrote, which can follow those `before` it. The server refuses it with what to correct. */
export async function checkDecision(written: WrittenDecision, before: (string | WrittenDecision)[] = []): Promise<Decision> {
  return apiFetch<Decision>("/api/decisions", { method: "POST", body: JSON.stringify({ written, before }) });
}

/** What each option costs those who choose in the first year of a run, today and with its policies. */
export async function compareOptions(request: RunRequest): Promise<Offer[]> {
  return apiFetch<Offer[]>("/api/runs/options", { method: "POST", body: JSON.stringify(request) });
}

/** How likely each option was in a run, before its policies and after, by group. */
export async function getChoices(runId: string, groupBy: string): Promise<ChoicesResponse> {
  return apiFetch<ChoicesResponse>("/api/indicators/choices", {
    method: "POST",
    body: JSON.stringify({ run_id: runId, group_by: groupBy }),
  });
}
