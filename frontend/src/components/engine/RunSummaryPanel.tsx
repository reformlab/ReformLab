// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Pre-flight scenario summary card for Stage 3 (Scenario).
 *
 * Compact read-only summary of what will be computed: scenario name, portfolio,
 * population(s), time horizon, investment decisions, seed, and estimated runs.
 *
 * Story 20.5 — AC-3.
 */

import type { WorkspaceScenario } from "@/types/workspace";
import type { PortfolioListItem } from "@/api/types";
import type { Population } from "@/data/mock-data";
import type { GenerationResult } from "@/api/types";
import { COMPARISON_POINTS } from "@/components/simulation/effects";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";

// ============================================================================
// Types
// ============================================================================

interface RunSummaryPanelProps {
  scenario: WorkspaceScenario | null;
  populations: Population[];
  portfolios: PortfolioListItem[];
  dataFusionResult: GenerationResult | null;
}

// ============================================================================
// Component
// ============================================================================

export function RunSummaryPanel({ scenario, populations, portfolios, dataFusionResult }: RunSummaryPanelProps) {
  if (!scenario) {
    return (
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm text-slate-500">
        No active scenario.
      </div>
    );
  }

  const { engineConfig, populationIds, portfolioName, isBaseline, baselineRef, name, status } = scenario;
  const { startYear, endYear, seed } = engineConfig;

  // Status badge variant
  const statusVariant: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
    draft: "secondary",
    ready: "default",
    running: "outline",
    completed: "default",
    failed: "destructive",
  };

  // Portfolio info
  const portfolio = portfolioName ? portfolios.find((p) => p.name === portfolioName) : null;

  // Population names
  const allPopulations: { id: string; name: string; households: number }[] = [
    ...populations.map((p) => ({ id: p.id, name: p.name, households: p.households })),
    ...(dataFusionResult ? [{ id: "data-fusion-result", name: "Fused Population", households: dataFusionResult.summary.record_count }] : []),
  ];

  const selectedPops = populationIds.map((id) => allPopulations.find((p) => p.id === id)).filter(Boolean);

  // Time horizon
  const horizonYears = endYear - startYear + 1;
  const horizonValid = startYear < endYear && endYear - startYear <= 50;

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 text-sm space-y-3">
      {/* Header */}
      <div className="flex items-center justify-between gap-2">
        <span className="font-medium text-slate-900 truncate">{name}</span>
        <Badge variant={statusVariant[status] ?? "secondary"}>{status}</Badge>
      </div>

      <Separator />

      {/* Baseline indicator */}
      <div className="flex justify-between text-slate-600">
        <span className="text-slate-500">Type</span>
        <span>{isBaseline ? "[Baseline]" : `[Reform${baselineRef ? ` vs ${baselineRef}` : ""}]`}</span>
      </div>

      {/* Policy Set */}
      <div className="flex justify-between">
        <span className="text-slate-500">Policy Set</span>
        {portfolioName ? (
          <span className="text-slate-700">
            {portfolioName}
            {portfolio ? ` (${portfolio.policy_count} policies)` : ""}
          </span>
        ) : (
          <span className="text-red-500">— no policy set</span>
        )}
      </div>

      {/* Population(s) */}
      <div className="flex justify-between">
        <span className="text-slate-500">Population</span>
        {selectedPops.length > 0 ? (
          <span className="text-slate-700 text-right">
            {selectedPops.map((p, i) => (
              <span key={p!.id}>
                {p!.name} ({p!.households.toLocaleString()} rows)
                {i < selectedPops.length - 1 ? ", " : ""}
              </span>
            ))}
          </span>
        ) : (
          <span className="text-red-500">— no population</span>
        )}
      </div>

      {/* Time horizon */}
      <div className="flex justify-between">
        <span className="text-slate-500">Time horizon</span>
        {horizonValid ? (
          <span className="text-slate-700">
            {startYear} – {endYear} ({horizonYears} years)
          </span>
        ) : (
          <span className="text-red-500">
            {startYear >= endYear ? "Invalid range" : "Range too large (>50yr)"}
          </span>
        )}
      </div>

      <div className="flex justify-between">
        <span className="text-slate-500">Compared with</span>
        <span className="text-slate-700">{COMPARISON_POINTS[engineConfig.compareWith ?? "current_law"]}</span>
      </div>

      {/* Seed */}
      <div className="flex justify-between">
        <span className="text-slate-500">Seed</span>
        <span className="text-slate-700">
          {seed !== null ? `Fixed (seed: ${seed})` : "Random"}
        </span>
      </div>
    </div>
  );
}
