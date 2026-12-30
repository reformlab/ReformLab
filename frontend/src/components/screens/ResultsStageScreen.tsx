// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 4: who pays in one run, its details, then every run and their comparison. */

import { useMemo, useState } from "react";

import { type ComparedRun, RunsCompared } from "@/components/comparison/RunsCompared";
import { ExampleNote } from "@/components/scenario/ExampleNote";
import { RunDetails } from "@/components/simulation/RunDetails";
import { RunEffects } from "@/components/simulation/RunEffects";
import { RunsList } from "@/components/simulation/RunsList";
import { Button } from "@/components/ui/button";
import { useAppState } from "@/contexts/AppContext";
import { aboutRun, computedText, distinctTitles, runTitle, underTitle } from "@/utils/runs";

export function ResultsStageScreen() {
  const { detail, scenario, results, resultsLoading, navigateTo } = useAppState();
  const [comparedIds, setComparedIds] = useState<string[]>([]);
  const shownId = detail ?? scenario.lastRunId;
  const run = results.find(({ run_id }) => run_id === shownId);

  const compared = useMemo(() => {
    const runs = comparedIds.flatMap((id) => results.filter(({ run_id }) => run_id === id));
    const titles = distinctTitles(runs);
    return runs.map((one, i): ComparedRun => ({ id: one.run_id, label: titles[i], computed: computedText(one) }));
  }, [comparedIds, results]);

  return (
    <div className="space-y-4">
      {run ? (
        <>
          <div>
            <h1 className="text-lg font-semibold text-slate-900">{runTitle(run)}</h1>
            {underTitle(run) ? <p className="text-sm text-slate-900">{underTitle(run)}</p> : null}
            <p className="text-xs text-slate-600">{aboutRun(run)}</p>
          </div>
          <ExampleNote name={runTitle(run)} />
          {run.status !== "completed" ? (
            <p className="text-sm text-slate-700">This run did not finish, so it has no results.</p>
          ) : run.data_available ? (
            <RunEffects runId={run.run_id} policies={run.policies} />
          ) : (
            <p className="text-sm text-slate-700">The results of this run are no longer on the server. Run it again to see them.</p>
          )}
          <RunDetails key={run.run_id} run={run} />
        </>
      ) : (
        <div className="space-y-3">
          <h1 className="text-lg font-semibold text-slate-900">Results</h1>
          <p role="status" className="text-sm text-slate-700">
            {resultsLoading ? "Loading the runs…"
              : detail ? "This run is no longer on the server."
                : "This scenario has not been run yet, or it was changed since its last run."}
          </p>
          <Button onClick={() => { navigateTo("run"); }}>Go to step 3</Button>
        </div>
      )}

      <RunsList shownId={run?.run_id ?? null} compared={comparedIds} onCompare={setComparedIds} />
      {compared.length > 1 ? <RunsCompared runs={compared} /> : null}
    </div>
  );
}
