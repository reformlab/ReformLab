// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Choose 2 to 5 completed runs and see their effects side by side. */

import { useCallback, useEffect, useState } from "react";

import type { ResultListItem } from "@/api/types";
import { MAX_RUNS, runLabel } from "@/components/comparison/comparison-helpers";
import { RunSelector } from "@/components/comparison/RunSelector";
import { type ComparedRun, RunsCompared } from "@/components/comparison/RunsCompared";
import { Button } from "@/components/ui/button";

interface ComparisonDashboardScreenProps {
  results: ResultListItem[];
  onBack: () => void;
  activeScenarioId: string | null; // the selection is cleared when it changes
}

/** Name each run, with the start of its identifier when two have the same name. */
function nameRuns(runs: ResultListItem[]): ComparedRun[] {
  const labels = runs.map(runLabel);
  return runs.map((run, i) => ({
    id: run.run_id,
    label: labels.filter((label) => label === labels[i]).length > 1 ? `${labels[i]} (${run.run_id.slice(0, 8)})` : labels[i],
  }));
}

export function ComparisonDashboardScreen({ results, onBack, activeScenarioId }: ComparisonDashboardScreenProps) {
  const [selectedRunIds, setSelectedRunIds] = useState<string[]>([]);
  const [compared, setCompared] = useState<ComparedRun[] | null>(null);

  useEffect(() => {
    setSelectedRunIds([]);
    setCompared(null);
  }, [activeScenarioId]);

  const toggleRun = useCallback((runId: string) => {
    setSelectedRunIds((prev) => {
      if (prev.includes(runId)) return prev.filter((id) => id !== runId);
      return prev.length >= MAX_RUNS ? prev : [...prev, runId];
    });
  }, []);

  const compare = () => {
    setCompared(nameRuns(selectedRunIds.flatMap((id) => results.filter((run) => run.run_id === id))));
  };

  const failed = results.filter((run) => run.status === "failed").length;
  const completed = results.filter((run) => run.status === "completed").length;

  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-white p-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Comparison Dashboard</h2>
          <p className="text-xs text-slate-500">Compare up to {MAX_RUNS} simulation runs side-by-side</p>
        </div>
        <Button variant="outline" size="sm" onClick={onBack}>Back</Button>
      </div>

      <RunSelector results={results} selectedIds={selectedRunIds} onToggle={toggleRun} onCompare={compare} />

      {failed > 0 ? (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2">
          <p className="text-xs text-amber-700">
            {completed} runs completed, {failed} failed (excluded from comparison)
          </p>
        </div>
      ) : null}

      {compared ? <RunsCompared runs={compared} /> : (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
          <p className="text-sm text-slate-500">
            Select 2–5 completed runs above and click Compare. The others are compared with the first one you select.
          </p>
        </div>
      )}
    </section>
  );
}
