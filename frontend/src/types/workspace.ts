// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Canonical workspace type definitions for ReformLab.
 *
 * Defines the four-stage workspace model.
 * StageKey, SubView, WorkspaceScenario, EngineConfig, STAGES.
 *
 * The stages of the screen.
 */

import type { ComparisonPoint, CompositionEntry, Keep } from "@/api/types";

// ============================================================================
// Stage and routing types
// ============================================================================

export type StageKey = "policies" | "population" | "engine" | "results";

export type SubView =
  | "population-explorer"
  | "comparison"
  | "runner"
  | "source"
  | "inspect";

export const POPULATION_SUB_STEPS = [
  { key: "source" as const, label: "Source", subView: null as const | "source" },
  { key: "inspect" as const, label: "Inspect", subView: "inspect" as const },
] as const;

// ============================================================================
// Legacy sub-view migration
// ============================================================================

/** Maps legacy Population sub-view values to new values.
 *
 * Used for URL hash migration and activeSubView migration.
 * - Empty string (null sub-view) → "source" (Library default)
 * - "population-explorer" (Explorer) → "inspect"
 *
 * Note: Object keys are always strings, so we use "" for null.
 */
export const LEGACY_POPULATION_SUBVIEW_MAP: Record<string, SubView> = {
  "": "source",
  "population-explorer": "inspect",
};

// ============================================================================
// Scenario types
// ============================================================================

// String type (not closed union) so that evidence states can be added.
// Known values at this revision: "draft" | "ready" | "running" | "completed" | "failed"
export type ScenarioStatus = string;

export interface EngineConfig {
  startYear: number;
  endYear: number;
  seed: number | null;
  /** Households buy cars and heating systems over the years, and the policies change what they buy. */
  investmentDecisions?: boolean;
  // Optional for scenarios saved before it existed: they are compared with current law
  compareWith?: ComparisonPoint;
  // Optional too: they keep every household
  keep?: Keep;
  /** Columns that group the results, when only groups are kept. */
  groupBy?: string[];
}

export interface WorkspaceScenario {
  id: string;                        // matches ScenarioResponse.name
  name: string;
  version: string;
  status: ScenarioStatus;
  isBaseline: boolean;
  baselineRef: string | null;
  portfolioName: string | null;      // references PortfolioListItem.name
  /** The policies as step 1 shows them, while they differ from the saved set. A run simulates them. */
  unsavedPolicies?: CompositionEntry[] | null;
  populationIds: string[];           // references PopulationLibraryItem.id
  engineConfig: EngineConfig;
  policyType: string | null;
  lastRunId: string | null;
  stageTouched?: Partial<Record<StageKey, boolean>>;  // Tracks which stages user has explicitly interacted with
}

// ============================================================================
// Stage definitions — single source of truth
// ============================================================================

// Import this in WorkflowNavRail, TopBar, and tests.
export const STAGES: { key: StageKey; label: string; activeFor: (StageKey | SubView)[] }[] = [
  { key: "policies",   label: "Policy",    activeFor: ["policies"] },
  { key: "population", label: "Population", activeFor: ["population", "population-explorer", "source", "inspect"] },
  { key: "engine",     label: "Scenario",  activeFor: ["engine"] },
  { key: "results",    label: "Run / Results / Compare", activeFor: ["results", "comparison", "runner"] },
];

// ============================================================================
// Type guards
// ============================================================================

const VALID_STAGES = new Set<string>(["policies", "population", "engine", "results"]);
export function isValidStage(s: string): s is StageKey {
  return VALID_STAGES.has(s);
}

const VALID_SUBVIEWS = new Set<string>([
  "population-explorer",
  "comparison",
  "runner",
  "source",
  "inspect",
]);
export function isValidSubView(s: string): s is SubView {
  return VALID_SUBVIEWS.has(s);
}
