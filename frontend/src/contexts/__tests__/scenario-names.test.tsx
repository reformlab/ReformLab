// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** A scenario is named after its policies and population, until the user gives it a name. */

import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { setAuthToken } from "@/api/client";
import { AppProvider, useAppState } from "@/contexts/AppContext";
import { createDemoScenario } from "@/data/demo-scenario";
import type { WorkspaceScenario } from "@/types/workspace";

const POPULATIONS = [{ id: "fr-2024", name: "FR Synthetic 2024" }, { id: "fr-2023", name: "FR Household 2023" }];

/** The state of the application once the user is in and works on this scenario. */
async function open(scenario: Partial<WorkspaceScenario>) {
  const { result } = renderHook(useAppState, { wrapper: AppProvider });
  await waitFor(() => { expect(result.current.populations).toHaveLength(2); });
  act(() => { result.current.setActiveScenario({ ...createDemoScenario(), id: "mine", ...scenario }); });
  await waitFor(() => { expect(result.current.activeScenario?.id).toBe("mine"); });
  return {
    change: (action: (state: ReturnType<typeof useAppState>) => void) =>
      act(async () => { action(result.current); }),
    state: () => result.current,
    name: () => result.current.activeScenario?.name,
  };
}

beforeEach(() => {
  localStorage.clear();
  setAuthToken("token");
  vi.stubGlobal("fetch", vi.fn((address: string) => Promise.resolve(
    address === "/api/populations"
      ? Response.json({ populations: POPULATIONS })
      : Response.json({ detail: "None" }, { status: 404 }),
  )));
});
afterEach(() => { vi.unstubAllGlobals(); });

it("a new scenario keeps nothing of the policies chosen before", async () => {
  const app = await open({ name: "Mine" });
  await app.change((state) => { state.setSelectedPortfolioName("My taxes"); });
  await app.change((state) => { state.createNewScenario(); });

  expect(app.state().selectedPortfolioName).toBeNull();
  expect(app.name()).toContain("Untitled");
  expect(app.state().activeScenario?.engineConfig).toMatchObject({ startYear: 2026, endYear: 2031 });
});

it("a copy is named after its original", async () => {
  const app = await open({ name: "Mine" });
  await app.change((state) => { state.updateScenarioField("name", "Mine too"); });
  await app.change((state) => { state.setSelectedPortfolioName("My taxes"); });
  await app.change((state) => { state.cloneCurrentScenario(); });

  expect(app.name()).toBe("Mine too (copy)");
  expect(app.state().selectedPortfolioName).toBeNull();
});

it("a name given by the user stays with another population, not with other policies", async () => {
  const app = await open({ populationIds: ["fr-2024"], portfolioName: "Taxes A" });
  await app.change((state) => { state.setSelectedPopulationId("fr-2024"); });
  await app.change((state) => { state.updateScenarioField("name", "Mine"); });

  await app.change((state) => { state.setSelectedPopulationId("fr-2023"); });
  expect(app.name()).toBe("Mine");

  await app.change((state) => {
    state.updateScenarioField("portfolioName", "Taxes B");
    state.setSelectedPortfolioName("Taxes B");
  });
  expect(app.name()).toBe("Taxes B (FR Household 2023)");
});

it("the population chosen by default changes no name, one chosen by the user does", async () => {
  const app = await open({ name: "Mine", populationIds: [], policyType: "carbon-tax" });
  await waitFor(() => { expect(app.state().selectedPopulationId).toBe("fr-deciles-2017"); });
  expect(app.name()).toBe("Mine");

  await app.change((state) => { state.setSelectedPopulationId("fr-2023"); });
  expect(app.name()).toBe("Untitled (FR Household 2023)");
});
