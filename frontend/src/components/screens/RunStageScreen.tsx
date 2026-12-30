// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 3: the years, what the effects are compared with, the options, and the only button that runs. */

import { Loader2, Play } from "lucide-react";

import { getInvestmentDecisions } from "@/api/populations";
import { getGroupColumns } from "@/api/runs";
import type { ComparisonPoint } from "@/api/types";
import { InvestmentDecisions } from "@/components/run/InvestmentDecisions";
import { ResultsKept } from "@/components/run/ResultsKept";
import { ExampleNote } from "@/components/scenario/ExampleNote";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { useAppState } from "@/contexts/AppContext";
import { useAboutPopulation } from "@/hooks/useAboutPopulation";
import type { RunSettings, StageKey } from "@/types/workspace";
import { fuelsOf, fuelsText, policyText, rateText } from "@/utils/policies";
import { sizeOf } from "@/utils/population";
import { scenarioTitle, whyNoRun } from "@/utils/scenario";

const YEARS: { field: "startYear" | "endYear"; label: string }[] = [
  { field: "startYear", label: "First year" },
  { field: "endYear", label: "Last year" },
];

function Change({ step }: { step: StageKey }) {
  const { navigateTo } = useAppState();
  return (
    <button type="button" className="text-xs text-blue-700 underline" onClick={() => { navigateTo(step); }}>
      Change
    </button>
  );
}

export function RunStageScreen() {
  const { scenario, changeScenario, populations, running, runProblem, startRun } = useAppState();
  const { policies, populationId, settings } = scenario;
  const investment = useAboutPopulation(populationId, getInvestmentDecisions);
  const groupColumns = useAboutPopulation(populationId, getGroupColumns);
  const change = (some: Partial<RunSettings>) => { changeScenario({ settings: { ...settings, ...some } }); };
  const population = populations.find(({ id }) => id === populationId);
  const problems = whyNoRun(scenario, { populations, investment, groupColumns });

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold text-slate-900">Run the simulation</h1>
      <ExampleNote name={scenarioTitle(scenario)} />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <fieldset disabled={running} className="min-w-0 space-y-6">
          <section className="space-y-2">
            <h2 className="text-sm font-semibold text-slate-700">Years to simulate</h2>
            <div className="flex gap-3">
              {YEARS.map(({ field, label }) => (
                <label key={field} className="space-y-1 text-xs text-slate-600">
                  {label}
                  <Input
                    type="number"
                    className="block w-28"
                    value={settings[field] || ""}
                    onChange={(event) => { change({ [field]: Number(event.target.value) }); }}
                  />
                </label>
              ))}
            </div>
          </section>

          <section className="space-y-2">
            <h2 className="text-sm font-semibold text-slate-700"><label htmlFor="compare-with">Effects compared with</label></h2>
            <Select
              id="compare-with"
              value={settings.compareWith}
              onChange={(event) => { change({ compareWith: event.target.value as ComparisonPoint }); }}
            >
              <option value="current_law">Today&apos;s law: the carbon tax already in fuel prices</option>
              <option value="no_carbon_tax">No carbon tax at all</option>
            </Select>
          </section>

          <InvestmentDecisions
            description={investment}
            hasPopulation={populationId !== ""}
            startYear={settings.startYear}
            enabled={settings.investmentDecisions}
            onChange={(investmentDecisions) => { change({ investmentDecisions }); }}
          />

          <details open={settings.keep === "groups" ? true : undefined}>
            <summary className="cursor-pointer text-sm font-semibold text-slate-700">Results kept on the server</summary>
            <div className="mt-2">
              <ResultsKept
                about={groupColumns}
                hasPopulation={populationId !== ""}
                years={settings.endYear - settings.startYear + 1}
                keep={settings.keep}
                groupBy={settings.groupBy}
                onChange={(keep, groupBy) => { change({ keep, groupBy }); }}
              />
            </div>
          </details>
        </fieldset>

        <section aria-label="What will be simulated" className="space-y-4 self-start rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm">
          <div className="space-y-1">
            <h2 className="flex items-center justify-between font-semibold text-slate-700">
              {policies.length > 1 ? "Policies" : "Policy"} <Change step="policies" />
            </h2>
            {policies.map((policy) => (
              <div key={policy.name}>
                <p className="text-slate-900">{policy.name}: {rateText(policy, settings)} on {fuelsText(fuelsOf([policy]))}</p>
                <p className="text-xs text-slate-600">{policyText(policy).join(" ")}</p>
              </div>
            ))}
          </div>
          <div className="space-y-1">
            <h2 className="flex items-center justify-between font-semibold text-slate-700">
              Population <Change step="population" />
            </h2>
            {population ? (
              <>
                <p className="text-slate-900">{population.name}</p>
                <p className="text-xs text-slate-600">{sizeOf(population)}</p>
              </>
            ) : null}
          </div>

          {problems.length > 0 ? (
            <ul role="alert" className="space-y-1 rounded border border-amber-200 bg-amber-50 p-2 text-xs text-amber-800">
              {problems.map((problem) => <li key={problem}>{problem}</li>)}
            </ul>
          ) : null}
          <Button size="lg" className="w-full" disabled={running || problems.length > 0} onClick={() => void startRun()}>
            {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
            {running ? "Running…" : "Run the simulation"}
          </Button>
          {running ? <p role="status" className="text-xs text-slate-600">The results open by themselves when they are ready.</p> : null}
          {runProblem ? <ErrorAlert {...runProblem} /> : null}
        </section>
      </div>
    </div>
  );
}
