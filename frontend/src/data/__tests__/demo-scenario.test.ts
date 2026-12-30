// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Unit tests for the demo scenario factory.
 * Story 20.2 — Task 1.4, Task 7.1.
 */

import { describe, expect, it } from "vitest";

import {
  createDemoScenario,
  createFullDemoScenario,
  DEMO_POPULATION_ID,
  DEMO_SCENARIO_ID,
  DEMO_TEMPLATE_ID,
} from "@/data/demo-scenario";

describe("createDemoScenario", () => {
  it("returns a WorkspaceScenario with id === DEMO_SCENARIO_ID", () => {
    const scenario = createDemoScenario();
    expect(scenario.id).toBe(DEMO_SCENARIO_ID);
  });

  it("covers 2026 to 2030, the years for which the template has rates", () => {
    const { engineConfig } = createDemoScenario();
    expect(engineConfig.startYear).toBe(2026);
    expect(engineConfig.endYear).toBe(2030);
  });

  it("satisfies startYear < endYear", () => {
    const { engineConfig } = createDemoScenario();
    expect(engineConfig.startYear).toBeLessThan(engineConfig.endYear);
  });

  it("populationIds is EMPTY (Story 27.6: not pre-filled)", () => {
    const scenario = createDemoScenario();
    expect(scenario.populationIds).toEqual([]);
  });

  it("policyType is the template that the runner sends to the server", () => {
    const scenario = createDemoScenario();
    expect(scenario.policyType).toBe(DEMO_TEMPLATE_ID);
  });

  it("status is 'ready'", () => {
    const scenario = createDemoScenario();
    expect(scenario.status).toBe("ready");
  });

  it("all required fields are defined", () => {
    const scenario = createDemoScenario();
    expect(scenario.id).toBeDefined();
    expect(scenario.name).toBeDefined();
    expect(scenario.version).toBeDefined();
    expect(scenario.status).toBeDefined();
    expect(scenario.engineConfig).toBeDefined();
    expect(scenario.populationIds).toBeDefined();
    expect(scenario.policyType).toBeDefined();
  });

  it("portfolioName is null (template-based run, no portfolio required)", () => {
    const scenario = createDemoScenario();
    expect(scenario.portfolioName).toBeNull();
  });

  it("lastRunId is null on fresh demo scenario", () => {
    const scenario = createDemoScenario();
    expect(scenario.lastRunId).toBeNull();
  });

  it("seed is 42 (deterministic)", () => {
    const { engineConfig } = createDemoScenario();
    expect(engineConfig.seed).toBe(42);
  });

  it("returns a new object on each call (not a shared reference)", () => {
    const a = createDemoScenario();
    const b = createDemoScenario();
    expect(a).not.toBe(b);
  });
});

// ============================================================================
// Story 27.6: Demo scenario changes — not started state
// ============================================================================

describe("createDemoScenario - Story 27.6 changes", () => {
  it("populationIds is EMPTY array (not pre-filled)", () => {
    const scenario = createDemoScenario();
    expect(scenario.populationIds).toEqual([]);
  });

  it("stageTouched is EMPTY object (no stages pre-touched)", () => {
    const scenario = createDemoScenario();
    expect(scenario.stageTouched).toEqual({});
  });

  it("all other fields remain valid for demo scenario", () => {
    const scenario = createDemoScenario();
    expect(scenario.id).toBe(DEMO_SCENARIO_ID);
    expect(scenario.policyType).toBe(DEMO_TEMPLATE_ID);
    expect(scenario.portfolioName).toBeNull();
    expect(scenario.lastRunId).toBeNull();
  });
});

describe("createFullDemoScenario", () => {
  it("pre-selects the demo population, without investment decisions", () => {
    const scenario = createFullDemoScenario();
    expect(scenario.populationIds).toEqual([DEMO_POPULATION_ID]);
    expect(scenario.engineConfig.investmentDecisions).toBeUndefined();
  });

  it("marks only the pre-filled stages as touched", () => {
    const scenario = createFullDemoScenario();
    expect(scenario.stageTouched).toEqual({
      population: true,
      engine: true,
    });
  });

  it("does not fabricate a saved policy set or run history", () => {
    const scenario = createFullDemoScenario();
    expect(scenario.portfolioName).toBeNull();
    expect(scenario.lastRunId).toBeNull();
  });
});

describe("constants", () => {
  it("DEMO_SCENARIO_ID is a non-empty string", () => {
    expect(typeof DEMO_SCENARIO_ID).toBe("string");
    expect(DEMO_SCENARIO_ID.length).toBeGreaterThan(0);
  });

  it("DEMO_TEMPLATE_ID is a template shipped with the server", () => {
    // tests/acceptance/test_screen_requests.py runs this template on the real server.
    expect(DEMO_TEMPLATE_ID).toBe("carbon-tax-flat-lump-sum-dividend");
  });

  it("DEMO_POPULATION_ID is 'fr-deciles-2017'", () => {
    expect(DEMO_POPULATION_ID).toBe("fr-deciles-2017");
  });
});
