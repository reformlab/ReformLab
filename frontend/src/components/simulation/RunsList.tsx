// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Every run kept on the server: open one, tick several to compare them, or delete one. */

import { deleteResult } from "@/api/results";
import type { ResultListItem } from "@/api/types";
import { Checkbox } from "@/components/ui/checkbox";
import { DeleteButton } from "@/components/ui/delete-button";
import { useAppState } from "@/contexts/AppContext";
import { say, t } from "@/language";
import { cn } from "@/lib/utils";
import { toastError } from "@/utils/errors";
import { aboutRun, runTitle, underTitle } from "@/utils/runs";

/** As many as the chart can tell apart. */
const MAX_COMPARED = 5;

interface RunsListProps {
  shownId: string | null;
  compared: string[];
  onCompare: (runIds: string[]) => void;
}

const whyNotUsable = ({ problem, status }: ResultListItem): string =>
  (problem ? say(problem) : status === "completed" ? t.runs.gone : t.runs.notFinished);

export function RunsList({ shownId, compared, onCompare }: RunsListProps) {
  const { templates, results, refetchResults, setScenario, navigateTo } = useAppState();
  if (results.length === 0) return null;

  async function remove(runId: string) {
    try {
      await deleteResult(runId);
      onCompare(compared.filter((id) => id !== runId));
      setScenario((now) => (now.lastRunId === runId ? { ...now, lastRunId: null } : now));
      if (runId === shownId) navigateTo("results");
      await refetchResults();
    } catch (error) {
      toastError(error, t.runs.notDeleted);
    }
  }

  return (
    <section aria-label={t.runs.title} tabIndex={-1} className="rounded-lg border border-slate-200 bg-white p-3 outline-none">
      <h2 className="text-sm font-semibold text-slate-900">{t.runs.title}</h2>
      <p className="text-xs text-slate-600">{t.runs.text(MAX_COMPARED)}</p>
      <ul className="mt-2 divide-y divide-slate-100">
        {results.map((run) => {
          const id = run.run_id;
          const [title, computed, about] = [runTitle(run), underTitle(run, templates), aboutRun(run)];
          const usable = run.status === "completed" && run.data_available;
          return (
            <li key={id} className={cn("flex flex-wrap items-center gap-2 py-1.5", id === shownId && "bg-blue-50")}>
              <Checkbox
                aria-label={t.runs.compare(`${title}, ${about}`)}
                checked={compared.includes(id)}
                disabled={!usable || (!compared.includes(id) && compared.length >= MAX_COMPARED)}
                onChange={() => { onCompare(compared.includes(id) ? compared.filter((other) => other !== id) : [...compared, id]); }}
              />
              <button type="button" className="min-w-0 flex-1 text-left" aria-current={id === shownId} onClick={() => { navigateTo("results", id); }}>
                <span className="block sm:truncate text-sm text-slate-900">{title}</span>
                {computed ? <span className="line-clamp-3 sm:line-clamp-1 text-xs text-slate-900">{computed}</span> : null}
                <span className="block sm:truncate text-xs text-slate-600">
                  {[about, ...(usable ? [] : [whyNotUsable(run)])].join(" · ")}
                </span>
              </button>
              <DeleteButton shared name={`${title}, ${about}`} onDelete={() => void remove(id)} />
            </li>
          );
        })}
      </ul>
    </section>
  );
}
