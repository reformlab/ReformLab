// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Unit tests for EngineStageScreen.
 *
 * Tests:
 * - Engine configuration form (time horizon, population, seed)
 * - Scenario save and clone toolbar actions
 * - Cross-stage validation gate displayed in right panel
 * - Run button state depends on validation
 */

import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

// ============================================================================
// Mocks
// ============================================================================

vi.mock("@/contexts/AppContext", () => ({
  useAppState: vi.fn(),
}));

vi.mock("@/api/runs", () => ({
  checkMemory: vi.fn().mockResolvedValue({
    should_warn: false,
    estimated_gb: 2.0,
    available_gb: 16.0,
    message: "",
  }),
  getGroupColumns: vi.fn().mockResolvedValue({
    rows: 400_000,
    columns: [
      { name: "tenure", meaning: "Owner or tenant", values: ["owner", "tenant", null] },
      { name: "cars", meaning: "Number of cars", values: [0, 1, 2] },
      { name: "zone", meaning: "", values: ["a", "b"] },
      { name: "persons", meaning: "Number of persons", values: [1, 2, 3, 4, 5, 6, 7] },
    ],
  }),
}));

vi.mock("@/api/populations", () => ({
  getInvestmentDecisions: vi.fn().mockResolvedValue({
    available: true, why: null, first_year: 2023, parameters: [], assumptions: [],
  }),
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

// ============================================================================
// Imports after mocks
// ============================================================================

import { useAppState } from "@/contexts/AppContext";
import { EngineStageScreen } from "@/components/screens/EngineStageScreen";
import type { WorkspaceScenario } from "@/types/workspace";
import { mockPopulation } from "@/__tests__/mock-library";

// ============================================================================
// Helpers
// ============================================================================

function makeScenario(overrides: Partial<WorkspaceScenario> = {}): WorkspaceScenario {
  return {
    id: "test-id",
    name: "Test Scenario",
    version: "1.0",
    status: "draft",
    isBaseline: false,
    baselineRef: null,
    portfolioName: "Test Portfolio",
    populationIds: ["made-up-100"],
    engineConfig: {
      startYear: 2025,
      endYear: 2030,
      seed: null,
    },
    policyType: "carbon-tax",
    lastRunId: null,
    ...overrides,
  };
}

const mockUpdateScenarioField = vi.fn();
const mockNavigateTo = vi.fn();
const mockSaveCurrentScenario = vi.fn();
const mockCloneCurrentScenario = vi.fn();
const mockSetSelectedPopulationId = vi.fn();
const mockCreateNewScenario = vi.fn();

function makeDefaultAppState(overrides: Partial<ReturnType<typeof useAppState>> = {}) {
  return {
    activeScenario: makeScenario(),
    populations: [
      mockPopulation({ id: "made-up-100", name: "FR 2024" }),
    ],
    portfolios: [{ name: "Test Portfolio", description: "", version_id: "v1", policy_count: 1 }],
    updateScenarioField: mockUpdateScenarioField,
    navigateTo: mockNavigateTo,
    saveCurrentScenario: mockSaveCurrentScenario,
    cloneCurrentScenario: mockCloneCurrentScenario,
    setSelectedPopulationId: mockSetSelectedPopulationId,
    createNewScenario: mockCreateNewScenario,
    // Misc required
    isAuthenticated: true,
    authLoading: false,
    authenticate: vi.fn(),
    logout: vi.fn(),
    activeStage: "engine" as const,
    activeSubView: null,
    setActiveScenario: vi.fn(),
    savedScenarios: [],
    loadSavedScenario: vi.fn(),
    resetToDemo: vi.fn(),
    templates: [],
    selectedPopulationId: "",
    populationsLoading: false,
    refetchPopulations: vi.fn(),
    refetchPortfolios: vi.fn(),
    results: [],
    refetchResults: vi.fn(),
    setSelectedPortfolioName: vi.fn(),
    apiConnected: false,
    ...overrides,
  };
}

function renderScreen(overrides: Partial<ReturnType<typeof useAppState>> = {}) {
  vi.mocked(useAppState).mockReturnValue(
    makeDefaultAppState(overrides) as ReturnType<typeof useAppState>,
  );
  return render(<EngineStageScreen />);
}

// ============================================================================
// Setup
// ============================================================================

beforeEach(() => {
  vi.clearAllMocks();
});

// ============================================================================
// Tests
// ============================================================================

describe("EngineStageScreen", () => {
  describe("Engine configuration form", () => {
    it("renders 'Engine Configuration' heading", () => {
      renderScreen();
      expect(screen.getByRole("heading", { name: /scenario configuration/i })).toBeInTheDocument();
    });

    it("renders time horizon inputs with values from activeScenario.engineConfig", () => {
      renderScreen();
      const startInput = screen.getByRole("spinbutton", { name: /start year/i });
      const endInput = screen.getByRole("spinbutton", { name: /end year/i });
      expect(startInput).toHaveValue(2025);
      expect(endInput).toHaveValue(2030);
    });

    it("counts the first and the last year simulated", () => {
      renderScreen(); // 2025 to 2030
      expect(screen.getByText("6 years simulated")).toBeInTheDocument();
    });

    it("shows 'End year must be after start year' error when startYear >= endYear", () => {
      renderScreen({
        activeScenario: makeScenario({
          engineConfig: {
            startYear: 2030,
            endYear: 2025,
            seed: null,
          },
        }),
      });
      expect(screen.getByText(/end year must be after start year/i)).toBeInTheDocument();
    });

    it("start year input change calls updateScenarioField", () => {
      renderScreen();
      const input = screen.getByRole("spinbutton", { name: /start year/i });
      fireEvent.change(input, { target: { value: "2026" } });
      expect(mockUpdateScenarioField).toHaveBeenCalledWith(
        "engineConfig",
        expect.objectContaining({ startYear: 2026 }),
      );
    });

    it("end year input change calls updateScenarioField", () => {
      renderScreen();
      const input = screen.getByRole("spinbutton", { name: /end year/i });
      fireEvent.change(input, { target: { value: "2035" } });
      expect(mockUpdateScenarioField).toHaveBeenCalledWith(
        "engineConfig",
        expect.objectContaining({ endYear: 2035 }),
      );
    });

    it("population dropdown lists all populations from AppContext", () => {
      renderScreen();
      expect(screen.getByRole("option", { name: /fr 2024/i })).toBeInTheDocument();
    });

    it("selecting population calls updateScenarioField and setSelectedPopulationId", async () => {
      renderScreen({
        populations: [
          mockPopulation({ id: "made-up-100", name: "FR 2024" }),
          mockPopulation({ id: "made-up-20", name: "Twenty made-up households" }),
        ],
      });
      const select = screen.getByRole("combobox", { name: "Population" });
      fireEvent.change(select, { target: { value: "made-up-20" } });
      expect(mockUpdateScenarioField).toHaveBeenCalledWith("populationIds", ["made-up-20"]);
      expect(mockSetSelectedPopulationId).toHaveBeenCalledWith("made-up-20");
    });

    it("compares with today's law unless the user chooses no carbon tax", () => {
      renderScreen();
      const select = screen.getByRole("combobox", { name: "Effects compared with" });
      expect(select).toHaveValue("current_law");
      fireEvent.change(select, { target: { value: "no_carbon_tax" } });
      expect(mockUpdateScenarioField).toHaveBeenCalledWith(
        "engineConfig",
        expect.objectContaining({ compareWith: "no_carbon_tax", startYear: 2025 }),
      );
    });

    it("turns investment decisions on when the population describes equipment", async () => {
      const user = userEvent.setup();
      renderScreen();
      const choice = screen.getByRole("checkbox", { name: /let households buy cars/i });
      await waitFor(() => { expect(choice).toBeEnabled(); });
      await user.click(choice);
      expect(mockUpdateScenarioField).toHaveBeenCalledWith(
        "engineConfig",
        expect.objectContaining({ investmentDecisions: true, startYear: 2025 }),
      );
    });

    it("keeps every household unless the user chooses groups", async () => {
      const user = userEvent.setup();
      renderScreen();
      expect(screen.getByRole("radio", { name: "Keep every household" })).toBeChecked();
      expect(await screen.findByText("400,000 rows per year, about 48 MB to 120 MB on disk")).toBeInTheDocument();
      expect(screen.queryByRole("checkbox", { name: "Owner or tenant" })).not.toBeInTheDocument();
      await user.click(screen.getByRole("radio", { name: "Keep groups only" }));
      expect(mockUpdateScenarioField).toHaveBeenCalledWith(
        "engineConfig", expect.objectContaining({ keep: "groups", groupBy: [], startYear: 2025 }),
      );
    });

    it("lists the columns to group by in plain words, three at most", async () => {
      const user = userEvent.setup();
      const keeping = (groupBy: string[]) => ({
        activeScenario: makeScenario({ engineConfig: { startYear: 2025, endYear: 2030, seed: null, keep: "groups", groupBy } }),
      });
      const { unmount } = renderScreen(keeping(["tenure"]));
      expect(await screen.findByRole("checkbox", { name: "Owner or tenant" })).toBeChecked();
      expect(screen.getByText("tenure: owner, tenant, empty")).toBeInTheDocument();
      expect(screen.getByText("persons: 1, 2, 3, 4, 5, 6… (7 values)")).toBeInTheDocument();
      expect(screen.getByText("At most 30 rows per year, less than 1 MB on disk")).toBeInTheDocument();
      // No known meaning: its name is all there is to show
      await user.click(screen.getByRole("checkbox", { name: "zone" }));
      expect(mockUpdateScenarioField).toHaveBeenCalledWith(
        "engineConfig", expect.objectContaining({ keep: "groups", groupBy: ["tenure", "zone"] }),
      );
      unmount();

      renderScreen(keeping(["tenure", "cars", "zone"]));
      expect(await screen.findByRole("checkbox", { name: "Number of persons" })).toBeDisabled();
      expect(screen.getByRole("checkbox", { name: "zone" })).toBeEnabled();
    });

    it("says which chosen column the population lacks, and lets the user untick it", async () => {
      const user = userEvent.setup();
      renderScreen({
        activeScenario: makeScenario({
          engineConfig: { startYear: 2025, endYear: 2030, seed: null, keep: "groups", groupBy: ["dwelling", "cars"] },
        }),
      });
      await user.click(await screen.findByRole("checkbox", { name: /no column dwelling to group by/ }));
      expect(mockUpdateScenarioField).toHaveBeenCalledWith(
        "engineConfig", expect.objectContaining({ groupBy: ["cars"] }),
      );
    });

    it("offers no setting that the simulation ignores", () => {
      renderScreen();
      expect(screen.queryByText(/discount rate/i)).not.toBeInTheDocument();
      expect(screen.queryByText(/for sensitivity/i)).not.toBeInTheDocument();
    });
  });

  describe("Scenario save and clone", () => {
    it("Save Scenario button calls saveCurrentScenario", async () => {
      const user = userEvent.setup();
      renderScreen();
      await user.click(screen.getByRole("button", { name: /save scenario/i }));
      expect(mockSaveCurrentScenario).toHaveBeenCalledTimes(1);
    });

    it("Clone Scenario button calls cloneCurrentScenario", async () => {
      const user = userEvent.setup();
      renderScreen();
      await user.click(screen.getByRole("button", { name: /clone scenario/i }));
      expect(mockCloneCurrentScenario).toHaveBeenCalledTimes(1);
    });

    it("Scenario name input shows activeScenario.name", () => {
      renderScreen();
      const nameInput = screen.getByRole("textbox", { name: /scenario name/i });
      expect(nameInput).toHaveValue("Test Scenario");
    });

    it("Scenario name input update on blur calls updateScenarioField", async () => {
      const user = userEvent.setup();
      renderScreen();
      const nameInput = screen.getByRole("textbox", { name: /scenario name/i });
      await user.clear(nameInput);
      await user.type(nameInput, "My New Name");
      fireEvent.blur(nameInput);
      expect(mockUpdateScenarioField).toHaveBeenCalledWith("name", "My New Name");
    });
  });

  describe("Cross-stage validation gate", () => {
    it("renders ValidationGate (checklist) in right panel", () => {
      renderScreen();
      // Validation section heading
      expect(screen.getByText("Validation")).toBeInTheDocument();
    });

    it("shows Run Simulation button", () => {
      renderScreen();
      expect(screen.getByRole("button", { name: /run simulation/i })).toBeInTheDocument();
    });

    it("Run button is disabled without any policy", () => {
      renderScreen({
        activeScenario: makeScenario({ portfolioName: null, policyType: null }),
      });
      expect(screen.getByRole("button", { name: /run simulation/i })).toBeDisabled();
    });
  });

  describe("Null state", () => {
    it("renders 'No active scenario' message when activeScenario is null", () => {
      renderScreen({ activeScenario: null });
      expect(screen.getByText(/no active scenario/i)).toBeInTheDocument();
    });

    it("renders 'Start a new scenario' button when activeScenario is null", () => {
      renderScreen({ activeScenario: null });
      expect(screen.getByRole("button", { name: /start a new scenario/i })).toBeInTheDocument();
    });

    it("'Start a new scenario' calls createNewScenario()", async () => {
      const user = userEvent.setup();
      renderScreen({ activeScenario: null });
      await user.click(screen.getByRole("button", { name: /start a new scenario/i }));
      expect(mockCreateNewScenario).toHaveBeenCalledTimes(1);
    });
  });
});
