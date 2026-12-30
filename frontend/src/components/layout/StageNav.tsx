// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The four steps: which one is open, which ones are done, and what was chosen in each. */

import { Check } from "lucide-react";

import { useAppState } from "@/contexts/AppContext";
import { say, t } from "@/language";
import { cn } from "@/lib/utils";
import { STAGES, type StageKey } from "@/types/workspace";
import { policiesText } from "@/utils/policies";
import { yearsText } from "@/utils/runs";
import { populationIsGone, savedSetText, whatPoliciesLack, whyNotThisPopulation } from "@/utils/scenario";

/** `compact` only shows the numbers; `row` is for a narrow screen. */
export function StageNav({ layout }: { layout: "full" | "compact" | "row" }) {
  const { stage: active, navigateTo, scenario, populations, templates } = useAppState();
  const { policies, populationId, settings, lastRunId } = scenario;
  const gone = populationIsGone(scenario, populations);
  const toFix: Partial<Record<StageKey, boolean>> = {
    policies: whatPoliciesLack(scenario, templates).length > 0,
    population: gone || whyNotThisPopulation(scenario, populations) !== null,
  };
  // What was chosen in each step, or null when nothing was
  const chosen: Record<StageKey, string | null> = {
    policies: policies.length > 0 ? savedSetText(scenario) ?? policiesText(policies, settings) : null,
    population: populationId ? say(populations.find(({ id }) => id === populationId)?.name ?? (gone ? t.steps.gone : "")) : null,
    run: lastRunId ? yearsText(settings.startYear, settings.endYear) : null,
    results: lastRunId ? t.steps.ready : null,
  };

  return (
    <nav aria-label={t.steps.title} className={cn("flex", layout === "row" ? "justify-between border-b border-slate-200 px-1.5 py-1 sm:justify-start" : "flex-col gap-1")}>
      {STAGES.map((key, index) => {
        const label = t.steps.names[key];
        const done = chosen[key] !== null && !toFix[key];
        return (
          <button
            key={key}
            type="button"
            aria-label={t.steps.step(index + 1, label, done)}
            aria-current={key === active ? "step" : undefined}
            title={layout === "compact" ? label : undefined}
            onClick={() => { navigateTo(key); }}
            className={cn("flex rounded-md hover:bg-slate-100", layout === "row" ? "flex-col items-center px-1.5 py-1 sm:flex-row sm:gap-2 sm:px-2" : "items-start gap-2 p-2 text-left", key === active && "bg-blue-50 hover:bg-blue-50")}
          >
            <span
              className={cn(
                "flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-xs font-medium",
                done ? "border-emerald-600 bg-emerald-600 text-white"
                  : key === active ? "border-blue-600 text-blue-700" : "border-slate-300 text-slate-600",
              )}
            >
              {done ? <Check className="h-3.5 w-3.5" /> : index + 1}
            </span>
            {layout === "compact" ? null : (
              <span className="min-w-0">
                <span className={cn("block text-sm leading-6", key === active ? "font-semibold text-slate-900" : "text-slate-700")}>{label}</span>
                {layout === "full" && chosen[key] ? <span className="line-clamp-2 text-xs text-slate-600">{chosen[key]}</span> : null}
              </span>
            )}
          </button>
        );
      })}
    </nav>
  );
}
