// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** One population in detail: its rows, the figures of each column, a summary, and how it was made. */

import { useState } from "react";
import { ArrowLeft } from "lucide-react";

import type { CountOf } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { usePopulation, usePopulationCrosstab, usePopulationPreview, usePopulationProfile } from "@/hooks/useApi";
import { say, t } from "@/language";
import { sizeOf } from "@/utils/population";
import { DatasetView } from "./DatasetView";
import { PopulationDataTable } from "./PopulationDataTable";
import { PopulationProfiler } from "./PopulationProfiler";
import { PopulationRecipe } from "./PopulationRecipe";
import { PopulationSummaryView } from "./PopulationSummaryView";

export type ExplorerTab = "table" | "profile" | "summary" | "recipe";

export interface PopulationExplorerProps {
  populationId: string;
  /** The tab open at first. */
  firstTab?: ExplorerTab;
  onBack: () => void;
}

export function PopulationExplorer({ populationId, firstTab = "table", onBack }: PopulationExplorerProps) {
  const [pair, setPair] = useState<{ colA: string; colB: string; count: CountOf } | null>(null);
  const population = usePopulation(populationId);
  const preview = usePopulationPreview(populationId);
  const profile = usePopulationProfile(populationId);
  const crosstab = usePopulationCrosstab(populationId, pair?.colA ?? null, pair?.colB ?? null, pair?.count);
  const meanings = Object.fromEntries((preview.data?.columns ?? []).map(({ name, description }) => [name, say(description ?? "")]));

  return (
    <div className="flex h-full flex-col">
      <div className="flex shrink-0 items-center gap-3 border-b border-slate-200 bg-white px-6 py-3">
        <Button size="sm" variant="ghost" className="h-8 gap-1.5 text-xs" onClick={onBack}>
          <ArrowLeft className="h-3.5 w-3.5" />
          {t.populations.all}
        </Button>
        <span className="text-slate-300">|</span>
        <span className="text-sm font-semibold text-slate-900">{say(population.data?.name ?? populationId)}</span>
        {population.data ? <Badge variant="secondary" className="text-xs">{sizeOf(population.data)}</Badge> : null}
      </div>

      <Tabs defaultValue={firstTab} className="flex flex-1 flex-col overflow-hidden">
        <div className="shrink-0 border-b border-slate-200 bg-white px-6 py-2">
          <TabsList>
            <TabsTrigger value="table">{t.populations.table}</TabsTrigger>
            <TabsTrigger value="profile">{t.populations.profile}</TabsTrigger>
            <TabsTrigger value="summary">{t.populations.summary}</TabsTrigger>
            <TabsTrigger value="recipe">{t.sourcesAndChecks}</TabsTrigger>
          </TabsList>
        </div>

        <TabsContent value="table" className="flex-1 overflow-hidden m-0">
          <DatasetView dataset={preview}>
            {(data) => (
              <PopulationDataTable rows={data.rows} columns={data.columns} totalRows={data.total_rows} values={population.data?.values} />
            )}
          </DatasetView>
        </TabsContent>

        <TabsContent value="profile" className="flex-1 overflow-hidden m-0">
          <DatasetView dataset={profile}>
            {(data) => (
              <PopulationProfiler
                profile={data}
                meanings={meanings}
                values={population.data?.values}
                crosstab={crosstab}
                onCrosstabRequest={(colA, colB, count) => { setPair({ colA, colB, count }); }}
              />
            )}
          </DatasetView>
        </TabsContent>

        <TabsContent value="summary" className="flex-1 overflow-y-auto m-0">
          <DatasetView dataset={profile}>
            {(data) => (
              <PopulationSummaryView
                rows={data.columns[0]?.profile.count ?? 0}
                households={population.data?.households ?? null}
                unit={population.data?.unit ?? "household"}
                profile={data}
                meanings={meanings}
              />
            )}
          </DatasetView>
        </TabsContent>

        <TabsContent value="recipe" className="flex-1 overflow-y-auto m-0">
          <DatasetView dataset={population}>{(data) => <PopulationRecipe population={data} />}</DatasetView>
        </TabsContent>
      </Tabs>
    </div>
  );
}
