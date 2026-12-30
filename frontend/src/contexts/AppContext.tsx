// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Shared application state context for ReformLab.
 *
 * Provides API data (populations, templates, scenarios) and auth state
 * to all components via React Context.
 *
 * Story 20.1: Adds hash-based stage routing (activeStage, activeSubView, navigateTo)
 * and canonical scenario state (activeScenario, setActiveScenario, updateScenarioField).
 * Story 20.2: Adds first-launch demo scenario, returning-user restore, scenario
 * persistence (localStorage), and scenario entry flow actions.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { toast } from "sonner";

import { setOnAuthInvalid } from "@/api/client";
import { login, logout as apiLogout } from "@/api/auth";
import { getAuthToken, setAuthToken } from "@/api/client";
import { cloneScenario as apiCloneScenario } from "@/api/scenarios";
import {
  usePopulations,
  useTemplates,
  useTemplateDetails,
  useDataSources,
  useMergeMethods,
  usePortfolios,
  useResults,
} from "@/hooks/useApi";
import type { Parameter, Scenario, Template, MockDataSource, MockMergeMethod } from "@/data/mock-data";
import type { GenerationResult, PortfolioListItem, ResultListItem, PopulationLibraryItem } from "@/api/types";
import type { StageKey, SubView, WorkspaceScenario } from "@/types/workspace";
import { isValidStage, isValidSubView, LEGACY_POPULATION_SUBVIEW_MAP } from "@/types/workspace";
import {
  isFirstLaunch,
  markLaunched,
  saveScenario as persistScenario,
  loadScenario,
  saveStage as persistStage,
  loadStage,
  getSavedScenarios,
  saveScenarioToList,
  getManuallyEditedNames,
  saveManuallyEditedNames,
} from "@/hooks/useScenarioPersistence";
import { createDemoScenario, createFullDemoScenario, DEMO_SCENARIO_ID, DEMO_TEMPLATE_ID, DEMO_POPULATION_ID } from "@/data/demo-scenario";
import {
  generateScenarioSuggestion,
  generateScenarioCloneName,
} from "@/utils/naming";

// ============================================================================
// Context types
// ============================================================================

interface AppState {
  // Auth
  isAuthenticated: boolean;
  authLoading: boolean;
  authenticate: (password: string) => Promise<string | null>;
  logout: () => void;

  // Stage routing (Story 20.1 — AC-2)
  activeStage: StageKey;
  activeSubView: SubView | null;
  navigateTo: (stage: StageKey, subView?: SubView | null) => void;

  // Canonical scenario state (Story 20.1 — AC-3)
  activeScenario: WorkspaceScenario | null;
  setActiveScenario: (scenario: WorkspaceScenario | null) => void;
  /** Changes each time a scenario is opened, created or cloned. */
  scenarioOpenings: number;
  /**
   * With a scenario id, changes nothing once another scenario is open.
   * With `unless`, changes nothing when it says so of the scenario as it is now: for an answer that comes late.
   */
  updateScenarioField: <K extends keyof WorkspaceScenario>(
    field: K,
    value: WorkspaceScenario[K],
    scenarioId?: string,
    unless?: (now: WorkspaceScenario) => boolean,
  ) => void;

  // Scenario entry flow actions (Story 20.2 — AC-3, AC-5)
  savedScenarios: WorkspaceScenario[];
  saveCurrentScenario: () => void;
  loadSavedScenario: (id: string) => void;
  resetToDemo: () => void;
  loadFullDemo: () => void;  // Story 27.6: Load demo with all stages touched (for "Try the demo" button)
  createNewScenario: (templateId?: string) => void;
  cloneCurrentScenario: () => void;

  // Data
  populations: PopulationLibraryItem[];
  templates: Template[];
  parameters: Parameter[];
  parameterValues: Record<string, number>;
  setParameterValue: (id: string, value: number) => void;
  scenarios: Scenario[];

  // Selections
  selectedPopulationId: string;
  setSelectedPopulationId: (id: string) => void;
  selectedTemplateId: string;
  selectTemplate: (id: string) => void;
  selectedScenarioId: string;
  setSelectedScenarioId: (id: string) => void;

  // Actions
  cloneScenario: (id: string) => void;
  deleteScenario: (id: string) => void;

  // Loading states
  populationsLoading: boolean;
  templatesLoading: boolean;
  parametersLoading: boolean;

  // Refetch
  refetchPopulations: () => Promise<void>;
  refetchTemplates: () => Promise<void>;

  // Data fusion (Story 17.1)
  dataFusionSources: Record<string, MockDataSource[]>;
  dataFusionMethods: MockMergeMethod[];
  dataFusionResult: GenerationResult | null;
  setDataFusionResult: (result: GenerationResult | null) => void;
  dataFusionSourcesLoading: boolean;

  // Portfolios (Story 17.2)
  portfolios: PortfolioListItem[];
  portfoliosLoading: boolean;
  refetchPortfolios: () => Promise<void>;

  // Results (Story 17.3)
  results: ResultListItem[];
  resultsLoading: boolean;
  refetchResults: () => Promise<void>;
  selectedPortfolioName: string | null;
  setSelectedPortfolioName: (name: string | null) => void;

  // Comparison (Story 17.4)
  selectedComparisonRunIds: string[];
  setSelectedComparisonRunIds: (ids: string[]) => void;

  // Execution matrix (Story 20.6, AC-1, AC-3)
  executionMatrix: Record<string, Record<string, import("@/api/types").ExecutionMatrixCell>>;
  updateExecutionCell: (
    scenarioId: string,
    populationId: string,
    update: Partial<import("@/api/types").ExecutionMatrixCell>,
  ) => void;

  // API connection status
  apiConnected: boolean;
}

const AppContext = createContext<AppState | null>(null);

export function useAppState(): AppState {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useAppState must be used within AppProvider");
  return ctx;
}

// ============================================================================
// Provider
// ============================================================================

export function AppProvider({ children }: { children: ReactNode }) {
  // Auth state
  const [isAuthenticated, setIsAuthenticated] = useState(() => !!getAuthToken());
  const [authLoading, setAuthLoading] = useState(false);

  // Global 401 handler — any apiFetch 401 forces back to password prompt
  useEffect(() => {
    setOnAuthInvalid(() => {
      setIsAuthenticated(false);
      initializedRef.current = false;
    });
    return () => { setOnAuthInvalid(null); };
  }, []);

  const authenticate = useCallback(async (password: string): Promise<string | null> => {
    setAuthLoading(true);
    try {
      const response = await login(password);
      setAuthToken(response.token);
      setIsAuthenticated(true);
      return null;
    } catch (err) {
      return err instanceof Error ? err.message : "Login failed";
    } finally {
      setAuthLoading(false);
    }
  }, []);

  const logout = useCallback(() => {
    apiLogout();  // revoke token server-side (best-effort)
    setAuthToken(null);
    setIsAuthenticated(false);
    initializedRef.current = false;
  }, []);

  // ============================================================================
  // Stage routing — hash-based (Story 20.1, AC-2)
  // ============================================================================

  const [activeStage, setActiveStage] = useState<StageKey>("policies");
  const [activeSubView, setActiveSubView] = useState<SubView | null>(null);

  useEffect(() => {
    function onHashChange() {
      const hash = window.location.hash.slice(1); // remove leading #
      const [stage, sub] = hash.split("/");

      if (stage && isValidStage(stage)) {
        setActiveStage(stage);

        // Story 27.8: Migrate legacy Population sub-view values
        let subView: SubView | null = null;
        // Check for legacy Population sub-view values FIRST (before isValidSubView check)
        // This ensures migration happens even for legacy values still in VALID_SUBVIEWS
        if (stage === "population" && sub) {
          const migrated = LEGACY_POPULATION_SUBVIEW_MAP[sub];
          if (migrated) {
            subView = migrated;
          } else if (isValidSubView(sub)) {
            subView = sub;
          }
        } else if (sub && isValidSubView(sub)) {
          subView = sub;
        }

        setActiveSubView(subView);
      } else {
        // Empty hash or unknown stage → default to policies
        setActiveStage("policies");
        setActiveSubView(null);
      }
    }
    window.addEventListener("hashchange", onHashChange);
    onHashChange(); // read initial hash on mount
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const navigateTo = useCallback((stage: StageKey, subView?: SubView | null) => {
    const hash = subView ? `${stage}/${subView}` : stage;
    window.location.hash = hash;
    // hashchange event fires automatically, updating state via the listener above
  }, []);

  // ============================================================================
  // Canonical scenario state — (Story 20.1, AC-3)
  // ============================================================================

  const [activeScenario, setActiveScenario] = useState<WorkspaceScenario | null>(null);
  // Counts the scenarios opened, so that step 1 starts again from the policies of the one just opened
  const [scenarioOpenings, setScenarioOpenings] = useState(0);
  const openScenario = useCallback((scenario: WorkspaceScenario) => {
    setActiveScenario(scenario);
    setScenarioOpenings((count) => count + 1);
  }, []);

  const updateScenarioField = useCallback(<K extends keyof WorkspaceScenario>(
    field: K,
    value: WorkspaceScenario[K],
    scenarioId?: string,
    unless?: (now: WorkspaceScenario) => boolean,
  ) => {
    setActiveScenario((current) => {
      if (!current) return null;
      if (scenarioId && scenarioId !== current.id) return current;
      if (unless?.(current)) return current;

      // Story 22.3: Track manual edits to the name field
      if (field === "name" && current.id) {
        // Don't mark demo scenario as manually edited (should always get auto-updates)
        if (current.id !== DEMO_SCENARIO_ID) {
          setManuallyEditedScenarioNames((prev) => {
            // Avoid creating new Set if ID already exists (performance optimization)
            if (prev.has(current.id)) return prev;

            const updated = new Set(prev);
            updated.add(current.id);
            // Persist to localStorage
            saveManuallyEditedNames(updated);
            return updated;
          });
        }
      }

      // Story 27.13: Clear manual-edit lock when portfolioName changes
      // When a user explicitly changes the portfolio, this signals intent to
      // re-enable auto-naming for that scenario.
      if (field === "portfolioName" && current.id) {
        setManuallyEditedScenarioNames((prev) => {
          // Avoid creating new Set if ID is not present (performance optimization)
          if (!prev.has(current.id)) return prev;

          const updated = new Set(prev);
          updated.delete(current.id);
          // Persist to localStorage
          saveManuallyEditedNames(updated);
          return updated;
        });
      }
      // Note: We do NOT clear the lock for populationIds changes - those are more
      // exploratory and shouldn't override manual name curation (regression test in Task 2.4)

      const nextScenario: WorkspaceScenario = { ...current, [field]: value };

      // Story 27.6: mark stages as touched when the user makes an explicit
      // durable scenario change for that stage.
      const touchedStage =
        field === "portfolioName" || field === "unsavedPolicies" ? "policies"
          : field === "populationIds" ? "population"
            : field === "engineConfig" ? "engine"
              : null;

      if (touchedStage !== null) {
        nextScenario.stageTouched = {
          ...(current.stageTouched ?? {}),
          [touchedStage]: true,
        };
      }

      return nextScenario;
    });
  }, []);

  // ============================================================================
  // Scenario persistence — (Story 20.2, AC-2, AC-5)
  // ============================================================================

  // Gate that ensures the initialization effect fires exactly once per auth session
  // and prevents persistence effects from overwriting restored state before init completes.
  const initializedRef = useRef(false);

  // Story 27.13: Track when the default-selection effect is running
  // This prevents auto-renaming restored scenarios when the default population is selected
  const isDefaultPopulationSelection = useRef(false);
  // Story 27.13: Track restoration timestamp to detect scenarios just loaded from storage
  // This prevents auto-renaming during the race condition window between activation and default selection
  const lastRestoreTimestamp = useRef(0);
  // Story 27.13: Track whether we've seen the current scenario ID in the auto-name effect
  // This allows us to protect the FIRST effect run after activation (for default selection)
  // but allow subsequent runs (for explicit user actions)
  const seenScenarioIdsInAutoName = useRef(new Set<string>());

  // Saved scenarios React state (lazy-initialized from localStorage)
  const [savedScenarios, setSavedScenarios] = useState<WorkspaceScenario[]>(() => getSavedScenarios());

  // Story 22.3: Track scenario IDs with manually edited names (lazy-initialized from localStorage)
  const [manuallyEditedScenarioNames, setManuallyEditedScenarioNames] = useState<Set<string>>(
    () => getManuallyEditedNames(),
  );

  const refreshSavedScenarios = useCallback(
    () => setSavedScenarios(getSavedScenarios()),
    [],
  );

  // Initialization effect — first-launch vs returning-user
  // Runs after hash routing is set up (above) but before mock-data warning (below).
  useEffect(() => {
    if (!isAuthenticated) return;
    if (initializedRef.current) return;
    initializedRef.current = true;
    // A link to a screen, such as #results/comparison, wins over the screen open last time.
    const linkedStage = isValidStage(window.location.hash.slice(1).split("/")[0]);

    if (isFirstLaunch()) {
      // First launch: load demo scenario
      const demo = createDemoScenario();
      openScenario(demo);
      setSelectedTemplateId(DEMO_TEMPLATE_ID);
      setSelectedPopulationId(DEMO_POPULATION_ID);
      markLaunched();
      if (!linkedStage) navigateTo("results", "runner");
    } else {
      // Returning user: restore saved scenario
      const saved = loadScenario();
      if (saved) {
        // Story 27.13: Record restoration timestamp to prevent auto-renaming
        lastRestoreTimestamp.current = Date.now();
        openScenario(saved);
        // Sync legacy selectors to the restored scenario's values
        if (saved.policyType) setSelectedTemplateId(saved.policyType);
        if (saved.populationIds.length > 0) setSelectedPopulationId(saved.populationIds[0]);
      } else {
        // localStorage externally cleared — fall back to demo (do NOT call markLaunched)
        const demo = createDemoScenario();
        openScenario(demo);
        setSelectedTemplateId(DEMO_TEMPLATE_ID);
        setSelectedPopulationId(DEMO_POPULATION_ID);
      }
      const savedStage = loadStage();
      if (linkedStage) return;
      if (savedStage) navigateTo(savedStage);
      else navigateTo("results", "runner");
    }
  }, [isAuthenticated, navigateTo, openScenario]);

  // Persist activeScenario to localStorage whenever it changes (after init)
  useEffect(() => {
    if (!isAuthenticated || !initializedRef.current) return;
    persistScenario(activeScenario);
  }, [activeScenario, isAuthenticated]);

  // Story 27.13: Clear seen scenario IDs when activeScenario changes to null
  // This resets the tracking for the next scenario
  useEffect(() => {
    if (!activeScenario) {
      seenScenarioIdsInAutoName.current.clear();
    }
  }, [activeScenario?.id]);

  // Persist activeStage to localStorage whenever it changes (after init)
  useEffect(() => {
    if (!isAuthenticated || !initializedRef.current) return;
    persistStage(activeStage);
  }, [activeStage, isAuthenticated]);

  // ============================================================================
  // API health check — pings /api/health to determine real connectivity
  // ============================================================================

  const [apiConnected, setApiConnected] = useState(false);

  useEffect(() => {
    if (!isAuthenticated) {
      setApiConnected(false);
      return;
    }

    let cancelled = false;

    const check = async () => {
      try {
        const res = await fetch("/api/health", { method: "GET" });
        if (!cancelled) setApiConnected(res.ok);
      } catch {
        if (!cancelled) setApiConnected(false);
      }
    };

    // Check immediately on auth, then every 30s
    check();
    const id = setInterval(check, 30_000);
    return () => { cancelled = true; clearInterval(id); };
  }, [isAuthenticated]);

  // ============================================================================
  // Data hooks
  // ============================================================================

  const { populations, loading: populationsLoading, refetch: refetchPopulations } = usePopulations();
  const { templates, loading: templatesLoading, refetch: refetchTemplates } = useTemplates();

  // Data fusion hooks (Story 17.1)
  const { sources: dataFusionSources, loading: dataFusionSourcesLoading, refetch: refetchDataFusionSources } = useDataSources();
  const { methods: dataFusionMethods, refetch: refetchDataFusionMethods } = useMergeMethods();
  const [dataFusionResult, setDataFusionResult] = useState<GenerationResult | null>(null);

  // Portfolio hooks (Story 17.2)
  const { portfolios, loading: portfoliosLoading, refetch: refetchPortfolios } = usePortfolios();

  // Results hooks (Story 17.3)
  const { results, loading: resultsLoading, refetch: refetchResults } = useResults();
  const [selectedPortfolioName, setSelectedPortfolioName] = useState<string | null>(null);

  // Comparison state (Story 17.4)
  const [selectedComparisonRunIds, setSelectedComparisonRunIds] = useState<string[]>([]);

  // Execution matrix state (Story 20.6, AC-1, AC-3)
  const [executionMatrix, setExecutionMatrix] = useState<
    Record<string, Record<string, import("@/api/types").ExecutionMatrixCell>>
  >({});

  const updateExecutionCell = useCallback((
    scenarioId: string,
    populationId: string,
    update: Partial<import("@/api/types").ExecutionMatrixCell>,
  ) => {
    setExecutionMatrix((prev) => ({
      ...prev,
      [scenarioId]: {
        ...(prev[scenarioId] || {}),
        [populationId]: {
          ...(prev[scenarioId]?.[populationId] || {
            scenarioId,
            populationId,
            status: "NOT_EXECUTED" as const,
          }),
          ...update,
        },
      },
    }));
  }, []);

  // Selections
  const [selectedPopulationId, setSelectedPopulationId] = useState("");
  const [selectedTemplateId, setSelectedTemplateId] = useState("");
  const [selectedScenarioId, setSelectedScenarioId] = useState("");
  const [scenarios, setScenarios] = useState<Scenario[]>([]);

  // Template details
  const { parameters: templateParams, defaultValues, loading: parametersLoading, refetch: refetchParams } = useTemplateDetails(selectedTemplateId);
  const [parameterValues, setParameterValues] = useState<Record<string, number>>({});

  // Set initial selection once populations/templates are loaded
  useEffect(() => {
    if (!populationsLoading && populations.length > 0 && !selectedPopulationId) {
      // Story 27.13: Mark this as a default selection (implicit, not user action)
      isDefaultPopulationSelection.current = true;
      setSelectedPopulationId(populations[0].id);
    }
  }, [populations, populationsLoading, selectedPopulationId]);

  useEffect(() => {
    if (!templatesLoading && templates.length > 0 && !selectedTemplateId) {
      setSelectedTemplateId(templates[0].id);
    }
  }, [templates, templatesLoading, selectedTemplateId]);

  // Fetch template details when template selection changes
  useEffect(() => {
    if (selectedTemplateId && isAuthenticated) {
      refetchParams().catch(() => {});
    }
  }, [selectedTemplateId, isAuthenticated, refetchParams]);

  // Update parameter values when template defaults change
  useEffect(() => {
    if (Object.keys(defaultValues).length > 0) {
      setParameterValues(defaultValues);
    }
  }, [defaultValues]);

  // Fetch data on auth
  useEffect(() => {
    if (isAuthenticated) {
      refetchPopulations().catch(() => {});
      refetchTemplates().catch(() => {});
      refetchDataFusionSources().catch(() => {});
      refetchDataFusionMethods().catch(() => {});
      refetchPortfolios().catch(() => {});
      refetchResults().catch(() => {});
    }
  }, [isAuthenticated, refetchPopulations, refetchTemplates, refetchDataFusionSources, refetchDataFusionMethods, refetchPortfolios, refetchResults]);

  // Story 22.3: Auto-update scenario name when portfolio or population context changes
  // Only applies if the scenario name hasn't been manually edited and it's not the demo scenario
  useEffect(() => {
    if (!activeScenario) return; // Null guard - no active scenario to update

    const demoId = DEMO_SCENARIO_ID;
    const isManuallyEdited = manuallyEditedScenarioNames.has(activeScenario.id);
    const isDemo = activeScenario.id === demoId;

    // Preserve the curated first-launch demo name; auto-naming is for user scenarios.
    if (isDemo) {
      // Story 27.13: Clear flag on early return to prevent leak
      isDefaultPopulationSelection.current = false;
      return;
    }

    // Skip auto-update if name was manually edited.
    if (isManuallyEdited) {
      // Story 27.13: Clear flag on early return to prevent leak
      isDefaultPopulationSelection.current = false;
      return;
    }

    // Story 27.13: Capture default selection flag at effect execution time
    // This prevents race conditions where the flag is cleared before the updater runs
    const capturedIsDefaultSelection = isDefaultPopulationSelection.current;

    // Story 27.13: Detect recently restored scenarios (via loadSavedScenario within 100ms)
    const now = Date.now();
    const isRecentlyRestored = (now - lastRestoreTimestamp.current) < 100;

    // Story 27.13: Track whether this is the first time we're seeing this scenario ID
    // This allows us to protect the FIRST effect run after activation (for default selection)
    // but allow subsequent runs (for explicit user actions like population/portfolio changes)
    const isFirstRunForScenario = !seenScenarioIdsInAutoName.current.has(activeScenario.id);

    // Generate suggested name from current context
    const suggestedName = generateScenarioSuggestion(
      selectedPortfolioName,
      selectedPopulationId,
      populations,
      templates,
      [], // Composition not available in AppContext
    );

    // Story 27.13: Move equality check AND isDefaultName check inside functional updater
    // to avoid stale closure on activeScenario.name. Using prev.name ensures we read
    // the latest scenario state, not the closure-captured value.
    setActiveScenario((prev) => {
      if (!prev || suggestedName === prev.name) return prev;

      // Check if this is a default name using prev.name (stale-closure-safe)
      const isDefaultName = prev.name === "Untitled Scenario" ||
                          prev.name.startsWith("Untitled (");

      // Skip auto-rename for default population selection with curated name
      // This prevents overwriting restored scenario names when the default population is selected
      if (capturedIsDefaultSelection && !isDefaultName) return prev;

      // Skip auto-rename for first effect run after activation/restore with non-default names
      // This prevents race conditions between scenario activation and default selection
      // Subsequent runs (for explicit user actions) are allowed
      if ((isRecentlyRestored || isFirstRunForScenario) && !isDefaultName) return prev;

      return { ...prev, name: suggestedName };
    });

    // Story 27.13: Mark this scenario ID as seen in auto-name effect
    // This allows subsequent effect runs to proceed with renames
    seenScenarioIdsInAutoName.current.add(activeScenario.id);

    // Clear the flag after the effect completes
    isDefaultPopulationSelection.current = false;
    // eslint-disable-next-line react-hooks/exhaustive-deps
    // Story 27.13: activeScenario object reference is intentionally omitted to avoid stale closure.
    // Individual derived fields (id, portfolioName, populationIds) are in the dep array.
    // We use functional updater to read prev.name instead of activeScenario.name.
  }, [
    activeScenario?.portfolioName,
    activeScenario?.populationIds,
    activeScenario?.id,
    selectedPortfolioName,
    selectedPopulationId,
    populations,
    templates,
    manuallyEditedScenarioNames,
  ]);

  // ============================================================================
  // Scenario entry flow actions — (Story 20.2, AC-3)
  // ============================================================================

  const saveCurrentScenario = useCallback(() => {
    if (!activeScenario) return;
    saveScenarioToList(activeScenario);
    refreshSavedScenarios();
    toast.success("Scenario saved");
  }, [activeScenario, refreshSavedScenarios]);

  const loadSavedScenario = useCallback((id: string) => {
    const list = getSavedScenarios();
    const found = list.find((s) => s.id === id);
    if (found) {
      // Story 27.13: Record restoration timestamp to prevent auto-renaming during
      // the race condition window between scenario activation and default selection
      lastRestoreTimestamp.current = Date.now();
      openScenario(found);
      // Sync legacy selectors to the loaded scenario's values
      if (found.policyType) setSelectedTemplateId(found.policyType);
      if (found.populationIds.length > 0) setSelectedPopulationId(found.populationIds[0]);
      navigateTo("policies");
    }
  }, [navigateTo, openScenario]);

  const resetToDemo = useCallback(() => {
    openScenario(createDemoScenario());
    setSelectedTemplateId(DEMO_TEMPLATE_ID);
    setSelectedPopulationId(DEMO_POPULATION_ID);
    navigateTo("results", "runner");
    toast.info("Demo scenario loaded");
  }, [navigateTo, openScenario]);

  const loadFullDemo = useCallback(() => {
    // Story 27.6: Load demo with all stages touched (for "Try the demo" button)
    const fullDemo = createFullDemoScenario();
    openScenario(fullDemo);
    setSelectedTemplateId(DEMO_TEMPLATE_ID);
    setSelectedPopulationId(DEMO_POPULATION_ID);
    navigateTo("results", "runner");
    toast.info("Demo scenario loaded with pre-selected population and skipped decisions");
  }, [navigateTo, openScenario]);

  const createNewScenario = useCallback((templateId?: string) => {
    // Story 22.3: Generate scenario name from current context
    // Story 27.13: Pass null for portfolioName since new scenarios have no portfolio
    const suggestedName = generateScenarioSuggestion(
      null, // Story 27.13: New scenarios have no portfolio, use null instead of selectedPortfolioName
      selectedPopulationId,
      populations,
      templates,
      [], // Composition not available in AppContext; portfolioName is used instead
    );

    const newScenario: WorkspaceScenario = {
      id: crypto.randomUUID(),
      name: suggestedName,
      version: "1.0",
      status: "draft",
      isBaseline: false,
      baselineRef: null,
      portfolioName: null,
      populationIds: selectedPopulationId ? [selectedPopulationId] : [],
      engineConfig: {
        startYear: 2026,  // first year of the shipped carbon taxes: a year without a rate is refused
        endYear: 2031,
        seed: null,
        investmentDecisionsEnabled: null,  // Story 27.6: null = not started (not false)
        logitModel: null,
        discountRate: 0.03,
        tasteParameters: null,  // Story 22.6
        calibrationState: "not_configured",  // Story 22.6
      },
      policyType: templateId ?? null,
      lastRunId: null,
      stageTouched: {},  // Story 27.6: explicit empty stageTouched for new scenarios
    };
    openScenario(newScenario);
    // Story 27.13: Reset selectedPortfolioName for UI state hygiene
    setSelectedPortfolioName(null);
    if (templateId) {
      setSelectedTemplateId(templateId);
    }
    navigateTo("policies");
  }, [navigateTo, openScenario, selectedPopulationId, populations, templates]);

  const cloneCurrentScenario = useCallback(() => {
    if (!activeScenario) return;

    // Story 22.3: Use collision handling for clone names
    const existingNames = new Set(savedScenarios.map((s) => s.name));
    const cloneName = generateScenarioCloneName(activeScenario.name, existingNames);

    const cloned: WorkspaceScenario = {
      ...activeScenario,
      id: crypto.randomUUID(),
      name: cloneName,
    };
    openScenario(cloned);

    // Story 27.13: Reset selectedPortfolioName for UI state hygiene
    setSelectedPortfolioName(null);

    // Story 22.3: Mark cloned name as manually edited (cloned name is "manual" by definition)
    setManuallyEditedScenarioNames((prev) => {
      // Avoid creating new Set if ID already exists (performance optimization)
      if (prev.has(cloned.id)) return prev;

      const updated = new Set(prev);
      updated.add(cloned.id);
      // Persist to localStorage
      saveManuallyEditedNames(updated);
      return updated;
    });

    toast.success("Scenario cloned");
  }, [activeScenario, openScenario, savedScenarios]);

  const selectTemplate = useCallback((id: string) => {
    setSelectedTemplateId(id);
  }, []);

  const setParameterValue = useCallback((id: string, value: number) => {
    setParameterValues((current) => ({ ...current, [id]: value }));
  }, []);

  const cloneScenario = useCallback((id: string) => {
    const source = scenarios.find((s) => s.id === id);
    if (!source) return;
    const existingCount = scenarios.filter((s) => !s.isBaseline).length;
    const newId = `reform-${String.fromCharCode(97 + existingCount)}`;
    const cloneName = `${source.name} (copy)`;
    const cloned: Scenario = {
      ...source,
      id: newId,
      name: cloneName,
      status: "draft",
      isBaseline: false,
      linkedBaseline: source.isBaseline ? source.id : source.linkedBaseline,
      lastRun: undefined,
    };
    setScenarios((current) => [...current, cloned]);
    setSelectedScenarioId(newId);

    // Clone on backend (fire-and-forget for MVP)
    apiCloneScenario(id, cloneName).catch(() => {
      // Non-fatal: local clone still works
    });
  }, [scenarios]);

  const deleteScenario = useCallback((id: string) => {
    setScenarios((current) => current.filter((s) => s.id !== id));
    if (selectedScenarioId === id) {
      setSelectedScenarioId("baseline");
    }

    // Story 22.3: Clean up manually edited names set when scenario is deleted
    setManuallyEditedScenarioNames((prev) => {
      const updated = new Set(prev);
      updated.delete(id);
      // Persist to localStorage
      saveManuallyEditedNames(updated);
      return updated;
    });
  }, [selectedScenarioId]);

  const value = useMemo<AppState>(
    () => ({
      isAuthenticated,
      authLoading,
      authenticate,
      logout,
      activeStage,
      activeSubView,
      navigateTo,
      activeScenario,
      setActiveScenario,
      scenarioOpenings,
      updateScenarioField,
      savedScenarios,
      saveCurrentScenario,
      loadSavedScenario,
      resetToDemo,
      loadFullDemo,
      createNewScenario,
      cloneCurrentScenario,
      populations,
      templates,
      parameters: templateParams,
      parameterValues,
      setParameterValue,
      scenarios,
      selectedPopulationId,
      setSelectedPopulationId,
      selectedTemplateId,
      selectTemplate,
      selectedScenarioId,
      setSelectedScenarioId,
      cloneScenario,
      deleteScenario,
      populationsLoading,
      templatesLoading,
      parametersLoading,
      refetchPopulations,
      refetchTemplates,
      dataFusionSources,
      dataFusionMethods,
      dataFusionResult,
      setDataFusionResult,
      dataFusionSourcesLoading,
      portfolios,
      portfoliosLoading,
      refetchPortfolios,
      results,
      resultsLoading,
      refetchResults,
      selectedPortfolioName,
      setSelectedPortfolioName,
      selectedComparisonRunIds,
      setSelectedComparisonRunIds,
      executionMatrix,
      updateExecutionCell,
      apiConnected,
    }),
    [
      isAuthenticated, authLoading, authenticate, logout,
      activeStage, activeSubView, navigateTo,
      activeScenario, setActiveScenario, scenarioOpenings, updateScenarioField,
      savedScenarios, saveCurrentScenario, loadSavedScenario, resetToDemo, loadFullDemo, createNewScenario, cloneCurrentScenario,
      populations, templates, templateParams, parameterValues, setParameterValue,
      scenarios,
      selectedPopulationId, selectedTemplateId, selectTemplate,
      selectedScenarioId,
      cloneScenario, deleteScenario,
      populationsLoading, templatesLoading, parametersLoading,
      refetchPopulations, refetchTemplates,
      dataFusionSources, dataFusionMethods, dataFusionResult, setDataFusionResult, dataFusionSourcesLoading,
      portfolios, portfoliosLoading, refetchPortfolios,
      results, resultsLoading, refetchResults,
      selectedPortfolioName, setSelectedPortfolioName,
      selectedComparisonRunIds, setSelectedComparisonRunIds,
      executionMatrix, updateExecutionCell,
      apiConnected,
    ],
  );

  return <AppContext value={value}>{children}</AppContext>;
}
