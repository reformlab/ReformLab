// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The four steps of the screen, and the scenario that they fill in. */

import type { ComparisonPoint, Keep, Policy, WrittenDecision } from "@/api/types";
import type { Written } from "@/language";
import type { Form } from "@/utils/written-decision";

export type StageKey = "policies" | "population" | "run" | "results";

export const STAGES: readonly StageKey[] = ["policies", "population", "run", "results"];

export const isStage = (key: string): key is StageKey => STAGES.some((stage) => stage === key);

/** What step 3 asks. */
export interface RunSettings {
  startYear: number;
  endYear: number;
  /** The results keep one year in so many, and the last one. Without it, they keep every year. */
  stepYears?: number;
  compareWith: ComparisonPoint;
  /** What households decide over the years, such as buying a car, besides what an aid is for: the policies change it. */
  decisions: string[];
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
  /** The decisions that the user wrote, as a file holds them, turned on or not. */
  ownDecisions: WrittenDecision[];
  /** What the user typed about a decision and did not keep yet, by `formKey`. */
  drafts?: Record<string, Form>;
  settings: RunSettings;
  /** The run of this scenario as it is now: a change forgets it. */
  lastRunId: string | null;
}

/** The address of the page that makes a population, alone or with one to change: "new/my-region-1a2b3c4d". */
export const MAKER = "new";
export const isMaker = (detail: string): boolean => detail.split("/")[0] === MAKER;
