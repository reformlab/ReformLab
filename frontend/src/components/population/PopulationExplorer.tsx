// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * PopulationExplorer — full-screen data explorer with Table, Profile, and Summary tabs.
 *
 * Renders when activeSubView === "population-explorer". Shows a tab-based explorer
 * for deep investigation of a population dataset.
 *
 * Story 20.4 — AC-3.
 */

import { useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { DatasetView } from "./DatasetView";
import { MergeAssumptions } from "./MergeAssumptions";
import { PopulationDataTable } from "./PopulationDataTable";
import { PopulationProfiler } from "./PopulationProfiler";
import { PopulationSummaryView } from "./PopulationSummaryView";
import { usePopulationCrosstab, usePopulationPreview, usePopulationProfile, type Dataset } from "@/hooks/useApi";
import type { CountOf, PopulationLibraryItem, PopulationPreviewResponse, PopulationProfileResponse } from "@/api/types";

// ============================================================================
// Types
// ============================================================================

export interface PopulationExplorerProps {
  populationId: string | null;
  onBack: () => void;
  /** When provided, uses this data instead of fetching via hooks. */
  externalData?: {
    preview: Dataset<PopulationPreviewResponse>;
    profile: Dataset<PopulationProfileResponse>;
  };
  /** Label for the back button (defaults to "Back to Library"). */
  backLabel?: string;
  /** The entry of the library, which says how a merged population was made. */
  population?: PopulationLibraryItem;
}

// ============================================================================
// Main component
// ============================================================================

export function PopulationExplorer({
  populationId,
  onBack,
  externalData,
  backLabel = "Back to Library",
  population,
}: PopulationExplorerProps) {
  const [crossed, setCrossed] = useState<{ id: string | null; colA: string; colB: string; count: CountOf } | null>(
    null,
  );
  const ownPreview = usePopulationPreview(externalData ? null : populationId);
  const ownProfile = usePopulationProfile(externalData ? null : populationId);
  const preview = externalData?.preview ?? ownPreview;
  const profile = externalData?.profile ?? ownProfile;
  const pair = crossed?.id === populationId ? crossed : null;
  const crosstab = usePopulationCrosstab(populationId, pair?.colA ?? null, pair?.colB ?? null, pair?.count);
  const households = profile.data?.columns.find((column) => column.households)?.households?.count;

  // Empty state — no population selected
  if (!populationId) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-4 text-center">
        <p className="text-sm text-slate-500">
          Select a population from the library to explore
        </p>
        <Button size="sm" variant="outline" onClick={onBack}>
          Back to Library
        </Button>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <div className="flex shrink-0 items-center gap-3 border-b border-slate-200 bg-white px-6 py-3">
        <Button
          size="sm"
          variant="ghost"
          className="h-8 gap-1.5 text-xs"
          onClick={onBack}
          aria-label={backLabel}
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          {backLabel}
        </Button>
        <span className="text-slate-300">|</span>
        <span className="text-sm font-semibold text-slate-900">{preview.data?.name ?? populationId}</span>
        {preview.data && (
          <>
            <Badge variant="secondary" className="text-xs">
              {preview.data.total_rows.toLocaleString()} rows
            </Badge>
            {households !== undefined && (
              <Badge variant="secondary" className="text-xs">
                stand for {households.toLocaleString()} households
              </Badge>
            )}
            <Badge variant="outline" className="text-xs">
              {preview.data.columns.length} cols
            </Badge>
          </>
        )}
      </div>

      {population?.merge_assumptions?.length ? (
        <div className="shrink-0 border-b border-slate-200 bg-white px-6 py-2">
          <MergeAssumptions population={population} />
        </div>
      ) : null}

      {/* Tabs */}
      <Tabs defaultValue="table" className="flex flex-1 flex-col overflow-hidden">
        <div className="shrink-0 border-b border-slate-200 bg-white px-6 py-2">
          <TabsList>
            <TabsTrigger value="table">Table</TabsTrigger>
            <TabsTrigger value="profile">Profile</TabsTrigger>
            <TabsTrigger value="summary">Summary</TabsTrigger>
          </TabsList>
        </div>

        <TabsContent value="table" className="flex-1 overflow-hidden m-0">
          <DatasetView dataset={preview}>
            {(data) => <PopulationDataTable rows={data.rows} columns={data.columns} totalRows={data.total_rows} />}
          </DatasetView>
        </TabsContent>

        <TabsContent value="profile" className="flex-1 overflow-hidden m-0">
          <DatasetView dataset={profile}>
            {(data) => (
              <PopulationProfiler
                key={data.id}
                profile={data}
                crosstab={crosstab}
                onCrosstabRequest={
                  externalData
                    ? undefined
                    : (colA, colB, count) => { setCrossed({ id: populationId, colA, colB, count }); }
                }
              />
            )}
          </DatasetView>
        </TabsContent>

        <TabsContent value="summary" className="flex-1 overflow-y-auto m-0">
          <DatasetView dataset={profile}>
            {(data) => (
              <PopulationSummaryView
                rows={data.columns[0]?.profile.count ?? 0}
                households={households}
                profile={data}
              />
            )}
          </DatasetView>
        </TabsContent>
      </Tabs>
    </div>
  );
}
