// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Every run kept on the server: open one, tick several to compare them, or delete one. */

import { Trash2 } from "lucide-react";

import { deleteResult } from "@/api/results";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { useAppState } from "@/contexts/AppContext";
import { cn } from "@/lib/utils";
import { toastError } from "@/utils/errors";
import { aboutRun, runTitle } from "@/utils/runs";

/** As many as the chart can tell apart. */
const MAX_COMPARED = 5;

interface RunsListProps {
  shownId: string | null;
  compared: string[];
  onCompare: (runIds: string[]) => void;
}

export function RunsList({ shownId, compared, onCompare }: RunsListProps) {
  const { results, refetchResults, templates, populations, setScenario, navigateTo } = useAppState();
  if (results.length === 0) return null;

  async function remove(runId: string) {
    try {
      await deleteResult(runId);
      onCompare(compared.filter((id) => id !== runId));
      setScenario((now) => (now.lastRunId === runId ? { ...now, lastRunId: null } : now));
      if (runId === shownId) navigateTo("results");
      await refetchResults();
    } catch (error) {
      toastError(error, "The run was not deleted");
    }
  }

  return (
    <section aria-label="All runs" className="rounded-lg border border-slate-200 bg-white p-3">
      <h2 className="text-sm font-semibold text-slate-900">All runs</h2>
      <p className="text-xs text-slate-600">
        Open a run, or tick up to {MAX_COMPARED} of them to compare them below: the first one you tick is the reference.
      </p>
      <ul className="mt-2 divide-y divide-slate-100">
        {results.map((run) => {
          const id = run.run_id;
          const [title, about] = [runTitle(run, templates), aboutRun(run, populations)];
          const usable = run.status === "completed" && run.data_available;
          return (
            <li key={id} className={cn("flex items-center gap-2 py-1.5", id === shownId && "bg-blue-50")}>
              <Checkbox
                aria-label={`Compare ${title}, ${about}`}
                checked={compared.includes(id)}
                disabled={!usable || (!compared.includes(id) && compared.length >= MAX_COMPARED)}
                onChange={() => { onCompare(compared.includes(id) ? compared.filter((other) => other !== id) : [...compared, id]); }}
              />
              <button type="button" className="min-w-0 flex-1 text-left" aria-current={id === shownId} onClick={() => { navigateTo("results", id); }}>
                <span className="block truncate text-sm text-slate-900">{title}</span>
                <span className="block truncate text-xs text-slate-600">
                  {about}{run.status !== "completed" ? " · did not finish" : usable ? "" : " · results no longer on the server"}
                </span>
              </button>
              <Button variant="ghost" size="sm" aria-label={`Delete ${title}, ${about}`} title="Delete" onClick={() => void remove(id)}>
                <Trash2 className="h-3.5 w-3.5 text-red-600" />
              </Button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
