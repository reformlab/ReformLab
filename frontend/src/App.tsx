// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { type ComponentType, useEffect, useState } from "react";

import { PasswordPrompt } from "@/components/auth/PasswordPrompt";
import { HelpPanel } from "@/components/help/HelpPanel";
import { LeftPanel } from "@/components/layout/LeftPanel";
import { MainContent } from "@/components/layout/MainContent";
import { RightPanel } from "@/components/layout/RightPanel";
import { StageNav } from "@/components/layout/StageNav";
import { TopBar } from "@/components/layout/TopBar";
import { WorkspaceLayout } from "@/components/layout/WorkspaceLayout";
import { FamiliesScreen } from "@/components/screens/FamiliesScreen";
import { PoliciesStageScreen } from "@/components/screens/PoliciesStageScreen";
import { PopulationStageScreen } from "@/components/screens/PopulationStageScreen";
import { ResultsStageScreen } from "@/components/screens/ResultsStageScreen";
import { RunStageScreen } from "@/components/screens/RunStageScreen";
import { WelcomeScreen } from "@/components/screens/WelcomeScreen";
import { Safe } from "@/components/ui/safe";
import { Toaster } from "@/components/ui/sonner";
import { useAppState } from "@/contexts/AppContext";
import { useLanguage } from "@/language";
import type { PageKey } from "@/types/workspace";

const SCREENS: Record<PageKey, ComponentType> = {
  policies: PoliciesStageScreen,
  population: PopulationStageScreen,
  run: RunStageScreen,
  results: ResultsStageScreen,
  families: FamiliesScreen,
};

/** Below this width, the steps are in a row above the screen and there is no side panel. */
const WIDE = 1024;

function useNarrow(): boolean {
  const [narrow, setNarrow] = useState(() => window.innerWidth < WIDE);
  useEffect(() => {
    const onResize = () => { setNarrow(window.innerWidth < WIDE); };
    window.addEventListener("resize", onResize);
    return () => { window.removeEventListener("resize", onResize); };
  }, []);
  return narrow;
}

/** Whether a side panel is folded, which the browser remembers, and how to change it. */
function useFolded(panel: "left" | "right"): [boolean, () => void] {
  const key = `reformlab-${panel}-panel-collapsed`;
  const [folded, setFolded] = useState(() => localStorage.getItem(key) === "true");
  useEffect(() => { localStorage.setItem(key, String(folded)); }, [key, folded]);
  return [folded, () => { setFolded(!folded); }];
}

function Workspace() {
  const { stage } = useAppState();
  const Screen = stage ? SCREENS[stage] : WelcomeScreen;
  const narrow = useNarrow();
  const [leftFolded, toggleLeft] = useFolded("left");
  const [rightFolded, toggleRight] = useFolded("right");

  return (
    <div className="flex h-screen flex-col">
      <WorkspaceLayout
        topBar={<TopBar />}
        stepsRow={<StageNav layout="row" />}
        isNarrow={narrow}
        leftCollapsed={leftFolded}
        rightCollapsed={rightFolded}
        leftPanel={
          <LeftPanel collapsed={leftFolded} onToggle={toggleLeft}>
            <StageNav layout={leftFolded ? "compact" : "full"} />
          </LeftPanel>
        }
        mainPanel={<MainContent><Safe><Screen /></Safe></MainContent>}
        rightPanel={
          <RightPanel collapsed={rightFolded} onToggle={toggleRight}>
            <HelpPanel />
          </RightPanel>
        }
      />
    </div>
  );
}

export default function App() {
  const { isAuthenticated, authLoading, authenticate } = useAppState();
  useLanguage();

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
