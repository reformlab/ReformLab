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
import { COMPARISON_POINTS } from "@/components/simulation/effects";
import { scenarioPolicy } from "@/utils/scenarioPolicy";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";

// ============================================================================
// Types
// ============================================================================

interface RunSummaryPanelProps {
  scenario: WorkspaceScenario | null;
  populations: Population[];
  portfolios: PortfolioListItem[];
}

// ============================================================================
// Component
// ============================================================================

export function RunSummaryPanel({ scenario, populations, portfolios }: RunSummaryPanelProps) {
  if (!scenario) {
    return (
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm text-slate-500">
        No active scenario.
      </div>
    );
  }

  const { engineConfig, populationIds, isBaseline, baselineRef, name, status } = scenario;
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
  const { name: policyName, unsaved } = scenarioPolicy(scenario);
  const policyCount = unsaved?.length ?? portfolios.find((p) => p.name === policyName)?.policy_count;

  // Population names
  const selectedPops = populationIds.map((id) => populations.find((p) => p.id === id)).filter(Boolean);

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
        {policyName ? (
          <span className="text-slate-700">
            {policyName}
            {policyCount ? ` (${policyCount} ${policyCount === 1 ? "policy" : "policies"})` : ""}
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

      <div className="flex justify-between">
        <span className="text-slate-500">Investment decisions</span>
        <span className="text-slate-700">{engineConfig.investmentDecisions ? "Simulated" : "Not simulated"}</span>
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
