// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Canonical workspace type definitions for ReformLab.
 *
 * Defines the four-stage workspace model (Story 20.1, AC-3).
 * StageKey, SubView, WorkspaceScenario, EngineConfig, STAGES.
 *
 * Story 20.1 — FR32 stage-based GUI.
 */

import type { ComparisonPoint, CompositionEntry } from "@/api/types";

// ============================================================================
// Stage and routing types
// ============================================================================

export type StageKey = "policies" | "population" | "engine" | "results";

export type SubView =
  | "data-fusion"
  | "population-explorer"
  | "comparison"
  | "runner"
  | "source"  // Story 27.8: New Source sub-view for Population
  | "inspect";

export const POPULATION_SUB_STEPS = [
  { key: "source" as const, label: "Source", subView: null as const | "source" },
  { key: "inspect" as const, label: "Inspect", subView: "inspect" as const },
] as const;

// ============================================================================
// Legacy sub-view migration — Story 27.8
// ============================================================================

/** Maps legacy Population sub-view values to new values.
 *
 * Story 27.8: Used for URL hash migration and activeSubView migration.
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

// String type (not closed union) to allow EPIC-21 evidence-related states.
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
  populationIds: string[];           // references PopulationItem.id
  engineConfig: EngineConfig;
  policyType: string | null;
  lastRunId: string | null;
  stageTouched?: Partial<Record<StageKey, boolean>>;  // Story 27.6: tracks which stages user has explicitly interacted with
}

// ============================================================================
// Stage definitions — single source of truth
// ============================================================================

// Import this in WorkflowNavRail, TopBar, and tests.
export const STAGES: { key: StageKey; label: string; activeFor: (StageKey | SubView)[] }[] = [
  { key: "policies",   label: "Policy",    activeFor: ["policies"] },
  { key: "population", label: "Population", activeFor: ["population", "data-fusion", "population-explorer", "source", "inspect"] }, // Story 27.8: added source, inspect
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
  "data-fusion",
  "population-explorer",
  "comparison",
  "runner",
  "source",   // Story 27.8
  "inspect", // Story 27.8
]);
export function isValidSubView(s: string): s is SubView {
  return VALID_SUBVIEWS.has(s);
}
