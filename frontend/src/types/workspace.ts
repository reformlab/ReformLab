// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The four steps of the screen, and the scenario that they fill in. */

import type { ComparisonPoint, Keep, Policy } from "@/api/types";
import type { Written } from "@/language";

export type StageKey = "policies" | "population" | "run" | "results";

export const STAGES: readonly StageKey[] = ["policies", "population", "run", "results"];

export const isStage = (key: string): key is StageKey => STAGES.some((stage) => stage === key);

/** What step 3 asks. */
export interface RunSettings {
  startYear: number;
  endYear: number;
  compareWith: ComparisonPoint;
  /** Households buy cars and heating systems over the years, and the policies change what they buy. */
  investmentDecisions: boolean;
  keep: Keep;
  /** Columns that group the results, when only groups are kept. */
  groupBy: string[];
}

/** What a run simulates. It is kept in the browser. */
export interface Scenario {
  /**
   * The words of the user, a name that the screen made, in both languages, or empty: `scenarioTitle` then says what
   * it simulates.
   */
  name: Written;
  /** The policies as step 1 shows them, saved or not. */
  policies: Policy[];
  /** The set saved on the server that they come from, with its own policies. */
  savedSet: { name: string; description: string; policies: Policy[] } | null;
  /** Whether they differ from those opened or saved. */
  policiesChanged: boolean;
  /** Empty until the user chooses one. */
  populationId: string;
  settings: RunSettings;
  /** The run of this scenario as it is now: a change forgets it. */
  lastRunId: string | null;
}
