// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Data fetching hooks for the ReformLab API. */

import { useCallback, useEffect, useState } from "react";

import { listPopulations, getPopulationPreview, getPopulationProfile, getPopulationCrosstab } from "@/api/populations";
import { listTemplates, getTemplate } from "@/api/templates";
import { listScenarios as apiListScenarios } from "@/api/scenarios";
import { listDataSources, listMergeMethods, getDataSourcePreview, getDataSourceProfile } from "@/api/data-fusion";
import { listPortfolios as apiListPortfolios, validatePortfolio as apiValidatePortfolio } from "@/api/portfolios";
import { listResults as apiListResults, deleteResult as apiDeleteResult } from "@/api/results";
import { AuthError } from "@/api/client";
import { reasonOf } from "@/components/simulation/effects";
import type {
  PopulationLibraryItem,
  TemplateListItem,
  TemplateDetailResponse,
  PortfolioListItem,
  ValidatePortfolioRequest,
  ValidatePortfolioResponse,
  ResultListItem,
} from "@/api/types";
import type { Template, Parameter, MockDataSource, MockMergeMethod } from "@/data/mock-data";

// ============================================================================
// Populations
// ============================================================================

export function usePopulations() {
  const [populations, setPopulations] = useState<PopulationLibraryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const fetch = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const items = await listPopulations();
      setPopulations(items);
    } catch (err) {
      if (err instanceof AuthError) throw err;
      setError(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setLoading(false);
    }
  }, []);

  return { populations, loading, error, refetch: fetch };
}

// ============================================================================
// Templates
// ============================================================================

export function useTemplates() {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const fetch = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const items = await listTemplates();
      setTemplates(items.map(mapTemplate));
    } catch (err) {
      if (err instanceof AuthError) throw err;
      setError(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setLoading(false);
    }
  }, []);

  return { templates, loading, error, refetch: fetch };
}

function mapTemplate(item: TemplateListItem): Template {
  return {
    id: item.id,
    name: item.name,
    type: item.type,
    parameterCount: item.parameter_count,
    description: item.description,
    parameterGroups: item.parameter_groups,
    is_custom: item.is_custom,
    // Story 24.1 / AC-1: Include runtime availability metadata in mapping
    runtime_availability: item.runtime_availability,
    availability_reason: item.availability_reason,
    // Story 25.1 / Task 2.4: Pass category_id through mapping
    category_id: item.category_id,
  };
}

// ============================================================================
// Template details (parameters)
// ============================================================================

export function useTemplateDetails(templateId: string) {
  const [parameters, setParameters] = useState<Parameter[]>([]);
  const [defaultValues, setDefaultValues] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const fetch = useCallback(async () => {
    if (!templateId) return;
    setLoading(true);
    setError(null);
    try {
      const detail = await getTemplate(templateId);
      const mapped = mapTemplateParameters(detail);
      if (mapped.length > 0) {
        setParameters(mapped);
        setDefaultValues(
          Object.fromEntries(mapped.map((p) => [p.id, p.value])),
        );
      }
    } catch (err) {
      if (err instanceof AuthError) throw err;
      setError(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setLoading(false);
    }
  }, [templateId]);

  return { parameters, defaultValues, loading, error, refetch: fetch };
}

/** Map template detail response to Parameter[] with group field — exported for template policy scaffolding (Story 27.4). */
export function mapTemplateParameters(detail: TemplateDetailResponse): Parameter[] {
  const params: Parameter[] = [];
  const defaults = detail.default_policy;

  for (const [key, value] of Object.entries(defaults)) {
    if (typeof value !== "number") continue;

    // Infer parameter metadata from key name
    const label = key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
    const unit = inferUnit(key);
    const group = inferGroup(key, detail.parameter_groups);

    params.push({
      id: key,
      label,
      value,
      baseline: value,
      unit,
      group,
      type: value > 100 || key.includes("threshold") || key.includes("ceiling") ? "number" : "slider",
      min: 0,
      max: value > 100 ? value * 3 : value > 1 ? value * 5 : 1,
    });
  }

  return params;
}

function inferUnit(key: string): string {
  if (key.includes("rate") && !key.includes("growth")) return "%";
  if (key.includes("growth")) return "EUR/yr";
  if (key.includes("threshold") || key.includes("ceiling") || key.includes("dividend")) return "EUR";
  if (key.includes("year") || key.includes("period")) return "years";
  return "";
}

function inferGroup(key: string, groups: string[]): string {
  if (key.includes("rate") || key.includes("tax")) return groups.find((g) => g.toLowerCase().includes("rate")) ?? "Tax Rates";
  if (key.includes("threshold") || key.includes("year") || key.includes("period") || key.includes("phase")) return groups.find((g) => g.toLowerCase().includes("threshold")) ?? "Thresholds";
  if (key.includes("dividend") || key.includes("rebate") || key.includes("subsidy") || key.includes("means") || key.includes("ceiling")) return groups.find((g) => g.toLowerCase().includes("redistribution")) ?? "Redistribution";
  return groups[0] ?? "General";
}

// ============================================================================
// Scenario list
// ============================================================================

export function useScenarioList() {
  const [scenarioNames, setScenarioNames] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const fetch = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const names = await apiListScenarios();
      setScenarioNames(names);
    } catch (err) {
      if (err instanceof AuthError) throw err;
      setError(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setLoading(false);
    }
  }, []);

  return { scenarioNames, loading, error, refetch: fetch };
}

// ============================================================================
// Data sources (data fusion)
// ============================================================================

export function useDataSources() {
  const [sources, setSources] = useState<Record<string, MockDataSource[]>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const fetch = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listDataSources();
      setSources(data as unknown as Record<string, MockDataSource[]>);
    } catch (err) {
      if (err instanceof AuthError) throw err;
      setError(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setLoading(false);
    }
  }, []);

  return { sources, loading, error, refetch: fetch };
}

// ============================================================================
// Merge methods (data fusion)
// ============================================================================

export function useMergeMethods() {
  const [methods, setMethods] = useState<MockMergeMethod[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const fetch = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listMergeMethods();
      setMethods(data as unknown as MockMergeMethod[]);
    } catch (err) {
      if (err instanceof AuthError) throw err;
      setError(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setLoading(false);
    }
  }, []);

  return { methods, loading, error, refetch: fetch };
}

// ============================================================================
// Portfolios (Story 17.2)
// ============================================================================

export function usePortfolios() {
  const [portfolios, setPortfolios] = useState<PortfolioListItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const fetch = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiListPortfolios();
      setPortfolios(data);
    } catch (err) {
      if (err instanceof AuthError) throw err;
      setError(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setLoading(false);
    }
  }, []);

  return { portfolios, loading, error, refetch: fetch };
}

// ============================================================================
// Results — Story 17.3
// ============================================================================

export function useResults() {
  const [results, setResults] = useState<ResultListItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const fetch = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiListResults();
      setResults(data);
    } catch (err) {
      if (err instanceof AuthError) throw err;
      setError(err instanceof Error ? err : new Error(String(err)));
      // Fall back to empty list rather than showing mock data
    } finally {
      setLoading(false);
    }
  }, []);

  const remove = useCallback(async (runId: string) => {
    await apiDeleteResult(runId);
    setResults((current) => current.filter((r) => r.run_id !== runId));
  }, []);

  return { results, loading, error, refetch: fetch, remove };
}

// ============================================================================
// Data explorer
// ============================================================================

/** What the server says about one table. No data until it has answered, and none when it cannot. */
export interface Dataset<T> {
  data: T | null;
  loading: boolean;
  /** Why the server could not give the data. */
  error: string | null;
}

/** Load a table each time its identifiers change. Nothing is loaded while one is missing. */
function useDataset<T>(load: (...ids: string[]) => Promise<T>, ...ids: (string | null)[]): Dataset<T> {
  const key = ids.includes(null) ? null : JSON.stringify(ids);
  const [answer, setAnswer] = useState<{ key: string | null; data: T | null; error: string | null }>({
    key: null,
    data: null,
    error: null,
  });

  useEffect(() => {
    if (key === null) return;
    let current = true;
    (async () => {
      try {
        const data = await load(...(JSON.parse(key) as string[]));
        if (current) setAnswer({ key, data: data ?? null, error: null });
      } catch (err) {
        if (current) setAnswer({ key, data: null, error: reasonOf(err) });
      }
    })();
    return () => { current = false; };
  }, [key, load]);

  if (key === null) return { data: null, loading: false, error: null };
  return answer.key === key
    ? { data: answer.data, loading: false, error: answer.error }
    : { data: null, loading: true, error: null };
}

const loadPopulationPreview = (id: string) => getPopulationPreview(id);

export function usePopulationPreview(id: string | null) {
  return useDataset(loadPopulationPreview, id);
}

export function usePopulationProfile(id: string | null) {
  return useDataset(getPopulationProfile, id);
}

export function usePopulationCrosstab(id: string | null, colA: string | null, colB: string | null) {
  return useDataset(getPopulationCrosstab, id, colA, colB);
}

const loadDataSourcePreview = (provider: string, datasetId: string) => getDataSourcePreview(provider, datasetId);

export function useDataSourcePreview(provider: string | null, datasetId: string | null) {
  return useDataset(loadDataSourcePreview, provider, datasetId);
}

export function useDataSourceProfile(provider: string | null, datasetId: string | null) {
  return useDataset(getDataSourceProfile, provider, datasetId);
}

export function useValidatePortfolio() {
  const [result, setResult] = useState<ValidatePortfolioResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const validate = useCallback(async (request: ValidatePortfolioRequest) => {
    setLoading(true);
    setError(null);
    try {
      const response = await apiValidatePortfolio(request);
      setResult(response);
      return response;
    } catch (err) {
      if (err instanceof AuthError) throw err;
      const e = err instanceof Error ? err : new Error(String(err));
      setError(e);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  return { result, loading, error, validate };
}
