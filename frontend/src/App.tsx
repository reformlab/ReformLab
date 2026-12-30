// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { LeftPanel } from "@/components/layout/LeftPanel";
import { MainContent } from "@/components/layout/MainContent";
import { RightPanel } from "@/components/layout/RightPanel";
import { WorkspaceLayout } from "@/components/layout/WorkspaceLayout";
import { TopBar } from "@/components/layout/TopBar";
import { PasswordPrompt } from "@/components/auth/PasswordPrompt";
import { SimulationRunnerScreen } from "@/components/screens/SimulationRunnerScreen";
import { BehavioralDecisionViewerScreen } from "@/components/screens/BehavioralDecisionViewerScreen";
import { ComparisonDashboardScreen } from "@/components/screens/ComparisonDashboardScreen";
import { ResultsOverviewScreen } from "@/components/screens/ResultsOverviewScreen";
import { PoliciesStageScreen } from "@/components/screens/PoliciesStageScreen";
import { PopulationStageScreen } from "@/components/screens/PopulationStageScreen";
import { EngineStageScreen } from "@/components/screens/EngineStageScreen";
import { WorkflowNavRail } from "@/components/layout/WorkflowNavRail";
import { MobileStageSwitcher } from "@/components/layout/MobileStageSwitcher";
import { Toaster } from "@/components/ui/sonner";
import { ContextualHelpPanel } from "@/components/help/ContextualHelpPanel";
import { useAppState } from "@/contexts/AppContext";
import { ApiError } from "@/api/client";
import { exportCsv, exportParquet } from "@/api/exports";

const LEFT_COLLAPSE_STORAGE_KEY = "reformlab-left-panel-collapsed";
const RIGHT_COLLAPSE_STORAGE_KEY = "reformlab-right-panel-collapsed";

function readStoredBool(key: string): boolean {
  const value = window.localStorage.getItem(key);
  return value === "true";
}

function Workspace() {
  const {
    selectedPopulationId,
    populations,
    dataFusionResult,
    portfolios,
    results,
    activeStage,
    activeSubView,
    navigateTo,
    activeScenario,
  } = useAppState();

  const [leftCollapsed, setLeftCollapsed] = useState(false);
  const [rightCollapsed, setRightCollapsed] = useState(false);
  const [isNarrow, setIsNarrow] = useState(false);

  // Layout effects — Story 22.7: Mobile breakpoint at 1024px (lg), matching WorkspaceLayout CSS
  useEffect(() => {
    const onResize = () => {
      const width = window.innerWidth;
      // Story 22.7: Align isNarrow with lg breakpoint (1024px) to match WorkspaceLayout's lg:hidden/lg:flex
      setIsNarrow(width < 1024);
      if (width < 1024) {
        setLeftCollapsed(true);
        setRightCollapsed(true);
      }
    };

    setLeftCollapsed(readStoredBool(LEFT_COLLAPSE_STORAGE_KEY));
    setRightCollapsed(readStoredBool(RIGHT_COLLAPSE_STORAGE_KEY));
    onResize();
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  useEffect(() => {
    window.localStorage.setItem(LEFT_COLLAPSE_STORAGE_KEY, String(leftCollapsed));
  }, [leftCollapsed]);

  useEffect(() => {
    window.localStorage.setItem(RIGHT_COLLAPSE_STORAGE_KEY, String(rightCollapsed));
  }, [rightCollapsed]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key === "[") {
        event.preventDefault();
        setLeftCollapsed((current) => !current);
      }
      if ((event.metaKey || event.ctrlKey) && event.key === "]") {
        event.preventDefault();
        setRightCollapsed((current) => !current);
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  // The run shown in the results: the last one of the active scenario
  const lastRun = results.find((r) => r.run_id === activeScenario?.lastRunId) ?? null;

  // Export handlers
  const handleExportCsv = async () => {
    if (!lastRun) {
      toast.error("No results to export", { description: "Run a simulation first" });
      return;
    }
    try {
      await exportCsv(lastRun.run_id);
      toast.success("CSV exported");
    } catch (err) {
      if (err instanceof ApiError) {
        toast.error(`${err.what} — ${err.why}`, { description: err.fix });
      } else {
        toast.error("Export failed");
      }
    }
  };

  const handleExportParquet = async () => {
    if (!lastRun) {
      toast.error("No results to export", { description: "Run a simulation first" });
      return;
    }
    try {
      await exportParquet(lastRun.run_id);
      toast.success("Parquet exported");
    } catch (err) {
      if (err instanceof ApiError) {
        toast.error(`${err.what} — ${err.why}`, { description: err.fix });
      } else {
        toast.error("Export failed");
      }
    }
  };

  // Stage 5 sub-view breadcrumb label (Story 27.12, AC-1)
  const subViewLabel = activeSubView
    ? activeSubView.charAt(0).toUpperCase() + activeSubView.slice(1)
    : "Overview";

  // Stage 5 sub-view content
  const resultsContent = (() => {
    if (activeSubView === "runner") {
      return <SimulationRunnerScreen onCancel={() => { navigateTo("results"); }} />;
    }
    if (activeSubView === "comparison") {
      return (
        <ComparisonDashboardScreen
          results={results}
          onBack={() => { navigateTo("results"); }}
          activeScenarioId={activeScenario?.id ?? null}
        />
      );
    }
    if (activeSubView === "decisions") {
      if (!lastRun) {
        return (
          <div className="flex flex-col items-center justify-center gap-3 p-12 text-center">
            <p className="text-sm text-slate-500">No simulation run available. Run a simulation first to view behavioral decisions.</p>
          </div>
        );
      }
      return (
        <BehavioralDecisionViewerScreen
          runId={lastRun.run_id}
          onBack={() => { navigateTo("results"); }}
        />
      );
    }
    // Default results overview (activeSubView === null)
    return (
      <ResultsOverviewScreen
        run={lastRun}
        onCompare={() => { navigateTo("results", "comparison"); }}
        onRunAgain={() => { navigateTo("results", "runner"); }}
        onExportCsv={handleExportCsv}
        onExportParquet={handleExportParquet}
      />
    );
  })();

  // Stage-based main content
  const mainPanelContent = (
    <>
      {activeStage === "policies" ? <PoliciesStageScreen /> : null}
      {activeStage === "population" ? <PopulationStageScreen /> : null}
      {activeStage === "engine" ? <EngineStageScreen /> : null}
      {activeStage === "results" ? (
        <>
          {/* Story 27.12, AC-1: Sub-view breadcrumb */}
          <div className="mb-3 flex items-center gap-1 text-sm text-slate-500">
            <span>Results</span>
            <span className="text-slate-400">/</span>
            <span className="font-medium text-slate-700">{subViewLabel}</span>
          </div>
          {resultsContent}
        </>
      ) : null}
    </>
  );

  return (
    <div className="flex h-screen flex-col">
      <WorkspaceLayout
        topBar={<TopBar />}
        mobileStageSwitcher={<MobileStageSwitcher activeStage={activeStage} navigateTo={navigateTo} />}
        isNarrow={isNarrow}
        leftCollapsed={leftCollapsed}
        rightCollapsed={rightCollapsed}
        leftPanel={
          <LeftPanel collapsed={isNarrow ? true : leftCollapsed} onToggle={() => { setLeftCollapsed((current) => !current); }}>
            <WorkflowNavRail
              activeStage={activeStage}
              navigateTo={navigateTo}
              collapsed={isNarrow ? true : leftCollapsed}
              selectedPopulationId={selectedPopulationId}
              dataFusionResult={dataFusionResult}
              portfolios={portfolios}
              results={results}
              activeScenario={activeScenario}
              populations={populations}
              activeSubView={activeSubView}
            />
          </LeftPanel>
        }
        mainPanel={<MainContent>{mainPanelContent}</MainContent>}
        rightPanel={
          <RightPanel collapsed={isNarrow ? true : rightCollapsed} onToggle={() => { setRightCollapsed((current) => !current); }}>
            <ContextualHelpPanel activeStage={activeStage} activeSubView={activeSubView} />
          </RightPanel>
        }
      />
    </div>
  );
}

export default function App() {
  const { isAuthenticated, authLoading, authenticate } = useAppState();

  if (!isAuthenticated) {
    return (
      <>
        <PasswordPrompt onSubmit={authenticate} loading={authLoading} />
        <Toaster />
      </>
    );
  }

  return (
    <>
      <Workspace />
      <Toaster />
    </>
  );
}
