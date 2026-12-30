// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 2: the library, the preview, the upload and one population in detail. */

import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

// ============================================================================
// Mocks
// ============================================================================

vi.mock("@/contexts/AppContext", () => ({
  useAppState: vi.fn(),
}));

vi.mock("@/api/populations", () => ({
  getPopulation: vi.fn(),
  getPopulationPreview: vi.fn(),
  getPopulationProfile: vi.fn(),
  getPopulationCrosstab: vi.fn(),
  getTableColumns: vi.fn().mockResolvedValue([]),
  uploadPopulation: vi.fn(),
  deletePopulation: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: {
    error: vi.fn(),
  },
}));

// ============================================================================
// Imports after mocks
// ============================================================================

import { useAppState } from "@/contexts/AppContext";
import { PopulationStageScreen } from "@/components/screens/PopulationStageScreen";
import { ApiError } from "@/api/client";
import { deletePopulation, getPopulation, getPopulationPreview, uploadPopulation } from "@/api/populations";
import { mockPopulation, mockPopulationDetail } from "@/__tests__/mock-library";
import { mockPopulationPreview } from "@/__tests__/mock-population-explorer";
import type { WorkspaceScenario } from "@/types/workspace";
import { toast } from "sonner";

// ============================================================================
// Helpers
// ============================================================================

function makeScenario(overrides: Partial<WorkspaceScenario> = {}): WorkspaceScenario {
  return {
    id: "test-1",
    name: "Test Scenario",
    version: "1.0",
    status: "ready",
    isBaseline: false,
    baselineRef: null,
    portfolioName: null,
    populationIds: [],
    engineConfig: { startYear: 2025, endYear: 2030, seed: null},
    policyType: null,
    lastRunId: null,
    ...overrides,
  };
}

const SHIPPED = mockPopulation();
const UPLOADED = mockPopulation({ id: "mine", name: "mine.csv", origin: "uploaded" });

function makeDefaultAppState(overrides: Partial<ReturnType<typeof useAppState>> = {}) {
  return {
    populations: [SHIPPED],
    populationsLoading: false,
    activeSubView: null,
    navigateTo: vi.fn(),
    activeScenario: makeScenario(),
    updateScenarioField: vi.fn(),
    selectedPopulationId: "",
    setSelectedPopulationId: vi.fn(),
    // Misc required by context shape
    isAuthenticated: true,
    authLoading: false,
    authenticate: vi.fn(),
    logout: vi.fn(),
    activeStage: "population" as const,
    setActiveScenario: vi.fn(),
    savedScenarios: [],
    saveCurrentScenario: vi.fn(),
    loadSavedScenario: vi.fn(),
    resetToDemo: vi.fn(),
    createNewScenario: vi.fn(),
    cloneCurrentScenario: vi.fn(),
    templates: [],
    refetchPopulations: vi.fn().mockResolvedValue(undefined),
    portfolios: [],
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
  return render(<PopulationStageScreen />);
}

// ============================================================================
// Setup
// ============================================================================

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getPopulation).mockResolvedValue(mockPopulationDetail());
  vi.mocked(deletePopulation).mockResolvedValue(undefined);
});

// ============================================================================
// Tests
// ============================================================================

describe("PopulationStageScreen", () => {
  describe("Population Library as default entry point", () => {
    it("renders Population Library heading with population cards by default", () => {
      renderScreen();
      expect(screen.getByText("Population Library")).toBeInTheDocument();
      // Each mock population should appear as a card
      expect(screen.getByText(SHIPPED.name)).toBeInTheDocument();
    });

    it("renders PopulationExplorer with empty state when activeSubView is population-explorer but no id set", () => {
      renderScreen({ activeSubView: "population-explorer" });
      expect(screen.getByText(/select a population to explore/i)).toBeInTheDocument();
    });
  });

  describe("Quick Preview slide-over", () => {
    it("opens Quick Preview on Preview button click", async () => {
      const user = userEvent.setup();
      renderScreen();
      const previewButtons = screen.getAllByRole("button", { name: "Preview" });
      await user.click(previewButtons[0]);
      await waitFor(() => {
        expect(screen.getByRole("dialog", { name: /quick preview/i })).toBeInTheDocument();
      });
    });

    it("Quick Preview shows table rows", async () => {
      vi.mocked(getPopulationPreview).mockResolvedValue(mockPopulationPreview);
      const user = userEvent.setup();
      renderScreen();
      const previewButtons = screen.getAllByRole("button", { name: "Preview" });
      await user.click(previewButtons[0]);
      await waitFor(() => {
        expect(screen.getByText("household_id")).toBeInTheDocument();
      });
    });

    it("Quick Preview closes on X button click", async () => {
      const user = userEvent.setup();
      renderScreen();
      const previewButtons = screen.getAllByRole("button", { name: "Preview" });
      await user.click(previewButtons[0]);
      await waitFor(() => {
        expect(screen.getByRole("dialog", { name: /quick preview/i })).toBeInTheDocument();
      });
      await user.click(screen.getByRole("button", { name: /close preview/i }));
      await waitFor(() => {
        expect(screen.queryByRole("dialog", { name: /quick preview/i })).not.toBeInTheDocument();
      });
    });

    it("Quick Preview closes on Escape key", async () => {
      const user = userEvent.setup();
      renderScreen();
      const previewButtons = screen.getAllByRole("button", { name: "Preview" });
      await user.click(previewButtons[0]);
      await waitFor(() => {
        expect(screen.getByRole("dialog", { name: /quick preview/i })).toBeInTheDocument();
      });
      fireEvent.keyDown(document, { key: "Escape" });
      await waitFor(() => {
        expect(screen.queryByRole("dialog", { name: /quick preview/i })).not.toBeInTheDocument();
      });
    });

    it("Quick Preview closes on backdrop click", async () => {
      const user = userEvent.setup();
      renderScreen();
      const previewButtons = screen.getAllByRole("button", { name: "Preview" });
      await user.click(previewButtons[0]);
      await waitFor(() => {
        expect(screen.getByRole("dialog", { name: /quick preview/i })).toBeInTheDocument();
      });
      // Click the backdrop
      const backdrop = document.querySelector('[data-testid="quick-preview-backdrop"]');
      if (backdrop) await user.click(backdrop as HTMLElement);
      await waitFor(() => {
        expect(screen.queryByRole("dialog", { name: /quick preview/i })).not.toBeInTheDocument();
      });
    });
  });

  describe("One population in detail", () => {
    it("opens the rows with Explore, and the sources with Sources and checks", async () => {
      const user = userEvent.setup();
      const navigateTo = vi.fn();
      const { rerender } = renderScreen({ navigateTo });
      await user.click(screen.getByRole("button", { name: "Sources and checks" }));
      expect(navigateTo).toHaveBeenCalledWith("population", "inspect");

      const inspect = { activeSubView: "inspect" as const, selectedPopulationId: SHIPPED.id };
      vi.mocked(useAppState).mockReturnValue(makeDefaultAppState(inspect) as ReturnType<typeof useAppState>);
      rerender(<PopulationStageScreen />);
      expect(screen.getByRole("tab", { name: "Sources and checks" })).toHaveAttribute("aria-selected", "true");
      expect(await screen.findByText("Survey of the tests")).toBeInTheDocument();
    });
  });

  describe("Upload flow overlay", () => {
    it("opens Upload overlay on Upload button click", async () => {
      const user = userEvent.setup();
      renderScreen();
      await user.click(screen.getByRole("button", { name: /upload/i }));
      await waitFor(() => {
        expect(screen.getByRole("dialog", { name: /upload population/i })).toBeInTheDocument();
      });
    });

    it("Upload overlay shows drag-and-drop zone", async () => {
      const user = userEvent.setup();
      renderScreen();
      await user.click(screen.getByRole("button", { name: /upload/i }));
      await waitFor(() => {
        expect(screen.getByLabelText(/drop zone/i)).toBeInTheDocument();
      });
    });

    it("uses the population just uploaded in the scenario", async () => {
      vi.mocked(uploadPopulation).mockResolvedValue(UPLOADED);
      const user = userEvent.setup();
      const updateScenarioField = vi.fn();
      const refetchPopulations = vi.fn().mockResolvedValue(undefined);
      renderScreen({ updateScenarioField, refetchPopulations });
      await user.click(screen.getByRole("button", { name: /upload/i }));
      await user.upload(screen.getByLabelText("Table of households"), new File(["a"], "mine.csv"));
      await user.click(await screen.findByRole("button", { name: "Use it in the scenario" }));

      expect(refetchPopulations).toHaveBeenCalled();
      expect(updateScenarioField).toHaveBeenCalledWith("populationIds", ["mine"]);
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("Upload overlay closes on X button", async () => {
      const user = userEvent.setup();
      renderScreen();
      await user.click(screen.getByRole("button", { name: /upload/i }));
      await waitFor(() => {
        expect(screen.getByRole("dialog", { name: /upload population/i })).toBeInTheDocument();
      });
      await user.click(screen.getByRole("button", { name: /close upload/i }));
      await waitFor(() => {
        expect(screen.queryByRole("dialog", { name: /upload population/i })).not.toBeInTheDocument();
      });
    });
  });

  describe("Scenario integration", () => {
    it("Select button calls updateScenarioField and setSelectedPopulationId", async () => {
      const updateScenarioField = vi.fn();
      const setSelectedPopulationId = vi.fn();
      const user = userEvent.setup();
      renderScreen({ updateScenarioField, setSelectedPopulationId });
      const selectButtons = screen.getAllByRole("button", { name: "Select" });
      await user.click(selectButtons[0]);
      expect(updateScenarioField).toHaveBeenCalledWith("populationIds", [SHIPPED.id]);
      expect(setSelectedPopulationId).toHaveBeenCalledWith(SHIPPED.id);
    });

    it("clicking Select on already-selected population deselects it", async () => {
      const updateScenarioField = vi.fn();
      const setSelectedPopulationId = vi.fn();
      const user = userEvent.setup();
      renderScreen({
        updateScenarioField,
        setSelectedPopulationId,
        activeScenario: makeScenario({ populationIds: [SHIPPED.id] }),
      });
      // The first population is selected — clicking Select should deselect
      const selectedButtons = screen.getAllByRole("button", { name: "Selected" });
      await user.click(selectedButtons[0]);
      expect(updateScenarioField).toHaveBeenCalledWith("populationIds", []);
      expect(setSelectedPopulationId).toHaveBeenCalledWith("");
    });

    it("Delete clears selection when deleting the selected population", async () => {
      const updateScenarioField = vi.fn();
      const setSelectedPopulationId = vi.fn();
      const refetchPopulations = vi.fn().mockResolvedValue(undefined);
      const user = userEvent.setup();
      renderScreen({
        updateScenarioField,
        setSelectedPopulationId,
        refetchPopulations,
        populations: [UPLOADED],
        activeScenario: makeScenario({ populationIds: ["mine"] }),
      });

      await user.click(screen.getByRole("button", { name: "Delete" }));

      expect(deletePopulation).toHaveBeenCalledWith("mine");
      await waitFor(() => { expect(refetchPopulations).toHaveBeenCalled(); });
      expect(updateScenarioField).toHaveBeenCalledWith("populationIds", []);
      expect(setSelectedPopulationId).toHaveBeenCalledWith("");
    });

    it("keeps the population and says why when it cannot be deleted", async () => {
      vi.mocked(deletePopulation).mockRejectedValue(
        new ApiError({ error: "x", what: "Not deleted", why: "The disk is full", fix: "Try later", status_code: 500 }),
      );
      const updateScenarioField = vi.fn();
      renderScreen({ updateScenarioField, populations: [UPLOADED], activeScenario: makeScenario({ populationIds: ["mine"] }) });
      await userEvent.setup().click(screen.getByRole("button", { name: "Delete" }));
      await waitFor(() => { expect(toast.error).toHaveBeenCalledWith("Not deleted — The disk is full", { description: "Try later" }); });
      expect(updateScenarioField).not.toHaveBeenCalled();
    });

    it("shows selected population name in toolbar when one is selected", () => {
      renderScreen({
        activeScenario: makeScenario({ populationIds: [SHIPPED.id] }),
        selectedPopulationId: SHIPPED.id,
      });
      expect(screen.getByText(/selected:/i)).toBeInTheDocument();
      expect(screen.getAllByText(SHIPPED.name).length).toBeGreaterThanOrEqual(1);
    });
  });

  // ============================================================================
  // Two steps: Source, then Inspect
  // ============================================================================

  describe("Source → Inspect flow", () => {
    it("renders PopulationLibraryScreen when activeSubView is 'source'", () => {
      renderScreen({ activeSubView: "source" });
      expect(screen.getByText("Population Library")).toBeInTheDocument();
    });

    it("renders PopulationExplorer when activeSubView is 'inspect' with selected population", () => {
      renderScreen({
        activeSubView: "inspect",
        selectedPopulationId: SHIPPED.id,
      });
      expect(screen.getByRole("tab", { name: /table/i })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: /profile/i })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: /summary/i })).toBeInTheDocument();
    });

    it("opens the population explored last, not the one of the scenario", async () => {
      renderScreen({
        activeSubView: "inspect",
        activeScenario: makeScenario({ populationIds: [SHIPPED.id] }),
        selectedPopulationId: UPLOADED.id,
        populations: [SHIPPED, UPLOADED],
      });
      await waitFor(() => { expect(getPopulation).toHaveBeenCalledWith(UPLOADED.id); });
      expect(getPopulation).not.toHaveBeenCalledWith(SHIPPED.id);
    });

    it("renders empty state when activeSubView is 'inspect' without selected population", () => {
      renderScreen({ activeSubView: "inspect", selectedPopulationId: "" });
      expect(screen.getByText(/select a population to explore/i)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /back to library/i })).toBeInTheDocument();
    });

    it("navigates to 'inspect' when Back to Library button is clicked", async () => {
      const navigateTo = vi.fn();
      const user = userEvent.setup();
      renderScreen({ activeSubView: "inspect", selectedPopulationId: "", navigateTo });
      await user.click(screen.getByRole("button", { name: /back to library/i }));
      expect(navigateTo).toHaveBeenCalledWith("population", "source");
    });

  });

  // ============================================================================
  // URL hash migration tests (AppContext integration)
  // ============================================================================

  describe("URL hash migration (via AppContext)", () => {
    it("activeSubView 'inspect' renders PopulationExplorer when population selected", () => {
      renderScreen({
        activeSubView: "inspect",
        selectedPopulationId: SHIPPED.id,
      });
      expect(screen.getByRole("tab", { name: /table/i })).toBeInTheDocument();
    });

    it("activeSubView 'source' renders PopulationLibraryScreen", () => {
      renderScreen({ activeSubView: "source" });
      expect(screen.getByText("Population Library")).toBeInTheDocument();
    });

    it("activeSubView null (default) renders PopulationLibraryScreen", () => {
      renderScreen({ activeSubView: null });
      expect(screen.getByText("Population Library")).toBeInTheDocument();
    });

    it("legacy 'population-explorer' sub-view renders PopulationExplorer", () => {
      renderScreen({
        activeSubView: "population-explorer",
        selectedPopulationId: SHIPPED.id,
      });
      expect(screen.getByRole("tab", { name: /table/i })).toBeInTheDocument();
    });
  });
});
