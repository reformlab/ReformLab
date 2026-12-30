// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The whole application, from the password to a run, with the answers of the server given by address. */

import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "@/App";
import type { PopulationLibraryItem, ResultListItem, RunResponse } from "@/api/types";
import { AppProvider } from "@/contexts/AppContext";
import { createDemoScenario } from "@/data/demo-scenario";
import { HAS_LAUNCHED_KEY, SCENARIO_STORAGE_KEY, STAGE_STORAGE_KEY } from "@/hooks/useScenarioPersistence";
import type { WorkspaceScenario } from "@/types/workspace";

import { mockResultListItem } from "./workflows/helpers";

const POPULATION: PopulationLibraryItem = {
  id: "fr-deciles-2017",
  name: "French households",
  households: 10,
  source: "INSEE",
  year: 2017,
  origin: "built-in",
  canonical_origin: "synthetic-public",
  access_mode: "bundled",
  trust_status: "exploratory",
  column_count: 5,
  created_date: null,
};
const RUN: RunResponse = {
  run_id: "run-1",
  success: true,
  scenario_id: "demo",
  years: [2026],
  row_count: 10,
  manifest_id: "manifest-1",
};

let results: ResultListItem[] = [];
let sent: Record<string, unknown>[] = [];

/** What the server answers. An address that is not here gets a 404, as an old server would give. */
const answers: Record<string, () => unknown> = {
  "/api/auth/login": () => ({ token: "token" }),
  "/api/populations": () => ({ populations: [POPULATION] }),
  "/api/templates": () => ({ templates: [] }),
  "/api/categories": () => [],
  "/api/portfolios": () => [],
  "/api/results": () => results,
  "/api/data-fusion/sources": () => ({ sources: {} }),
  "/api/data-fusion/merge-methods": () => ({ methods: [] }),
  "/api/runs": () => RUN,
};

/** Open the page as a user who comes back to a scenario, or for the first time without one. */
async function open(address = "", saved?: { stage: string; scenario?: Partial<WorkspaceScenario> }) {
  if (saved) {
    localStorage.setItem(HAS_LAUNCHED_KEY, "true");
    localStorage.setItem(STAGE_STORAGE_KEY, saved.stage);
    localStorage.setItem(SCENARIO_STORAGE_KEY, JSON.stringify({ ...createDemoScenario(), ...saved.scenario }));
  }
  window.location.hash = address;
  render(<AppProvider><App /></AppProvider>);
  await userEvent.type(screen.getByPlaceholderText(/password/i), "secret");
  await userEvent.click(screen.getByRole("button", { name: /enter/i }));
  await screen.findByAltText("ReformLab");
}

const go = (address: string) =>
  act(async () => {
    window.location.hash = address;
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
const scenario = () => JSON.parse(localStorage.getItem(SCENARIO_STORAGE_KEY)!) as WorkspaceScenario;
const runButton = () => screen.findByRole("button", { name: /run simulation/i });

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
  window.innerWidth = 1600;
  results = [];
  sent = [];
  vi.stubGlobal("fetch", vi.fn((address: string, options?: RequestInit) => {
    if (address === "/api/runs") sent.push(JSON.parse(options!.body as string) as Record<string, unknown>);
    const answer = answers[address];
    return Promise.resolve(answer ? Response.json(answer()) : Response.json({ detail: "None" }, { status: 404 }));
  }));
});
afterEach(() => { vi.unstubAllGlobals(); });

describe("the addresses of the screens", () => {
  const SCREENS: [string, RegExp][] = [
    ["#policies", /policy templates/i],
    ["#population", /population library/i],
    ["#population/data-fusion", /data fusion workbench/i],
    ["#engine", /scenario configuration/i],
    ["#results", /results\/overview/i],
    ["#results/runner", /results\/runner/i],
    ["#results/comparison", /results\/comparison/i],
    ["#not-a-screen", /policy templates/i],
    ["#results/not-a-screen", /results\/overview/i],
  ];

  it("each open their screen, even one that does not exist", async () => {
    await open();
    for (const [address, text] of SCREENS) {
      await go(address);
      await waitFor(() => { expect(document.body).toHaveTextContent(text); });
    }
  });

  it.each([undefined, { stage: "results" }])("are followed when the page is opened with one", async (saved) => {
    await open("#results/comparison", saved);

    expect(await screen.findByRole("button", { name: /^compare \d/i })).toBeInTheDocument();
    expect(window.location.hash).toBe("#results/comparison");
  });

  it("are the four steps of the navigation, each with its screens", async () => {
    await open();
    const steps = within(screen.getByRole("navigation", { name: /workflow navigation/i }));
    for (const step of ["Policy", "Scenario", "Run / Results / Compare"]) {
      expect(steps.getAllByText(step).length).toBeGreaterThan(0);
    }

    await userEvent.click(steps.getByRole("button", { name: /^population$/i }));
    await userEvent.click(await screen.findByTestId("substep-population-inspect"));

    expect(window.location.hash).toBe("#population/inspect");
  });
});

describe("a scenario", () => {
  it("is the demo at the first visit, ready once its population is chosen", async () => {
    await open();

    await waitFor(() => { expect(window.location.hash).toBe("#results/runner"); });
    expect(scenario().name).toBe(createDemoScenario().name);
    expect(await runButton()).toBeDisabled();
    expect(screen.getByText("no population selected")).toBeInTheDocument();

    await userEvent.click(await screen.findByRole("button", { name: /try the demo/i }));
    await userEvent.click(await runButton());

    const { startYear, endYear, seed } = createDemoScenario().engineConfig;
    expect(sent).toEqual([
      expect.objectContaining({
        template_name: "carbon-tax-flat-lump-sum-dividend",
        population_id: "fr-deciles-2017",
        start_year: startYear,
        end_year: endYear,
        seed,
      }),
    ]);
    await waitFor(() => { expect(scenario().lastRunId).toBe("run-1"); });
  });

  it("is found again at the next visit, at the same step", async () => {
    await open("", { stage: "engine", scenario: { name: "Mine", populationIds: [POPULATION.id], stageTouched: { population: true } } });

    await waitFor(() => { expect(window.location.hash).toBe("#engine"); });
    expect(scenario()).toMatchObject({ name: "Mine", populationIds: [POPULATION.id] });
    expect(screen.getByTestId("step-indicator-population")).toHaveClass("bg-emerald-500");
  });

  it("is the demo again when what was saved cannot be read", async () => {
    localStorage.setItem(HAS_LAUNCHED_KEY, "true");
    localStorage.setItem(SCENARIO_STORAGE_KEY, "invalid{");
    await open();

    await waitFor(() => { expect(scenario().name).toBe(createDemoScenario().name); });
  });

  it("runs with the policy set and the population of the scenario", async () => {
    await open("", { stage: "engine", scenario: { portfolioName: "my-taxes", populationIds: [POPULATION.id] } });

    await userEvent.click(await runButton());
    await waitFor(() => { expect(window.location.hash).toBe("#results/runner"); });
    await userEvent.click(await runButton());

    expect(sent).toEqual([
      expect.objectContaining({ portfolio_name: "my-taxes", population_id: POPULATION.id }),
    ]);
  });

  it("cannot be run without a population", async () => {
    await open("", { stage: "engine", scenario: { portfolioName: "my-taxes", populationIds: [] } });
    expect(await runButton()).toBeDisabled();
  });

  it("can be replaced by the demo from the top bar", async () => {
    await open("", { stage: "engine", scenario: { name: "Mine" } });
    await userEvent.click(screen.getByRole("button", { name: /switch scenario/i }));
    await userEvent.click(await screen.findByText("Demo Scenario"));

    await waitFor(() => { expect(window.location.hash).toBe("#results/runner"); });
    expect(scenario().name).toBe(createDemoScenario().name);
  });
});

it("offers the runs of the server for comparison", async () => {
  results = [mockResultListItem({ run_id: "run-9", portfolio_name: "my-taxes" })];
  await open("#results/comparison");
  expect(await screen.findAllByText(/my-taxes/)).not.toHaveLength(0);
});

it("has one layout for phones and one for computers", async () => {
  window.innerWidth = 375;
  await open();

  expect(document.querySelector("[data-panel-group-direction='horizontal']")).toBeNull();
  expect(screen.getAllByText("ReformLab").length).toBeGreaterThan(0);
});
