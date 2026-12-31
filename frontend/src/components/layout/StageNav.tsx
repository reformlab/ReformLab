// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The four steps: which one is open, which ones are done, and what was chosen in each. Under them, example families. */

import { Check, Users } from "lucide-react";

import { useAppState } from "@/contexts/AppContext";
import { say, t } from "@/language";
import { cn } from "@/lib/utils";
import { STAGES, type StageKey } from "@/types/workspace";
import { yearsText } from "@/utils/runs";
import { populationIsGone, scenarioTitle, whatPoliciesLack, whyNotThisPopulation } from "@/utils/scenario";

const ITEM = "flex rounded-md hover:bg-slate-100";
const OPEN = "bg-blue-50 hover:bg-blue-50";
const IN_PANEL = "items-start gap-2 p-2 text-left";
const OF_LAYOUT = { row: "flex-col items-center px-1.5 py-1 sm:flex-row sm:gap-2 sm:px-2", full: IN_PANEL, compact: IN_PANEL };

/** `compact` only shows the numbers; `row` is for a narrow screen. */
export function StageNav({ layout }: { layout: "full" | "compact" | "row" }) {
  const { stage: active, navigateTo, scenario, populations, decisions, templates } = useAppState();
  const { policies, populationId, settings, lastRunId } = scenario;
  const gone = populationIsGone(scenario, populations);
  const toFix: Partial<Record<StageKey, boolean>> = {
    policies: whatPoliciesLack(scenario, templates, decisions).length > 0,
    population: gone || whyNotThisPopulation(policies, populationId, populations, decisions) !== null,
  };
  // What was chosen in each step, or null when nothing was
  const chosen: Record<StageKey, string | null> = {
    policies: policies.length > 0 ? scenarioTitle({ ...scenario, name: "" }, templates) : null,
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
            className={cn(ITEM, OF_LAYOUT[layout], key === active && OPEN)}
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
      <button
        type="button"
        aria-label={layout === "full" ? undefined : t.families.name}
        aria-current={active === "families" ? "page" : undefined}
        title={layout === "compact" ? t.families.name : undefined}
        onClick={() => { navigateTo("families"); }}
        className={cn(ITEM, OF_LAYOUT[layout], layout === "row" ? "sm:ml-auto" : "mt-2 border-t border-slate-200", active === "families" && OPEN)}
      >
        <span className="flex h-6 w-6 shrink-0 items-center justify-center text-slate-600"><Users className="h-4 w-4" /></span>
        {layout === "compact" ? null : <span className={cn("block text-sm leading-6", active === "families" ? "font-semibold text-slate-900" : "text-slate-700")}>{t.families[layout === "row" ? "short" : "name"]}</span>}
      </button>
    </nav>
  );
}
