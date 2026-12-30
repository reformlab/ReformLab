// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** A population of the library, with what is known of it before it is used. */

import { BarChart3, CheckCircle2, FileText, Trash2 } from "lucide-react";

import type { PopulationLibraryItem } from "@/api/types";
import type { ExplorerTab } from "@/components/population/PopulationExplorer";
import { PopulationWarnings } from "@/components/population/PopulationWarnings";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { sizeOf } from "@/utils/population";

interface PopulationCardProps {
  population: PopulationLibraryItem;
  chosen: boolean;
  onChoose: () => void;
  onOpen: (tab: ExplorerTab) => void;
  onDelete: () => void;
}

export function PopulationCard({ population, chosen, onChoose, onOpen, onDelete }: PopulationCardProps) {
  const { name, origin, description, years, warnings, checks_passed: passed, checks_total: total, problem } = population;

  return (
    <article
      aria-label={name}
      className={`flex flex-col gap-3 rounded-lg border bg-white p-4 ${chosen ? "border-blue-500 ring-2 ring-blue-200" : "border-slate-200"}`}
    >
      <div className="flex flex-col gap-1">
        <h2 className="break-words text-sm font-semibold leading-tight text-slate-900">{name}</h2>
        <div className="flex flex-wrap gap-1">
          <Badge variant="outline">{origin === "uploaded" ? "Uploaded" : "Built-in"}</Badge>
          {total > 0 ? (
            <Badge variant={passed === total ? "success" : "warning"}>{passed} of {total} checks pass</Badge>
          ) : null}
        </div>
      </div>

      {problem ? <ErrorAlert {...problem} /> : (
        <p className="text-xs text-slate-700">{sizeOf(population)}{years.length > 0 ? ` · ${years.join(", ")}` : null}</p>
      )}
      {description ? <p className="text-xs text-slate-600">{description}</p> : null}
      <PopulationWarnings warnings={warnings} />

      <div className="mt-auto flex flex-wrap items-center gap-1.5 border-t border-slate-200 pt-3">
        {problem ? null : (
          <>
            <Button size="sm" variant={chosen ? "default" : "outline"} aria-pressed={chosen} onClick={onChoose}>
              {chosen ? <CheckCircle2 className="h-3.5 w-3.5" /> : null}
              {chosen ? "Chosen" : "Choose"}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => { onOpen("table"); }} title="See the rows and the figures of each column">
              <BarChart3 className="h-3.5 w-3.5" /> Explore
            </Button>
            {origin === "bundled" ? (
              <Button
                size="sm"
                variant="ghost"
                onClick={() => { onOpen("recipe"); }}
                title="See where the figures come from and how they compare with published ones"
              >
                <FileText className="h-3.5 w-3.5" /> Sources and checks
              </Button>
            ) : null}
          </>
        )}
        {origin === "uploaded" ? (
          <Button size="sm" variant="ghost" className="text-red-600" onClick={onDelete}>
            <Trash2 className="h-3.5 w-3.5" /> Delete
          </Button>
        ) : null}
      </div>
    </article>
  );
}
