// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** EngineStageScreen — Stage 3: Scenario Configuration.
 *
 * Two-column layout: left config form (time horizon, population, seed) + right
 * panel (RunSummaryPanel + ValidationGate). Toolbar shows scenario name (editable), Save, and Clone.
 */

import { useMemo } from "react";
import { Save, Copy } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { useAppState } from "@/contexts/AppContext";
import { getInvestmentDecisions } from "@/api/populations";
import { getGroupColumns } from "@/api/runs";
import { useAboutPopulation } from "@/hooks/useAboutPopulation";
import { InvestmentDecisions } from "@/components/engine/InvestmentDecisions";
import { ResultsKept } from "@/components/engine/ResultsKept";
import { RunSummaryPanel } from "@/components/engine/RunSummaryPanel";
import { ValidationGate } from "@/components/engine/ValidationGate";
import type { ComparisonPoint } from "@/api/types";
import type { EngineConfig } from "@/types/workspace";
import { sizeOf } from "@/utils/population";

// ============================================================================
// Component
// ============================================================================

export function EngineStageScreen() {
  const {
    activeScenario,
    updateScenarioField,
    saveCurrentScenario,
    cloneCurrentScenario,
    createNewScenario,
    navigateTo,
    populations,
    portfolios,
    setSelectedPopulationId,
  } = useAppState();

  // ============================================================================
  // Population list — hook must be before early return
  // ============================================================================

  // ============================================================================
  // Validation context — hook must be before early return
  // ============================================================================

  const investment = useAboutPopulation(activeScenario?.populationIds[0] ?? "", getInvestmentDecisions);
  const groupColumns = useAboutPopulation(activeScenario?.populationIds[0] ?? "", getGroupColumns);

  const validationContext = useMemo(() => ({
    scenario: activeScenario,
    populations,
    portfolios,
    investment,
    groupColumns,
  }), [activeScenario, populations, portfolios, investment, groupColumns]);

  // ============================================================================
  // Null state
  // ============================================================================

  if (!activeScenario) {
    return (
      <div className="flex flex-col items-center justify-center gap-4 p-12 text-center">
        <p className="text-slate-500">No active scenario.</p>
        <Button onClick={() => createNewScenario()}>Start a new scenario</Button>
      </div>
    );
  }

  const engineConfig = activeScenario.engineConfig;
  const { startYear, endYear, seed } = engineConfig;

  // Computed helpers
  const horizonValid = startYear < endYear && endYear - startYear <= 50;
  const horizonLabel = horizonValid
    ? `${endYear - startYear + 1} years simulated`
    : startYear >= endYear
      ? "End year must be after start year"
      : "Range too large (max 50 years)";

  const updateEngineConfig = (cfg: EngineConfig) => {
    updateScenarioField("engineConfig", cfg);
  };

  const primaryId = activeScenario.populationIds[0] ?? "";

  const handlePopulationChange = (id: string) => {
    updateScenarioField("populationIds", id ? [id] : []);
    setSelectedPopulationId(id);
  };

  // ============================================================================
  // Seed
  // ============================================================================

  const seedEnabled = seed !== null;

  const handleSeedToggle = (enabled: boolean) => {
    updateEngineConfig({ ...engineConfig, seed: enabled ? 42 : null });
  };

  const handleSeedValue = (value: number) => {
    updateEngineConfig({ ...engineConfig, seed: value });
  };

  // ============================================================================
  // Render
  // ============================================================================

  return (
    <div className="flex flex-col h-full">
      {/* ─── Toolbar ─────────────────────────────────────────────────────── */}
      <div className="flex items-center gap-3 px-6 py-3 border-b border-slate-200 bg-white">
        <Input
          key={activeScenario.id}
          className="max-w-xs font-medium"
          defaultValue={activeScenario.name}
          maxLength={80}
          aria-label="Scenario name"
          onBlur={(e) => {
            const v = e.target.value.trim();
            if (v && v !== activeScenario.name) updateScenarioField("name", v);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              const v = (e.target as HTMLInputElement).value.trim();
              if (v && v !== activeScenario.name) updateScenarioField("name", v);
              (e.target as HTMLInputElement).blur();
            }
          }}
        />
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            saveCurrentScenario();
          }}
        >
          <Save className="h-4 w-4 mr-1" />
          Save Scenario
        </Button>
        <Button
          variant="outline"
          size="sm"
          onClick={cloneCurrentScenario}
        >
          <Copy className="h-4 w-4 mr-1" />
          Clone Scenario
        </Button>
      </div>

      {/* ─── Body ────────────────────────────────────────────────────────── */}
      {/* Stack vertically on mobile, side-by-side on desktop */}
      <div className="flex flex-1 overflow-auto flex-col lg:flex-row">
        {/* Left: configuration form */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6 min-w-0">
          <h2 className="text-xl font-semibold text-slate-900">Scenario Configuration</h2>

          {/* Time Horizon */}
          <section className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-700">Time Horizon</h3>
            <div className="flex flex-wrap items-center gap-3">
              <div className="space-y-1">
                <label className="block text-xs text-slate-500">Start year</label>
                <Input
                  type="number"
                  min={1990}
                  max={2100}
                  value={startYear}
                  className="w-28"
                  aria-label="Start year"
                  onChange={(e) => {
                    const v = parseInt(e.target.value, 10);
                    if (!isNaN(v)) updateEngineConfig({ ...engineConfig, startYear: v });
                  }}
                />
              </div>
              <div className="space-y-1">
                <label className="block text-xs text-slate-500">End year</label>
                <Input
                  type="number"
                  min={1990}
                  max={2100}
                  value={endYear}
                  className="w-28"
                  aria-label="End year"
                  onChange={(e) => {
                    const v = parseInt(e.target.value, 10);
                    if (!isNaN(v)) updateEngineConfig({ ...engineConfig, endYear: v });
                  }}
                />
              </div>
            </div>
            <p className={`text-xs ${horizonValid ? "text-slate-500" : "text-red-600"}`}>
              {horizonLabel}
            </p>
          </section>

          <Separator />

          {/* Population */}
          <section className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-700">Population</h3>
            <div className="space-y-2">
              <div className="space-y-1">
                <label className="text-xs text-slate-500">Households simulated</label>
                <select
                  className="w-full rounded border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-slate-400"
                  value={primaryId}
                  aria-label="Population"
                  onChange={(e) => handlePopulationChange(e.target.value)}
                >
                  <option value="">— Select population —</option>
                  {populations.map((p) => (
                    <option key={p.id} value={p.id} disabled={p.problem !== null}>
                      {p.name} ({sizeOf(p)})
                    </option>
                  ))}
                </select>
              </div>

            </div>
          </section>

          <Separator />

          {/* What the effects are compared with */}
          <section className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-700">Comparison</h3>
            <div className="space-y-1">
              <label htmlFor="compare-with" className="block text-xs text-slate-500">Effects compared with</label>
              <Select
                id="compare-with"
                value={engineConfig.compareWith ?? "current_law"}
                onChange={(e) => {
                  updateEngineConfig({ ...engineConfig, compareWith: e.target.value as ComparisonPoint });
                }}
              >
                <option value="current_law">Today&apos;s law: the carbon tax already in fuel prices</option>
                <option value="no_carbon_tax">No carbon tax at all</option>
              </Select>
            </div>
          </section>

          <Separator />

          <InvestmentDecisions
            description={investment}
            hasPopulation={primaryId !== ""}
            startYear={startYear}
            enabled={engineConfig.investmentDecisions ?? false}
            onChange={(investmentDecisions) => { updateEngineConfig({ ...engineConfig, investmentDecisions }); }}
          />

          <Separator />

          <ResultsKept
            about={groupColumns}
            hasPopulation={primaryId !== ""}
            years={endYear - startYear + 1}
            keep={engineConfig.keep ?? "households"}
            groupBy={engineConfig.groupBy ?? []}
            onChange={(keep, groupBy) => { updateEngineConfig({ ...engineConfig, keep, groupBy }); }}
          />

          <Separator />

          {/* Random Seed */}
          <section className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-700">Random Seed</h3>
            <div className="flex flex-wrap items-center gap-3">
              <input
                type="checkbox"
                id="seed-enabled"
                className="rounded border-slate-300"
                checked={seedEnabled}
                onChange={(e) => handleSeedToggle(e.target.checked)}
                aria-label="Use deterministic seed"
              />
              <label htmlFor="seed-enabled" className="text-sm text-slate-700">
                Use deterministic seed
              </label>
              {seedEnabled && (
                <Input
                  type="number"
                  min={0}
                  className="w-28"
                  value={seed ?? 42}
                  aria-label="Seed value"
                  onChange={(e) => {
                    const v = parseInt(e.target.value, 10);
                    if (!isNaN(v)) handleSeedValue(v);
                  }}
                />
              )}
            </div>
          </section>

        </div>

        {/* Right: summary + validation */}
        {/* Full width on mobile, fixed width on desktop */}
        <div className="w-full lg:w-80 flex-shrink-0 border-l border-slate-200 p-4 space-y-4 overflow-y-auto bg-slate-50">
          <RunSummaryPanel
            scenario={activeScenario}
            populations={populations}
            portfolios={portfolios}
          />
          <ValidationGate
            context={validationContext}
            onRun={() => navigateTo("results", "runner")}
            runLoading={false}
          />
        </div>
      </div>
    </div>
  );
}
