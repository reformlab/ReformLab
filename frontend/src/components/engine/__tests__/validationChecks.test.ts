// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Unit tests for validation check registry.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  portfolioSelectedCheck,
  populationSelectedCheck,
  timeHorizonValidCheck,
  investmentDecisionsCheck,
  groupColumnsCheck,
  memoryPreflightCheck,
  type ValidationContext,
  type ValidationCheckResult,
} from "../validationChecks";

// ============================================================================
// Mocks
// ============================================================================

vi.mock("@/api/runs", () => ({
  checkMemory: vi.fn(),
}));

import { checkMemory } from "@/api/runs";

// ============================================================================
// Helpers
// ============================================================================

function makeContext(overrides: Partial<ValidationContext> = {}): ValidationContext {
  return {
    scenario: null,
    populations: [],
    portfolios: [],
    investment: null,
    ...overrides,
  };
}

function makeScenario(overrides: Record<string, unknown> = {}) {
  return {
    id: "s1",
    name: "Test",
    version: "1.0",
    status: "draft",
    isBaseline: false,
    baselineRef: null,
    portfolioName: "My Portfolio",
    populationIds: ["made-up-100"],
    engineConfig: {
      startYear: 2025,
      endYear: 2030,
      seed: null,
    },
    policyType: "carbon-tax",
    lastRunId: null,
    ...overrides,
  } as ValidationContext["scenario"] & { [k: string]: unknown };
}

// ============================================================================
// portfolioSelectedCheck
// ============================================================================

describe("portfolioSelectedCheck", () => {
  it("passes when portfolioName is set", () => {
    const ctx = makeContext({ scenario: makeScenario() });
    const result = portfolioSelectedCheck.fn(ctx) as ValidationCheckResult;
    expect(result).toEqual({ passed: true, message: "", severity: "error" });
  });

  it("passes with a template and no policy set, like the demo", () => {
    const ctx = makeContext({ scenario: makeScenario({ portfolioName: null, policyType: "carbon-tax" }) });
    expect((portfolioSelectedCheck.fn(ctx) as ValidationCheckResult).passed).toBe(true);
  });

  it("fails without any policy", () => {
    const ctx = makeContext({ scenario: makeScenario({ portfolioName: null, policyType: null }) });
    const result = portfolioSelectedCheck.fn(ctx) as ValidationCheckResult;
    expect(result.passed).toBe(false);
    expect(result.severity).toBe("error");
    expect(result.message).toMatch(/no policy selected/i);
  });

  it("fails when portfolioName is empty string", () => {
    const ctx = makeContext({ scenario: makeScenario({ portfolioName: "", policyType: null }) });
    const result = portfolioSelectedCheck.fn(ctx) as ValidationCheckResult;
    expect(result.passed).toBe(false);
  });

  it("fails when scenario is null", () => {
    const ctx = makeContext({ scenario: null });
    const result = portfolioSelectedCheck.fn(ctx) as ValidationCheckResult;
    expect(result.passed).toBe(false);
  });
});

// ============================================================================
// populationSelectedCheck
// ============================================================================

describe("populationSelectedCheck", () => {
  it("passes when populationIds has at least one entry", () => {
    const ctx = makeContext({ scenario: makeScenario({ populationIds: ["fr-2024"] }) });
    const result = populationSelectedCheck.fn(ctx) as ValidationCheckResult;
    expect(result.passed).toBe(true);
  });

  it("fails when populationIds is empty", () => {
    const ctx = makeContext({ scenario: makeScenario({ populationIds: [] }) });
    const result = populationSelectedCheck.fn(ctx) as ValidationCheckResult;
    expect(result.passed).toBe(false);
    expect(result.severity).toBe("error");
  });

  it("fails when scenario is null", () => {
    const ctx = makeContext();
    const result = populationSelectedCheck.fn(ctx) as ValidationCheckResult;
    expect(result.passed).toBe(false);
  });
});

// ============================================================================
// timeHorizonValidCheck
// ============================================================================

describe("timeHorizonValidCheck", () => {
  it("passes for valid range (startYear < endYear, ≤50 years)", () => {
    const ctx = makeContext({ scenario: makeScenario({ engineConfig: { startYear: 2025, endYear: 2030, seed: null} }) });
    const result = timeHorizonValidCheck.fn(ctx) as ValidationCheckResult;
    expect(result.passed).toBe(true);
  });

  it("fails when startYear >= endYear", () => {
    const ctx = makeContext({ scenario: makeScenario({ engineConfig: { startYear: 2030, endYear: 2025, seed: null} }) });
    const result = timeHorizonValidCheck.fn(ctx) as ValidationCheckResult;
    expect(result.passed).toBe(false);
    expect(result.message).toMatch(/end year/i);
  });

  it("fails when startYear === endYear", () => {
    const ctx = makeContext({ scenario: makeScenario({ engineConfig: { startYear: 2025, endYear: 2025, seed: null} }) });
    const result = timeHorizonValidCheck.fn(ctx) as ValidationCheckResult;
    expect(result.passed).toBe(false);
  });

  it("fails when range exceeds 50 years", () => {
    const ctx = makeContext({ scenario: makeScenario({ engineConfig: { startYear: 2025, endYear: 2080, seed: null} }) });
    const result = timeHorizonValidCheck.fn(ctx) as ValidationCheckResult;
    expect(result.passed).toBe(false);
    expect(result.message).toMatch(/50/);
  });

  it("passes for exactly 50 years", () => {
    const ctx = makeContext({ scenario: makeScenario({ engineConfig: { startYear: 2025, endYear: 2075, seed: null} }) });
    const result = timeHorizonValidCheck.fn(ctx) as ValidationCheckResult;
    expect(result.passed).toBe(true);
  });
});

// ============================================================================
// investmentDecisionsCheck
// ============================================================================

describe("investmentDecisionsCheck", () => {
  const described = { available: true, why: null, first_year: 2023, parameters: [], assumptions: [] };
  const check = (startYear: number, investment: ValidationContext["investment"], investmentDecisions = true) =>
    investmentDecisionsCheck.fn(makeContext({
      investment,
      scenario: makeScenario({ engineConfig: { startYear, endYear: 2030, seed: null, investmentDecisions } }),
    }));

  it("asks nothing when investment decisions are off", () => {
    expect(check(2022, described, false)).toMatchObject({ passed: true });
    expect(investmentDecisionsCheck.fn(makeContext({ investment: described }))).toMatchObject({ passed: true });
  });

  it("passes from the first year on, and blocks the years before", () => {
    expect(check(2023, described)).toMatchObject({ passed: true });
    expect(check(2022, described)).toMatchObject({
      passed: false, severity: "error", message: expect.stringContaining("2023"),
    });
  });

  it("blocks a population that does not describe equipment, with the reason of the server", () => {
    const investment = { ...described, available: false, why: "No cars here.", first_year: null };
    expect(check(2026, investment)).toMatchObject({ passed: false, message: "No cars here." });
  });

  it("does not block when the server does not answer", () => {
    expect(check(2026, null)).toMatchObject({ passed: true });
  });
});

// ============================================================================
// groupColumnsCheck
// ============================================================================

describe("groupColumnsCheck", () => {
  const groupColumns = { rows: 10, columns: [{ name: "tenure", meaning: "Owner or tenant", values: ["owner"] }] };
  const check = (keep: string, groupBy: string[], known: ValidationContext["groupColumns"] = groupColumns) =>
    groupColumnsCheck.fn(makeContext({
      groupColumns: known,
      scenario: makeScenario({ engineConfig: { startYear: 2026, endYear: 2030, seed: null, keep, groupBy } }),
    }));

  it("blocks a column that the population does not have, before the run", () => {
    expect(check("groups", ["tenure"])).toMatchObject({ passed: true });
    expect(check("groups", ["tenure", "cars"])).toMatchObject({
      passed: false, severity: "error", message: "This population has no column cars to group the results by",
    });
  });

  it("asks nothing when every household is kept, or when the columns are not known", () => {
    expect(check("households", ["cars"])).toMatchObject({ passed: true });
    expect(check("groups", ["cars"], null)).toMatchObject({ passed: true });
  });
});

// ============================================================================
// memoryPreflightCheck
// ============================================================================

describe("memoryPreflightCheck", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("passes when should_warn is false", async () => {
    vi.mocked(checkMemory).mockResolvedValueOnce({
      should_warn: false,
      estimated_gb: 2.0,
      available_gb: 16.0,
      message: "",
    });
    const ctx = makeContext({ scenario: makeScenario() });
    const result = await memoryPreflightCheck.fn(ctx);
    expect(result.passed).toBe(true);
    expect(checkMemory).toHaveBeenCalledWith({
      template_name: "carbon-tax",
      start_year: 2025,
      end_year: 2030,
      population_id: "made-up-100",
    });
  });

  it("fails when should_warn is true", async () => {
    vi.mocked(checkMemory).mockResolvedValueOnce({
      should_warn: true,
      estimated_gb: 14.0,
      available_gb: 16.0,
      message: "Estimated memory may be insufficient",
    });
    const ctx = makeContext({ scenario: makeScenario() });
    const result = await memoryPreflightCheck.fn(ctx);
    expect(result.passed).toBe(false);
    expect(result.message).toBe("Estimated memory may be insufficient");
    expect(result.severity).toBe("error");
  });

  it("returns passed:true on API error (graceful degradation)", async () => {
    vi.mocked(checkMemory).mockRejectedValueOnce(new Error("Network error"));
    const ctx = makeContext({ scenario: makeScenario() });
    const result = await memoryPreflightCheck.fn(ctx);
    expect(result.passed).toBe(true);
    expect(result.message).toBe("");
  });

  it("returns passed:true when scenario is null", async () => {
    const ctx = makeContext({ scenario: null });
    const result = await memoryPreflightCheck.fn(ctx);
    expect(result.passed).toBe(true);
    expect(checkMemory).not.toHaveBeenCalled();
  });
});
