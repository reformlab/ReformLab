// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The populations of the library, with what is known of each before it is used. */

import { BarChart3, CheckCircle2, Eye, FileText, Trash2, Upload } from "lucide-react";

import type { PopulationLibraryItem } from "@/api/types";
import { PopulationWarnings } from "@/components/population/PopulationWarnings";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { sizeOf } from "@/utils/population";

export interface PopulationLibraryScreenProps {
  populations: PopulationLibraryItem[];
  selectedPopulationId: string;
  loading: boolean;
  onPreview: (id: string) => void;
  onExplore: (id: string) => void;
  /** Show the sources, the assumptions and the checks. */
  onRecipe: (id: string) => void;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
  onUpload: () => void;
}

interface PopulationCardProps {
  population: PopulationLibraryItem;
  isSelected: boolean;
  onPreview: () => void;
  onExplore: () => void;
  onRecipe: () => void;
  onSelect: () => void;
  onDelete: () => void;
}

const ACTION = "h-7 gap-1 px-2 text-xs";

function PopulationCard({ population, isSelected, onPreview, onExplore, onRecipe, onSelect, onDelete }: PopulationCardProps) {
  const { name, origin, description, years, warnings, checks_passed: passed, checks_total: total, problem } = population;

  return (
    <article
      aria-label={name}
      className={`relative flex flex-col gap-3 rounded-lg border bg-white p-4 shadow-sm transition-all ${
        isSelected ? "border-blue-500 ring-2 ring-blue-200" : "border-slate-200 hover:border-slate-300"
      }`}
    >
      {isSelected && <CheckCircle2 className="absolute right-2 top-2 h-5 w-5 text-blue-500" />}

      <div className="flex flex-col gap-1 pr-6">
        <h2 className="break-words text-sm font-semibold leading-tight text-slate-900">{name}</h2>
        <div className="flex flex-wrap gap-1">
          <Badge variant="outline">{origin === "uploaded" ? "Uploaded" : "Built-in"}</Badge>
          {total > 0 ? (
            <Badge variant={passed === total ? "success" : "warning"}>{passed} of {total} checks pass</Badge>
          ) : null}
        </div>
      </div>

      {problem ? <ErrorAlert {...problem} /> : (
        <p className="text-xs text-slate-700">
          {sizeOf(population)}{years.length > 0 ? ` · ${years.join(", ")}` : null}
        </p>
      )}
      {description ? <p className="text-xs text-slate-600">{description}</p> : null}
      <PopulationWarnings warnings={warnings} />

      {problem && origin === "bundled" ? null : <Separator className="mt-auto" />}

      <div className="flex flex-wrap gap-1.5">
        {problem ? null : (
          <>
            <Button size="sm" variant="ghost" className={ACTION} onClick={onPreview} title="See the first 100 rows">
              <Eye className="h-3.5 w-3.5" />
              Preview
            </Button>
            <Button size="sm" variant="ghost" className={ACTION} onClick={onExplore} title="See the rows and the figures of each column">
              <BarChart3 className="h-3.5 w-3.5" />
              Explore
            </Button>
            {origin === "bundled" ? (
              <Button
                size="sm"
                variant="ghost"
                className={ACTION}
                onClick={onRecipe}
                title="See where the figures come from and how they compare with published ones"
              >
                <FileText className="h-3.5 w-3.5" />
                Sources and checks
              </Button>
            ) : null}
            <Button
              size="sm"
              variant={isSelected ? "default" : "ghost"}
              className={ACTION}
              onClick={onSelect}
              title={isSelected ? "Remove it from the scenario" : "Use it in the scenario"}
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              {isSelected ? "Selected" : "Select"}
            </Button>
          </>
        )}
        {origin === "uploaded" ? (
          <Button
            size="sm"
            variant="ghost"
            className={`${ACTION} text-red-600 hover:bg-red-50 hover:text-red-700`}
            onClick={onDelete}
            title="Delete this population"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Delete
          </Button>
        ) : null}
      </div>
    </article>
  );
}

export function PopulationLibraryScreen({
  populations,
  selectedPopulationId,
  loading,
  onPreview,
  onExplore,
  onRecipe,
  onSelect,
  onDelete,
  onUpload,
}: PopulationLibraryScreenProps) {
  const selectedPopulation = populations.find((p) => p.id === selectedPopulationId);

  return (
    <div className="flex h-full flex-col">
      <div className="flex shrink-0 items-center gap-3 border-b border-slate-200 bg-white px-6 py-3">
        <h1 className="text-base font-semibold text-slate-900">Population Library</h1>
        <div className="flex-1" />
        {selectedPopulation && (
          <span className="text-xs text-slate-500">
            Selected: <span className="font-medium text-slate-700">{selectedPopulation.name}</span>
          </span>
        )}
        <Button size="sm" variant="outline" className="h-8 gap-1.5" onClick={onUpload}>
          <Upload className="h-3.5 w-3.5" />
          Upload
        </Button>
      </div>

      <div className="flex-1 overflow-y-auto p-6">
        {loading && populations.length === 0 ? (
          <div className="flex items-center justify-center py-16 text-sm text-slate-400">
            Loading populations…
          </div>
        ) : populations.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-3 py-16">
            <p className="text-sm text-slate-500">No populations available.</p>
            <Button size="sm" onClick={onUpload}>Upload your own table</Button>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {populations.map((pop) => (
              <PopulationCard
                key={pop.id}
                population={pop}
                isSelected={pop.id === selectedPopulationId}
                onPreview={() => { onPreview(pop.id); }}
                onExplore={() => { onExplore(pop.id); }}
                onRecipe={() => { onRecipe(pop.id); }}
                onSelect={() => { onSelect(pop.id); }}
                onDelete={() => { onDelete(pop.id); }}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
