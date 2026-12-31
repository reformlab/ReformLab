// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 3: the years, what the effects are compared with, the options, and the only button that runs. */

import { Loader2, Play } from "lucide-react";

import { getGroupColumns } from "@/api/runs";
import type { ComparisonPoint } from "@/api/types";
import { Decisions } from "@/components/decisions/Decisions";
import { ResultsKept } from "@/components/run/ResultsKept";
import { ExampleNote } from "@/components/scenario/ExampleNote";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { useAppState } from "@/contexts/AppContext";
import { say, t } from "@/language";
import { useAboutPopulation } from "@/hooks/useAboutPopulation";
import type { RunSettings, StageKey } from "@/types/workspace";
import { capital, fuelsOf, fuelsText, hasYearlyValues, isTaxReform, listText, namesOf, pointText, policyText, rateText, yearsKept } from "@/utils/policies";
import { sizeOf } from "@/utils/population";
import { scenarioTitle, whyNoRun } from "@/utils/scenario";

const YEARS = [{ field: "startYear", name: "firstYear" }, { field: "endYear", name: "lastYear" }] as const;
/** How many years apart the results can be: the server refuses other steps. */
const STEPS = [1, 2, 5, 10];
const POINTS: ComparisonPoint[] = ["current_law", "none"];

function Change({ step }: { step: StageKey }) {
  const { navigateTo } = useAppState();
  return (
    <button type="button" className="text-xs text-blue-700 underline" onClick={() => { navigateTo(step); }}>
      {t.run.change}
    </button>
  );
}

export function RunStageScreen() {
  const { scenario, changeScenario, templates, decisions, populations, running, runProblem, startRun } = useAppState();
  const { policies, populationId, settings } = scenario;
  const groupColumns = useAboutPopulation(populationId, getGroupColumns);
  const change = (some: Partial<RunSettings>) => { changeScenario({ settings: { ...settings, ...some } }); };
  const population = populations.find(({ id }) => id === populationId);
  const problems = whyNoRun(scenario, { populations, decisions, groupColumns, templates });
  const reform = isTaxReform(policies);
  const kept = yearsKept(settings);
  const pointsText: Record<ComparisonPoint, string> = {
    current_law: t.run.todaysLaw(listText(namesOf(policies, templates, "law_name").map(say))),
    none: capital(pointText("none", namesOf(policies, templates, "type_name"))),
  };

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold text-slate-900">{t.run.title}</h1>
      <ExampleNote name={scenarioTitle(scenario, templates)} />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <fieldset disabled={running} className="min-w-0 space-y-6">
          <section className="space-y-2">
            <h2 className="text-sm font-semibold text-slate-700">{t.run.years}</h2>
            {reform ? <p className="text-sm text-slate-900">{t.run.onlyYear(settings.startYear)}</p> : (
              <div className="flex gap-3">
                {YEARS.map(({ field, name }) => (
                  <label key={field} className="space-y-1 text-xs text-slate-600">
                    {t.run[name]}
                    <Input
                      type="number"
                      className="block w-28"
                      value={settings[field] || ""}
                      onChange={(event) => { change({ [field]: Number(event.target.value) }); }}
                    />
                  </label>
                ))}
                {settings.endYear - settings.startYear < 2 ? null : (
                  <label className="space-y-1 text-xs text-slate-600">
                    {t.run.keep}
                    <Select value={settings.stepYears ?? 1} onChange={(event) => { change({ stepYears: Number(event.target.value) }); }}>
                      {STEPS.map((step) => <option key={step} value={step}>{t.run.every(step)}</option>)}
                    </Select>
                  </label>
                )}
              </div>
            )}
            {kept.length > 1 && kept.length <= settings.endYear - settings.startYear
              ? <p className="text-xs text-slate-600">{t.run.keptFor(listText(kept))}</p>
              : null}
          </section>

          <section className="space-y-2">
            <h2 className="text-sm font-semibold text-slate-700">
              {reform ? t.run.comparedWith : <label htmlFor="compare-with">{t.run.comparedWith}</label>}
            </h2>
            {reform ? <p className="text-sm text-slate-900">{t.run.comparedWithLaw(settings.startYear)}</p> : (
              <Select
                id="compare-with"
                value={settings.compareWith}
                onChange={(event) => { change({ compareWith: event.target.value as ComparisonPoint }); }}
              >
                {POINTS.map((point) => <option key={point} value={point}>{pointsText[point]}</option>)}
              </Select>
            )}
          </section>

          {reform ? null : <Decisions />}

          <details open={settings.keep === "groups" ? true : undefined}>
            <summary className="cursor-pointer text-sm font-semibold text-slate-700">{t.run.keptOnServer}</summary>
            <div className="mt-2">
              <ResultsKept
                about={groupColumns}
                unit={population?.unit ?? "household"}
                hasPopulation={populationId !== ""}
                years={kept.length}
                keep={settings.keep}
                groupBy={settings.groupBy}
                onChange={(keep, groupBy) => { change({ keep, groupBy }); }}
              />
            </div>
          </details>
        </fieldset>

        <section aria-label={t.run.what} className="space-y-4 self-start rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm">
          <div className="space-y-1">
            <h2 className="flex items-center justify-between font-semibold text-slate-700">
              {t.run.policy(policies.length)} <Change step="policies" />
            </h2>
            {policies.map((policy) => (
              <div key={say(policy.name)}>
                <p className="text-slate-900">
                  {!hasYearlyValues(policy, templates) ? say(policy.name) : t.run.policyLine(
                    say(policy.name), rateText(policy, settings), policy.policy_type === "carbon_tax" ? fuelsText(fuelsOf([policy])) : null,
                  )}
                </p>
                <ul className="space-y-0.5 text-xs text-slate-600">
                  {policyText(policy, templates).map((line) => <li key={line}>{line}</li>)}
                </ul>
              </div>
            ))}
          </div>
          <div className="space-y-1">
            <h2 className="flex items-center justify-between font-semibold text-slate-700">
              {t.run.population} <Change step="population" />
            </h2>
            {population ? (
              <>
                <p className="text-slate-900">{say(population.name)}</p>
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
            {running ? t.run.running : t.run.title}
          </Button>
          {running ? <p role="status" className="text-xs text-slate-600">{t.run.wait}</p> : null}
          {runProblem ? <ErrorAlert {...runProblem} /> : null}
        </section>
      </div>
    </div>
  );
}
