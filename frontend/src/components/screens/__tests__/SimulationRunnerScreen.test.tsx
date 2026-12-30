// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Tests for SimulationRunnerScreen. */

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

// Mock the API modules so no real HTTP calls are made
vi.mock("@/api/runs", () => ({
  runScenario: vi.fn().mockResolvedValue({
    run_id: "test-run-001",
    success: true,
    scenario_id: "scenario-001",
    years: [2025],
    row_count: 1000,
    manifest_id: "manifest-001",
  }),
}));

vi.mock("@/api/results", () => ({
  listResults: vi.fn().mockResolvedValue([]),
  getResult: vi.fn().mockResolvedValue({
    run_id: "test-run-001",
    timestamp: "2026-03-07T22:00:00Z",
    run_kind: "scenario",
    start_year: 2025,
    end_year: 2025,
    population_id: "made-up-100",
    seed: 42,
    row_count: 1000,
    status: "completed",
    data_available: true,
    template_name: "carbon_tax",
    policy_type: "carbon_tax",
    portfolio_name: null,
    manifest_id: "manifest-001",
    scenario_id: "scenario-001",
    adapter_version: "1.0.0",
    started_at: "2026-03-07T22:00:00Z",
    finished_at: "2026-03-07T22:00:01Z",
    columns: null,
    column_count: null,
  }),
  deleteResult: vi.fn().mockResolvedValue(undefined),
}));

const state = vi.hoisted(() => ({ unsavedPolicies: null as unknown, kept: {} }));
// Mock AppContext
vi.mock("@/contexts/AppContext", () => ({
  useAppState: () => ({
    activeScenario: {
      id: "scenario-001",
      name: "Carbon Tax 50€/t",
      version: "1.0",
      status: "ready",
      isBaseline: false,
      baselineRef: null,
      portfolioName: "carbon-50",
      unsavedPolicies: state.unsavedPolicies,
      populationIds: ["made-up-100"],
      engineConfig: {
        startYear: 2025,
        endYear: 2030,
        seed: 42,
        ...state.kept,
      },
      policyType: "carbon_tax",
      lastRunId: null,
    },
    refetchResults: vi.fn(() => Promise.resolve()),
    templates: [],
    updateScenarioField: vi.fn(),
  }),
  AppProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

import { runScenario } from "@/api/runs";
import { SimulationRunnerScreen } from "@/components/screens/SimulationRunnerScreen";

describe("SimulationRunnerScreen", () => {
  afterEach(() => { state.unsavedPolicies = null; state.kept = {}; });

  const entry = {
    instanceId: "one",
    templateId: "flat-tax",
    name: "Flat tax",
    policy_type: "carbon_tax",
    parameters: { redistribution: "none" },
    rateSchedule: { "2026": 100 },
  };

  it("simulates the policies as composed, without saving them", async () => {
    state.unsavedPolicies = [entry];
    render(<SimulationRunnerScreen onCancel={vi.fn()} />);

    expect(screen.getByText("carbon-50 (modified)")).toBeInTheDocument();
    expect(screen.getByText(/as step 1 shows them: Flat tax. They are not saved/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /run simulation/i }));

    const request = vi.mocked(runScenario).mock.lastCall![0];
    expect(request).toMatchObject({ portfolio_name: "carbon-50 (modified)" });
    expect(request.template_name).toBeUndefined();
    expect(request.policies).toEqual([
      expect.objectContaining({
        name: "Flat tax",
        policy_type: "carbon_tax",
        rate_schedule: { "2026": 100 },
        extra_params: { redistribution: "none" },
      }),
    ]);
  });

  it("simulates the saved policy set when nothing was changed", () => {
    render(<SimulationRunnerScreen onCancel={vi.fn()} />);
    expect(screen.getByText("carbon-50")).toBeInTheDocument();
    expect(screen.queryByText(/not saved/)).not.toBeInTheDocument();
  });

  it("has nothing to simulate when every policy was removed", () => {
    state.unsavedPolicies = [];
    render(<SimulationRunnerScreen onCancel={vi.fn()} />);
    expect(screen.getByText("no policy selected")).toBeInTheDocument();
  });

  describe("pre-run configure view", () => {
    const onCancel = vi.fn();

    it("renders the configure sub-view by default", () => {
      const { container } = render(<SimulationRunnerScreen onCancel={onCancel} />);
      // Should show run configuration heading
      expect(container.textContent).toContain("Run Simulation");
      // Should show scenario summary
      expect(container.textContent).toContain("Scenario");
    });

    it("says what the effects are compared with, and asks the server for it", async () => {
      render(<SimulationRunnerScreen onCancel={onCancel} />);
      expect(screen.getByText("today's law")).toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: /start|run simulation/i }));
      expect(runScenario).toHaveBeenCalledWith(
        expect.objectContaining({ portfolio_name: "carbon-50", compare_with: "current_law" }),
      );
    });

    it("asks the server to keep every household, or only the groups chosen", async () => {
      const { unmount } = render(<SimulationRunnerScreen onCancel={onCancel} />);
      expect(screen.getByText("Every household")).toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: /start|run simulation/i }));
      expect(runScenario).toHaveBeenLastCalledWith(expect.objectContaining({ keep: "households", group_by: [] }));
      unmount();

      state.kept = { keep: "groups", groupBy: ["tenure"] };
      render(<SimulationRunnerScreen onCancel={onCancel} />);
      expect(screen.getByText("Groups only: tenth, tenure")).toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: /start|run simulation/i }));
      expect(runScenario).toHaveBeenLastCalledWith(expect.objectContaining({ keep: "groups", group_by: ["tenure"] }));
    });

    it("calls onCancel when cancel button clicked", async () => {
      const user = userEvent.setup();
      render(<SimulationRunnerScreen onCancel={onCancel} />);
      // Find cancel button by text content
      const cancelButton = screen.getByRole("button", { name: /cancel/i });
      expect(cancelButton).toBeInTheDocument();
      await user.click(cancelButton);
      expect(onCancel).toHaveBeenCalledTimes(1);
    });
  });
});
