// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** A population of the library, with what is known of it before it is used. */

import { BarChart3, CheckCircle2, FileText, Pencil } from "lucide-react";

import type { PopulationLibraryItem } from "@/api/types";
import type { ExplorerTab } from "@/components/population/PopulationExplorer";
import { PopulationWarnings } from "@/components/population/PopulationWarnings";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DeleteButton } from "@/components/ui/delete-button";
import { say, t } from "@/language";
import { sizeOf } from "@/utils/population";

interface PopulationCardProps {
  population: PopulationLibraryItem;
  chosen: boolean;
  /** Why the policies of the scenario cannot be simulated on it, or null. */
  whyNot: string | null;
  onChoose: () => void;
  onOpen: (tab: ExplorerTab) => void;
  /** For one made here: open what made it. */
  onChange: () => void;
  onDelete: () => void;
}

export function PopulationCard({ population, chosen, whyNot, onChoose, onOpen, onChange, onDelete }: PopulationCardProps) {
  const { origin, description, years, warnings, checks_passed: passed, checks_total: total, can_be_changed: isMade, problem } = population;
  const name = say(population.name);

  return (
    <article
      aria-label={name}
      className={`flex flex-col gap-3 rounded-lg border bg-white p-4 ${chosen ? "border-blue-500 ring-2 ring-blue-200" : "border-slate-200"}`}
    >
      <div className="flex flex-col gap-1">
        <h2 className="break-words text-sm font-semibold leading-tight text-slate-900">{name}</h2>
        <div className="flex flex-wrap gap-1">
          <Badge variant="outline">{isMade ? t.populations.made : origin === "uploaded" ? t.populations.uploaded : t.populations.builtIn}</Badge>
          {total > 0 ? (
            <Badge variant={passed === total ? "success" : "warning"}>{t.populations.checks(passed, total)}</Badge>
          ) : null}
        </div>
      </div>

      {problem ? <ErrorAlert {...problem} /> : (
        <p className="text-xs text-slate-700">{sizeOf(population)}{years.length > 0 ? ` · ${years.join(", ")}` : null}</p>
      )}
      {whyNot ? <p className="text-xs text-amber-800">{whyNot}</p> : null}
      <div className="flex flex-wrap items-center gap-1.5 border-b border-slate-200 pb-3">
        {problem ? null : (
          <>
            <Button size="sm" variant={chosen ? "default" : "outline"} aria-pressed={chosen} disabled={whyNot !== null} onClick={onChoose}>
              {chosen ? <CheckCircle2 className="h-3.5 w-3.5" /> : null}
              {chosen ? t.populations.chosen : t.populations.choose}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => { onOpen("table"); }} title={t.populations.exploreText}>
              <BarChart3 className="h-3.5 w-3.5" /> {t.populations.explore}
            </Button>
            {origin === "bundled" || isMade ? (
              <Button
                size="sm"
                variant="ghost"
                onClick={() => { onOpen("recipe"); }}
                title={t.populations.sourcesText}
              >
                <FileText className="h-3.5 w-3.5" /> {t.sourcesAndChecks}
              </Button>
            ) : null}
            {isMade ? <Button size="sm" variant="ghost" onClick={onChange}><Pencil className="h-3.5 w-3.5" /> {t.populations.change}</Button> : null}
          </>
        )}
        {origin === "uploaded" ? (
          <DeleteButton shared name={name} onDelete={onDelete} />
        ) : null}
      </div>
      {description ? <p className="text-xs text-slate-600">{say(description)}</p> : null}
      <PopulationWarnings warnings={warnings} />
    </article>
  );
}
