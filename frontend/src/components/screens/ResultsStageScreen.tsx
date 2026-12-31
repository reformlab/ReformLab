// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 4: who pays in one run, its details, then every run and their comparison. */

import { useState } from "react";

import { RunsCompared } from "@/components/comparison/RunsCompared";
import { ExampleNote } from "@/components/scenario/ExampleNote";
import { Computed } from "@/components/simulation/Computed";
import { RunDetails } from "@/components/simulation/RunDetails";
import { RunEffects } from "@/components/simulation/RunEffects";
import { RunsList } from "@/components/simulation/RunsList";
import { Button } from "@/components/ui/button";
import { Safe } from "@/components/ui/safe";
import { useAppState } from "@/contexts/AppContext";
import { say, t } from "@/language";
import { aboutRun, computedText, computedValues, distinctTitles, runTitle, underTitle } from "@/utils/runs";

export function ResultsStageScreen() {
  const { detail, scenario, templates, populations, results, resultsLoading, navigateTo } = useAppState();
  const [comparedIds, setComparedIds] = useState<string[]>([]);
  const shownId = detail ?? scenario.lastRunId;
  const run = results.find(({ run_id }) => run_id === shownId);

  const compared = comparedIds.flatMap((id) => results.filter(({ run_id }) => run_id === id));
  const titles = distinctTitles(compared, templates);
  const computed = run ? underTitle(run, templates) : null;

  return (
    <div className="space-y-4">
      {run ? (
        <>
          <div>
            <h1 className="text-lg font-semibold text-slate-900">{runTitle(run)}</h1>
            {computed ? <p className="text-sm text-slate-900"><Computed key={run.run_id} text={computed} values={computedValues(run, templates)} /></p> : null}
            <p className="text-xs text-slate-600">{aboutRun(run)}</p>
          </div>
          <ExampleNote name={runTitle(run)} />
          {run.problem ? (
            <p className="text-sm text-slate-700">{say(run.problem)}.</p>
          ) : run.status !== "completed" ? (
            <p className="text-sm text-slate-700">{t.results.notFinished}</p>
          ) : run.data_available ? (
            <Safe of={run.run_id}>
              <RunEffects
                runId={run.run_id}
                policies={run.policies}
                source={[runTitle(run), computed, aboutRun(run), "ReformLab"].filter(Boolean).join(" · ")}
                limited={populations.some(({ id, warnings }) => id === run.population_id && warnings.length > 0)}
              />
            </Safe>
          ) : (
            <p className="text-sm text-slate-700">{t.results.gone}</p>
          )}
          {run.problem ? null : <RunDetails key={run.run_id} run={run} />}
        </>
      ) : (
        <div className="space-y-3">
          <h1 className="text-lg font-semibold text-slate-900">{t.results.title}</h1>
          <p role="status" className="text-sm text-slate-700">
            {resultsLoading ? t.results.loading : detail ? t.results.runGone : t.results.notRun}
          </p>
          <Button onClick={() => { navigateTo("run"); }}>{t.results.goToRun}</Button>
        </div>
      )}

      <RunsList shownId={run?.run_id ?? null} compared={comparedIds} onCompare={setComparedIds} />
      {compared.length > 1 ? (
        <Safe of={comparedIds.join(" ")}>
          <RunsCompared
            runs={compared.map((one, i) => ({
              id: one.run_id, label: titles[i], computed: computedText(one, templates), values: computedValues(one, templates),
            }))}
          />
        </Safe>
      ) : null}
    </div>
  );
}
