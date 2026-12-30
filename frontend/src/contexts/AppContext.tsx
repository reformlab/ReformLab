// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What all the screens share: the session, the place in the four steps, the scenario and the lists of the server. */

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { login } from "@/api/auth";
import { getAuthToken, setAuthToken, setOnAuthInvalid } from "@/api/client";
import { listPopulations } from "@/api/populations";
import { listPortfolios } from "@/api/portfolios";
import { listResults } from "@/api/results";
import { checkMemory, runScenario } from "@/api/runs";
import { listTemplates } from "@/api/templates";
import type { PopulationLibraryItem, PortfolioListItem, ResultListItem, Template } from "@/api/types";
import { useList } from "@/hooks/useApi";
import { isStage, type Scenario, type StageKey } from "@/types/workspace";
import { describeError, type ErrorState } from "@/utils/errors";
import { changed, newScenario, runRequest, sameInputs, type ScenarioChange, whereSaved } from "@/utils/scenario";
import {
  loadSavedScenarios, loadScenario, loadStage, storeSavedScenarios, storeScenario, storeStage,
} from "@/utils/storage";

/** Where the user is: a step, and what is open in it (a population, a run). No step is the welcome page. */
interface Place {
  stage: StageKey | null;
  detail: string | null;
}

/** The address of the page ends with "#population/fr-types-2019". */
function readPlace(): Place {
  const [stage, ...detail] = window.location.hash.slice(1).split("/");
  return isStage(stage) ? { stage, detail: decodeURIComponent(detail.join("/")) || null } : { stage: null, detail: null };
}

interface AppState extends Place {
  isAuthenticated: boolean;
  authLoading: boolean;
  /** Return what is wrong with the password, or null. */
  authenticate: (password: string) => Promise<string | null>;

  navigateTo: (stage: StageKey, detail?: string) => void;

  scenario: Scenario;
  /** What the user changes in the three first steps. */
  changeScenario: (change: ScenarioChange) => void;
  /** Everything else. A function gets the scenario as it is now: for an answer that comes late. */
  setScenario: (next: Scenario | ((now: Scenario) => Scenario)) => void;
  /** Do something that replaces the policies, after a question if they are saved nowhere. */
  replacePolicies: (action: () => void) => void;
  /** The action that waits for the answer to this question. */
  replacing: (() => void) | null;
  setReplacing: (action: (() => void) | null) => void;

  savedScenarios: Scenario[];
  /** Return false when the browser has no room left. */
  saveScenarios: (scenarios: Scenario[]) => boolean;

  running: boolean;
  runProblem: ErrorState | null;
  startRun: () => Promise<void>;

  templates: Template[];
  populations: PopulationLibraryItem[];
  populationsLoading: boolean;
  refetchPopulations: () => Promise<void>;
  policySets: PortfolioListItem[];
  refetchPolicySets: () => Promise<void>;
  results: ResultListItem[];
  resultsLoading: boolean;
  refetchResults: () => Promise<void>;

  serverReachable: boolean;
}

const AppContext = createContext<AppState | null>(null);

export function useAppState(): AppState {
  const state = useContext(AppContext);
  if (!state) throw new Error("useAppState must be used within AppProvider");
  return state;
}

const HEALTH_CHECK_MS = 30_000;

export function AppProvider({ children }: { children: ReactNode }) {
  const [isAuthenticated, setIsAuthenticated] = useState(() => getAuthToken() !== null);
  const [authLoading, setAuthLoading] = useState(false);

  useEffect(() => {
    setOnAuthInvalid(() => { setIsAuthenticated(false); });
    return () => { setOnAuthInvalid(null); };
  }, []);

  const authenticate = useCallback(async (password: string) => {
    setAuthLoading(true);
    try {
      setAuthToken((await login(password)).token);
      setIsAuthenticated(true);
      return null;
    } catch (error) {
      return error instanceof Error ? error.message : "Login failed";
    } finally {
      setAuthLoading(false);
    }
  }, []);

  const [place, setPlace] = useState(readPlace);
  const navigateTo = useCallback((stage: StageKey, detail?: string) => {
    window.location.hash = detail ? `${stage}/${encodeURIComponent(detail)}` : stage;
  }, []);
  useEffect(() => {
    const onHashChange = () => { setPlace(readPlace()); };
    window.addEventListener("hashchange", onHashChange);
    // Without a link to a step, someone who comes back finds the last one open
    const last = loadStage();
    if (last && readPlace().stage === null) navigateTo(last);
    return () => { window.removeEventListener("hashchange", onHashChange); };
  }, [navigateTo]);
  useEffect(() => { if (place.stage) storeStage(place.stage); }, [place.stage]);

  const [scenario, setScenario] = useState<Scenario>(() => loadScenario() ?? newScenario());
  useEffect(() => { storeScenario(scenario); }, [scenario]);

  const [savedScenarios, setSavedScenarios] = useState(loadSavedScenarios);
  const saveScenarios = useCallback((scenarios: Scenario[]) => {
    const stored = storeSavedScenarios(scenarios);
    if (stored) setSavedScenarios(scenarios);
    return stored;
  }, []);

  const [replacing, setReplacing] = useState<(() => void) | null>(null);
  const replacePolicies = useCallback((action: () => void) => {
    if (whereSaved(scenario, savedScenarios).nowhere) setReplacing(() => action);
    else action();
  }, [scenario, savedScenarios]);

  const { items: templates, refetch: refetchTemplates } = useList(listTemplates);
  const { items: populations, loading: populationsLoading, refetch: refetchPopulations } = useList(listPopulations);
  const { items: policySets, refetch: refetchPolicySets } = useList(listPortfolios);
  const { items: results, loading: resultsLoading, refetch: refetchResults } = useList(listResults);
  useEffect(() => {
    if (!isAuthenticated) return;
    void refetchTemplates();
    void refetchPopulations();
    void refetchPolicySets();
    void refetchResults();
  }, [isAuthenticated, refetchTemplates, refetchPopulations, refetchPolicySets, refetchResults]);

  const [running, setRunning] = useState(false);
  const [runProblem, setRunProblem] = useState<ErrorState | null>(null);
  const changeScenario = useCallback((change: ScenarioChange) => {
    setRunProblem(null);
    setScenario((now) => changed(now, change));
  }, []);
  const startRun = useCallback(async () => {
    setRunning(true);
    setRunProblem(null);
    try {
      const request = runRequest(scenario);
      const { start_year, end_year, population_id } = request;
      // When the server cannot say, the run itself does
      const memory = await checkMemory({ start_year, end_year, population_id }).catch(() => null);
      if (memory?.should_warn) {
        setRunProblem({
          what: "This run needs more memory than the server has",
          why: memory.message,
          fix: "Simulate fewer years, or choose a population with fewer rows",
        });
        return;
      }
      const { run_id } = await runScenario(request);
      await refetchResults();
      setScenario((now) => (sameInputs(now, scenario) ? { ...now, lastRunId: run_id } : now));
      // Someone who went to another step in the meantime stays there
      if (readPlace().stage === "run") navigateTo("results", run_id);
    } catch (error) {
      setRunProblem(describeError(error, "The simulation did not finish"));
    } finally {
      setRunning(false);
    }
  }, [scenario, refetchResults, navigateTo]);

  const [serverReachable, setServerReachable] = useState(true);
  useEffect(() => {
    if (!isAuthenticated) return;
    let current = true;
    const check = async () => {
      const reachable = await fetch("/api/health").then((response) => response.ok, () => false);
      if (current) setServerReachable(reachable);
    };
    void check();
    const timer = setInterval(() => void check(), HEALTH_CHECK_MS);
    return () => { current = false; clearInterval(timer); };
  }, [isAuthenticated]);

  const value = useMemo<AppState>(() => ({
    isAuthenticated, authLoading, authenticate,
    ...place, navigateTo,
    scenario, changeScenario, setScenario, replacePolicies, replacing, setReplacing,
    savedScenarios, saveScenarios,
    running, runProblem, startRun,
    templates, populations, populationsLoading, refetchPopulations, policySets, refetchPolicySets,
    results, resultsLoading, refetchResults,
    serverReachable,
  }), [
    isAuthenticated, authLoading, authenticate, place, navigateTo, scenario, changeScenario, replacePolicies, replacing,
    savedScenarios, saveScenarios, running, runProblem, startRun, templates, populations, populationsLoading,
    refetchPopulations, policySets, refetchPolicySets, results, resultsLoading, refetchResults, serverReachable,
  ]);

  return <AppContext value={value}>{children}</AppContext>;
}
