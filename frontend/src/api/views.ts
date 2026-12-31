// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The table behind each chart of a run. */

import type { Value } from "@/components/charts/table";
import type { Written } from "@/language";
import { apiFetch } from "./client";
import type { AboutRun, Payments } from "./types";

/** The amounts between which a distribution counts: the lowest limit, the highest, and what separates two of them. */
type Bands = [low: number, high: number, step: number];

/** `by` takes `year`, `decile` and columns of the population: two at most, the second one for the colours. */
export interface ViewRequest {
  view: "means" | "spread" | "distribution" | "points" | "aid" | "owned" | "budget";
  by: string[];
  year: number;
  bands?: Bands;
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
    bands?: Bands | null;
    /** The values that have a colour, the same in all the views of the run. */
    colours?: Value[];
    /** A group of fewer rows says little, unless each row is the average of many households. */
    few_rows?: number;
    /** Why these figures have no range. */
    no_range?: Written;
    averages?: boolean;
    /** The column on which the effect depends more than on the tenth, and the lowest and highest means of its groups. */
    depends_more_on?: { column: string; lowest: number; highest: number };
    /** What households own, such as electric cars: the names of the values of the column `thing`. */
    things?: Record<string, Written>;
    /** The columns of the State budget that policies pay to households. */
    payments?: Payments;
    /** Those that come from today's law: what the policies replace, and what new choices change in the rest. */
    law?: { column: string; name: Written; tax: boolean }[];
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
 * The same view of several runs. Bands of amounts only compare when they are the same: they hold all the runs.
 * A refusal is the `cause` of the error, whose message is the run that it is about.
 */
export async function getViews(runIds: string[], request: ViewRequest): Promise<ViewResponse[]> {
  const ask = (asked: ViewRequest) => Promise.all(runIds.map((id) =>
    getView(id, asked).catch((cause: unknown) => { throw new Error(id, { cause }); })));
  const views = await ask(request);
  const known = views.flatMap(({ metadata }) => (metadata.bands ? [metadata.bands] : []));
  if (known.length === 0 || new Set(views.map(({ metadata }) => String(metadata.bands))).size === 1) return views;
  const step = Math.max(...known.map((bands) => bands[2]));
  const [low, high] = [Math.min(...known.map((bands) => bands[0])), Math.max(...known.map((bands) => bands[1]))];
  return ask({ ...request, bands: [Math.floor(low / step) * step, Math.ceil(high / step) * step, step] });
}
