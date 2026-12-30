// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The four steps: which one is open, which ones are done, and what was chosen in each. */

import { Check } from "lucide-react";

import { useAppState } from "@/contexts/AppContext";
import { cn } from "@/lib/utils";
import { STAGES, type StageKey } from "@/types/workspace";
import { policiesText } from "@/utils/policies";
import { yearsText } from "@/utils/runs";
import { savedSetText } from "@/utils/scenario";

/** `compact` only shows the numbers; `row` is for a narrow screen. */
export function StageNav({ layout }: { layout: "full" | "compact" | "row" }) {
  const { stage: active, navigateTo, scenario, populations } = useAppState();
  const { policies, populationId, settings, lastRunId } = scenario;
  // What was chosen in each step, or null while something is missing
  const chosen: Record<StageKey, string | null> = {
    policies: policies.length > 0 ? savedSetText(scenario) ?? policiesText(policies, settings) : null,
    population: populationId
      ? populations.find(({ id }) => id === populationId)?.name ?? (populations.length > 0 ? "No longer in the library" : "")
      : null,
    run: lastRunId ? yearsText(settings.startYear, settings.endYear) : null,
    results: lastRunId ? "Ready" : null,
  };

  return (
    <nav aria-label="Steps" className={cn("flex", layout === "row" ? "gap-2 overflow-x-auto border-b border-slate-200 px-4 py-2" : "flex-col gap-1")}>
      {STAGES.map(({ key, label }, index) => {
        const done = chosen[key] !== null;
        return (
          <button
            key={key}
            type="button"
            aria-label={`Step ${index + 1}: ${label}${done ? ", done" : ""}`}
            aria-current={key === active ? "step" : undefined}
            title={layout === "compact" ? label : undefined}
            onClick={() => { navigateTo(key); }}
            className={cn("flex items-start gap-2 rounded-md p-2 text-left hover:bg-slate-100", key === active && "bg-blue-50 hover:bg-blue-50")}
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
