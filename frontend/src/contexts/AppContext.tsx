// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What all the screens share: the session, the place in the four steps, the scenario and the lists of the server. */

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { login } from "@/api/auth";
import { getAuthToken, setAuthToken, setOnAuthInvalid } from "@/api/client";
import { listDecisions } from "@/api/decisions";
import { listPopulations } from "@/api/populations";
import { listPortfolios } from "@/api/portfolios";
import { listResults } from "@/api/results";
import { checkMemory, runScenario } from "@/api/runs";
import { listTemplates } from "@/api/templates";
import type { Decision, PopulationLibraryItem, PortfolioListItem, Problem, ResultListItem, Template, WrittenDecision } from "@/api/types";
import { useList, useOwnDecisions } from "@/hooks/useApi";
import { both, say, t, type Written } from "@/language";
import { isPage, type PageKey, type Scenario } from "@/types/workspace";
import { withAids } from "@/utils/decisions";
import { describeError } from "@/utils/errors";
import { changed, type Made, newScenario, notSaved, runRequest, sameInputs, type ScenarioChange } from "@/utils/scenario";
import {
  isKeptForNextTab, loadSavedScenarios, loadScenario, loadStage, SAVED_SCENARIOS_KEY, storeSavedScenarios, storeScenario, storeStage,
} from "@/utils/storage";

/** Where the user is: a step or a page beside them, and what is open in it (a population, a run). None is the welcome page. */
interface Place {
  stage: PageKey | null;
  detail: string | null;
}

/** The address of the page ends with "#population/fr-types-2019". */
function readPlace(): Place {
  const [stage, ...detail] = window.location.hash.slice(1).split("/");
  return isPage(stage) ? { stage, detail: decodeURIComponent(detail.join("/")) || null } : { stage: null, detail: null };
}

interface Replacing {
  lost: Made[];
  action: () => void;
}

interface AppState extends Place {
  isAuthenticated: boolean;
  authLoading: boolean;
  /** Return why the user cannot enter, or null. */
  authenticate: (password: string) => Promise<Problem | null>;

  navigateTo: (stage: PageKey, detail?: string) => void;

  scenario: Scenario;
  /** What the user changes in the three first steps. */
  changeScenario: (change: ScenarioChange) => void;
  /** Everything else. A function gets the scenario as it is now: for an answer that comes late. */
  setScenario: (next: Scenario | ((now: Scenario) => Scenario)) => void;
  /** Do something that replaces what the user made, or `what` of it, after a question if it is saved nowhere. */
  replace: (action: () => void, what?: Made[]) => void;
  /** The action that waits for the answer to this question, and what it loses. */
  replacing: Replacing | null;
  setReplacing: (replacing: Replacing | null) => void;

  savedScenarios: Scenario[];
  /** Save a scenario in place of the one with the same name. Return false when the browser has no room left. */
  saveScenario: (scenario: Scenario) => boolean;
  deleteScenario: (name: Written) => void;

  running: boolean;
  runProblem: Problem | null;
  startRun: () => Promise<void>;

  /** The policies to add: an aid is there once for each decision. */
  templates: Template[];
  /** What households can decide: first what the user wrote. */
  decisions: Decision[];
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
/** The same list each time: nothing is asked before the user is in. */
const NOTHING: WrittenDecision[] = [];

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
      return describeError(error, both(() => t.login.failed));
    } finally {
      setAuthLoading(false);
    }
  }, []);

  const [place, setPlace] = useState(readPlace);
  const navigateTo = useCallback((stage: PageKey, detail?: string) => {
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
  useEffect(() => {
    // Another tab saved or deleted one
    const read = ({ key }: StorageEvent) => { if (key === SAVED_SCENARIOS_KEY) setSavedScenarios(loadSavedScenarios()); };
    window.addEventListener("storage", read);
    return () => { window.removeEventListener("storage", read); };
  }, []);
  /** Change the list as it is now: another tab may have saved a scenario since. */
  const changeSaved = useCallback((name: Written, first: Scenario[]) => {
    const scenarios = [...first, ...loadSavedScenarios().filter((saved) => say(saved.name) !== say(name))];
    const stored = storeSavedScenarios(scenarios);
    if (stored) setSavedScenarios(scenarios);
    return stored;
  }, []);
  const saveScenario = useCallback((saved: Scenario) => changeSaved(saved.name, [saved]), [changeSaved]);
  const deleteScenario = useCallback((name: Written) => { changeSaved(name, []); }, [changeSaved]);
  useEffect(() => {
    // The next tab opens the scenario of the last tab that changed: the browser asks before it closes this one
    const ask = (event: Event) => { if (!isKeptForNextTab(scenario) && notSaved(scenario, savedScenarios).length > 0) event.preventDefault(); };
    window.addEventListener("beforeunload", ask);
    return () => { window.removeEventListener("beforeunload", ask); };
  }, [scenario, savedScenarios]);

  const [replacing, setReplacing] = useState<Replacing | null>(null);
  const replace = useCallback((action: () => void, what?: Made[]) => {
    const lost = notSaved(scenario, savedScenarios).filter((made) => !what || what.includes(made));
    if (lost.length > 0) setReplacing({ lost, action });
    else action();
  }, [scenario, savedScenarios]);

  const { items: served, refetch: refetchTemplates } = useList(listTemplates);
  const { items: described, refetch: refetchDecisions } = useList(listDecisions);
  const own = useOwnDecisions(isAuthenticated ? scenario.ownDecisions : NOTHING, described);
  const decisions = useMemo(() => [...own, ...described], [own, described]);
  const templates = useMemo(() => withAids(served, decisions, scenario.populationId), [served, decisions, scenario.populationId]);
  const { items: populations, loading: populationsLoading, refetch: refetchPopulations } = useList(listPopulations);
  const { items: policySets, refetch: refetchPolicySets } = useList(listPortfolios);
  const { items: results, loading: resultsLoading, refetch: refetchResults } = useList(listResults);
  useEffect(() => {
    if (!isAuthenticated) return;
    void refetchTemplates();
    void refetchDecisions();
    void refetchPopulations();
    void refetchPolicySets();
    void refetchResults();
  }, [isAuthenticated, refetchTemplates, refetchDecisions, refetchPopulations, refetchPolicySets, refetchResults]);

  const [running, setRunning] = useState(false);
  const [runProblem, setRunProblem] = useState<Problem | null>(null);
  const changeScenario = useCallback((change: ScenarioChange) => {
    setRunProblem(null);
    setScenario((now) => changed(now, change, templates));
  }, [templates]);
  const startRun = useCallback(async () => {
    setRunning(true);
    setRunProblem(null);
    try {
      const request = runRequest(scenario, templates, decisions);
      const { start_year, end_year, population_id } = request;
      // When the server cannot say, the run itself does
      const memory = await checkMemory({ start_year, end_year, population_id }).catch(() => null);
      if (memory?.should_warn) {
        setRunProblem({
          what: both(() => t.run.noMemory),
          why: memory.message,
          fix: both(() => t.run.lessMemory),
        });
        return;
      }
      const { run_id } = await runScenario(request);
      await refetchResults();
      setScenario((now) => (sameInputs(now, scenario) ? { ...now, lastRunId: run_id } : now));
      // Someone who went to another step in the meantime stays there
      if (readPlace().stage === "run") navigateTo("results", run_id);
    } catch (error) {
      setRunProblem(describeError(error, both(() => t.run.notFinished)));
    } finally {
      setRunning(false);
    }
  }, [scenario, templates, decisions, refetchResults, navigateTo]);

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
    scenario, changeScenario, setScenario, replace, replacing, setReplacing,
    savedScenarios, saveScenario, deleteScenario,
    running, runProblem, startRun,
    templates, decisions, populations, populationsLoading, refetchPopulations, policySets, refetchPolicySets,
    results, resultsLoading, refetchResults,
    serverReachable,
  }), [
    isAuthenticated, authLoading, authenticate, place, navigateTo, scenario, changeScenario, replace, replacing,
    savedScenarios, saveScenario, deleteScenario, running, runProblem, startRun, templates, decisions, populations, populationsLoading,
    refetchPopulations, policySets, refetchPolicySets, results, resultsLoading, refetchResults, serverReachable,
  ]);

  return <AppContext value={value}>{children}</AppContext>;
}
