// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 2: the library of populations ("source"), then one population in detail ("inspect"). */

import { useState } from "react";
import { toast } from "sonner";

import { ApiError } from "@/api/client";
import { deletePopulation } from "@/api/populations";
import { PopulationExplorer, type ExplorerTab } from "@/components/population/PopulationExplorer";
import { PopulationQuickPreview } from "@/components/population/PopulationQuickPreview";
import { PopulationUploadZone } from "@/components/population/PopulationUploadZone";
import { PopulationLibraryScreen } from "@/components/screens/PopulationLibraryScreen";
import { useAppState } from "@/contexts/AppContext";

export function PopulationStageScreen() {
  const {
    populations,
    populationsLoading,
    refetchPopulations,
    activeSubView,
    navigateTo,
    activeScenario,
    updateScenarioField,
    selectedPopulationId,
    setSelectedPopulationId,
  } = useAppState();

  const [previewPopulationId, setPreviewPopulationId] = useState<string | null>(null);
  const [uploadDialogOpen, setUploadDialogOpen] = useState(false);
  const [explorerTab, setExplorerTab] = useState<ExplorerTab>("table");

  function open(id: string, tab: ExplorerTab) {
    setPreviewPopulationId(null);
    setSelectedPopulationId(id);
    setExplorerTab(tab);
    navigateTo("population", "inspect");
  }

  function select(id: string) {
    updateScenarioField("populationIds", id ? [id] : []);
    setSelectedPopulationId(id);
  }

  async function handleDelete(id: string) {
    try {
      await deletePopulation(id);
    } catch (err) {
      if (err instanceof ApiError) toast.error(`${err.what} — ${err.why}`, { description: err.fix });
      else toast.error("The population was not deleted", { description: "Check your connection, then try again" });
      return;
    }
    if (activeScenario?.populationIds.includes(id) || selectedPopulationId === id) select("");
    void refetchPopulations();
  }

  const content = (() => {
    if (activeSubView === "inspect" || activeSubView === "population-explorer") {
      // The last population opened, else the one of the scenario
      const inspectedId = selectedPopulationId || (activeScenario?.populationIds[0] ?? "");
      if (!inspectedId) {
        return (
          <div className="flex h-full flex-col items-center justify-center gap-4 p-12 text-center">
            <p className="text-sm text-slate-500">Select a population to explore</p>
            <button
              type="button"
              onClick={() => navigateTo("population", "source")}
              className="rounded-md bg-slate-100 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-200"
            >
              Back to Library
            </button>
          </div>
        );
      }
      return (
        <PopulationExplorer
          key={inspectedId}
          populationId={inspectedId}
          firstTab={explorerTab}
          onBack={() => { navigateTo("population", "source"); }}
        />
      );
    }

    return (
      <PopulationLibraryScreen
        populations={populations}
        selectedPopulationId={activeScenario ? (activeScenario.populationIds[0] ?? "") : selectedPopulationId}
        loading={populationsLoading}
        onPreview={setPreviewPopulationId}
        onExplore={(id) => { open(id, "table"); }}
        onRecipe={(id) => { open(id, "recipe"); }}
        onSelect={(id) => { select(activeScenario?.populationIds.includes(id) ? "" : id); }}
        onDelete={(id) => void handleDelete(id)}
        onUpload={() => { setUploadDialogOpen(true); }}
      />
    );
  })();

  return (
    <div className="flex h-full flex-col">
      {content}

      {previewPopulationId && (
        <PopulationQuickPreview
          populationId={previewPopulationId}
          populationName={populations.find((p) => p.id === previewPopulationId)?.name ?? previewPopulationId}
          onClose={() => { setPreviewPopulationId(null); }}
          onOpenFullView={(id) => { open(id, "table"); }}
        />
      )}

      {uploadDialogOpen && (
        <PopulationUploadZone
          onClose={() => { setUploadDialogOpen(false); }}
          onUploaded={() => void refetchPopulations()}
          onSelect={(id) => {
            select(id);
            setUploadDialogOpen(false);
          }}
        />
      )}
    </div>
  );
}
