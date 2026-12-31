// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The table behind each chart of a run. */

import type { Value } from "@/components/charts/table";
import { apiFetch } from "./client";
import type { Written } from "@/language";
import type { AboutRun } from "./types";

/** `by` takes `year`, `decile` and columns of the population: two at most, the second one for the colours. */
export interface ViewRequest {
  view: "means" | "spread" | "distribution" | "points" | "budget";
  by: string[];
  year: number;
  /** Width in euros of the bands of a distribution. Default: the server chooses a round one. */
  step?: number;
}

export interface ViewResponse {
  data: Record<string, Value[]>;
  metadata: AboutRun & {
    /** How many values are together under `OTHER_VALUES`. */
    put_together?: number;
    /** The only years, or tenths, that have a colour. */
    shown?: number[];
    /** Rows of the results that were read. */
    rows?: number;
    /** Points drawn, when there are too many rows for all of them. */
    drawn?: number;
    /** Share in % of the households that are out of the frame. */
    outside?: number;
    step?: number | null;
  };
  /** What these groups cannot say. */
  warnings: Written[];
}

/** What the server calls the values without a colour of their own. */
export const OTHER_VALUES = "other values";

async function getView(runId: string, request: ViewRequest): Promise<ViewResponse> {
  return apiFetch<ViewResponse>("/api/views", { method: "POST", body: JSON.stringify({ run_id: runId, ...request }) });
}

/**
 * The same view of several runs. Bands of amounts only compare when they are as wide: all take the widest ones.
 * A refusal is the `cause` of the error, whose message is the run that it is about.
 */
export async function getViews(runIds: string[], request: ViewRequest): Promise<ViewResponse[]> {
  const ask = (asked: ViewRequest) => Promise.all(runIds.map((id) =>
    getView(id, asked).catch((cause: unknown) => { throw new Error(id, { cause }); })));
  const views = await ask(request);
  const steps = views.flatMap(({ metadata }) => metadata.step ?? []);
  return new Set(steps).size > 1 ? ask({ ...request, step: Math.max(...steps) }) : views;
}
