// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Shared utilities for workflow integration tests (Story 17.8).
 *
 * Provides: ResizeObserver + export browser-API polyfills, and mock factories
 * for all major response types used across workflow test files.
 */

import { vi } from "vitest";

import type {
  GenerationResult,
  ResultDetailResponse,
  ResultListItem,
  RunResponse,
} from "@/api/types";

// ============================================================================
// Browser API polyfills
// ============================================================================

/** Stub URL.createObjectURL / revokeObjectURL used by CSV/Parquet export flows. */
export function setupExportMocks(): void {
  if (!globalThis.URL.createObjectURL) {
    globalThis.URL.createObjectURL = vi.fn(() => "blob:mock-url");
  }
  if (!globalThis.URL.revokeObjectURL) {
    globalThis.URL.revokeObjectURL = vi.fn();
  }
}

// ============================================================================
// Mock factories
// ============================================================================

export function mockResultListItem(overrides: Partial<ResultListItem> = {}): ResultListItem {
  return {
    run_id: "run-001",
    timestamp: "2026-03-08T00:00:00Z",
    run_kind: "scenario",
    start_year: 2025,
    end_year: 2030,
    row_count: 1000,
    status: "completed",
    data_available: true,
    template_name: "carbon_tax",
    policy_type: "carbon_tax",
    portfolio_name: null,
    ...overrides,
  };
}

export function mockResultDetailResponse(overrides: Partial<ResultDetailResponse> = {}): ResultDetailResponse {
  return {
    run_id: "run-001",
    timestamp: "2026-03-08T00:00:00Z",
    run_kind: "scenario",
    start_year: 2025,
    end_year: 2030,
    row_count: 1000,
    status: "completed",
    data_available: true,
    template_name: "carbon_tax",
    policy_type: "carbon_tax",
    portfolio_name: null,
    population_id: "fr-synthetic-2024",
    seed: 42,
    manifest_id: "manifest-001",
    scenario_id: "scenario-001",
    adapter_version: "1.0.0",
    started_at: "2026-03-08T00:00:00Z",
    finished_at: "2026-03-08T00:00:10Z",
    indicators: null,
    columns: null,
    column_count: null,
    ...overrides,
  };
}

export function mockRunResponse(overrides: Partial<RunResponse> = {}): RunResponse {
  return {
    run_id: "run-001",
    success: true,
    scenario_id: "scenario-001",
    years: [2025, 2026, 2027, 2028, 2029, 2030],
    row_count: 1000,
    manifest_id: "manifest-001",
    ...overrides,
  };
}

export function mockGenerationResult(overrides: Partial<GenerationResult> = {}): GenerationResult {
  return {
    success: true,
    summary: {
      record_count: 1500,
      column_count: 25,
      columns: ["revenu_disponible", "menage_id", "age"],
    },
    step_log: [],
    assumption_chain: [],
    validation_result: null,
    population_id: "merged-1",
    missing_columns: [],
    ...overrides,
  };
}
