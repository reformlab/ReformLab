// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Results overview screen.
 *
 * Extracted from inline App.tsx results JSX (lines 360-381) into a dedicated
 * screen component following the ComparisonDashboardScreen pattern.
 *
 * Layout:
 *   - Metadata header: run_id (12+ chars with copy), policy label, year range badge, status badge, action buttons
 *   - Tabbed content: Overview | Data & Export | Detail
 * Shows ≥12 chars of run-id with copy-to-clipboard button.
 * Detail tab shows skeleton immediately on first open.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { Copy, Check, Download } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { RunEffects } from "@/components/simulation/RunEffects";
import { ResultDetailView } from "@/components/simulation/ResultDetailView";
import type { ResultDetailResponse, ResultListItem } from "@/api/types";
import { getResult } from "@/api/results";
import { statusVariant } from "@/lib/status-variants";
import { NO_HOUSEHOLDS } from "@/utils/results-kept";
import { policyLabel } from "@/utils/run-labels";
import { toast } from "sonner";

// ============================================================================
// RunIdDisplay sub-component with copy button
// ============================================================================

interface RunIdDisplayProps {
  runId: string;
}

function RunIdDisplay({ runId }: RunIdDisplayProps) {
  const [copied, setCopied] = useState(false);

  // Show at least 12 characters of the run-id
  const displayId = runId.slice(0, 12);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(runId);
      setCopied(true);
      toast.success("Run ID copied");
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error("Failed to copy");
    }
  };

  return (
    <div className="flex items-center gap-1">
      <span
        className="font-mono text-xs text-slate-500 tabular-nums"
        title={runId} // Full ID available via tooltip
      >
        {displayId}
      </span>
      <span
        role="button"
        tabIndex={0}
        onClick={handleCopy}
        aria-label={`Copy full run ID: ${runId}`}
        className="text-slate-400 hover:text-slate-600 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-1 rounded p-0.5 cursor-pointer"
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            handleCopy();
          }
        }}
      >
        {copied ? (
          <Check className="h-3 w-3 text-emerald-500" />
        ) : (
          <Copy className="h-3 w-3" />
        )}
      </span>
    </div>
  );
}

// ============================================================================
// Types
// ============================================================================

type TabValue = "overview" | "export" | "detail";

export interface ResultsOverviewScreenProps {
  /** The run to show, or null when nothing has been run yet. */
  run: ResultListItem | null;
  onCompare: () => void;
  onRunAgain: () => void;
  onExportCsv: () => void;
  onExportParquet: () => void;
}

// ============================================================================
// Component
// ============================================================================

export function ResultsOverviewScreen({
  run,
  onCompare,
  onRunAgain,
  onExportCsv,
  onExportParquet,
}: ResultsOverviewScreenProps) {
  const [activeTab, setActiveTab] = useState<TabValue>("overview");
  const [resultDetail, setResultDetail] = useState<ResultDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState(false);
  // Tracks the most recent run_id to discard stale in-flight responses after a run switch.
  const activeRunIdRef = useRef<string | null>(null);

  // Reset cached detail when the active run changes; update ref so async callbacks
  // can guard against committing results for a superseded run.
  useEffect(() => {
    activeRunIdRef.current = run?.run_id ?? null;
    setResultDetail(null);
    setDetailError(false);
  }, [run?.run_id]);

  const loadDetail = useCallback(async () => {
    if (!run?.run_id || resultDetail !== null || detailLoading) return;
    const capturedRunId = run.run_id;
    setDetailLoading(true);
    setDetailError(false);
    try {
      const detail = await getResult(capturedRunId);
      // Guard: discard if the user switched to a different run while this was in-flight.
      if (activeRunIdRef.current === capturedRunId) {
        setResultDetail(detail);
      }
    } catch {
      if (activeRunIdRef.current === capturedRunId) {
        setDetailError(true);
      }
    } finally {
      if (activeRunIdRef.current === capturedRunId) {
        setDetailLoading(false);
      }
    }
  }, [run, resultDetail, detailLoading]);

  const handleTabChange = (value: string) => {
    const tab = value as TabValue;
    setActiveTab(tab);
    if (tab === "detail") {
      void loadDetail();
    }
  };

  if (run === null) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-lg border border-slate-200 bg-white p-12 text-center">
        <p className="text-sm text-slate-500">Nothing has been run yet for this scenario.</p>
        <div className="flex gap-2">
          <Button size="sm" onClick={onRunAgain}>Go to the simulation</Button>
          <Button size="sm" variant="outline" onClick={onCompare}>Compare Runs</Button>
        </div>
      </div>
    );
  }

  const completed = run.status === "completed";

  return (
    <section className="space-y-3">
      {/* Header — metadata left, actions right */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white p-3">
        <div className="flex min-w-0 items-center gap-3 whitespace-nowrap">
          {/* Run ID with copy button */}
          <RunIdDisplay runId={run.run_id} />
          <span className="truncate text-sm font-semibold text-slate-900">{policyLabel(run)}</span>
          <Badge variant="secondary" className="text-xs">
            {run.start_year}–{run.end_year}
          </Badge>
          <Badge variant={statusVariant(run.status)} className="text-xs">
            {run.status}
          </Badge>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <Button size="sm" onClick={onCompare}>
            Compare Runs
          </Button>
          <Button variant="ghost" size="sm" onClick={onRunAgain}>
            Run Again
          </Button>
        </div>
      </div>

      {/* Tabbed content */}
      <Tabs value={activeTab} onValueChange={handleTabChange}>
        <div className="rounded-lg border border-slate-200 bg-white">
          <TabsList className="w-full justify-start border-b border-slate-200 bg-white">
            <TabsTrigger value="overview">Overview</TabsTrigger>
            <TabsTrigger value="export">Data &amp; Export</TabsTrigger>
            <TabsTrigger value="detail">Detail</TabsTrigger>
          </TabsList>

          <div className="p-3">
            {/* Overview tab */}
            <TabsContent value="overview">
              {completed ? (
                <RunEffects runId={run.run_id} />
              ) : (
                <p className="text-xs text-slate-500">This run did not complete, so it has no results.</p>
              )}
            </TabsContent>

            {/* Data & Export tab */}
            <TabsContent value="export">
              <div className="space-y-3">
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <p className="mb-2 text-sm font-semibold text-slate-900">Export Results</p>
                  {run.keep === "groups" ? <p className="mb-2 text-xs text-slate-700">{NO_HOUSEHOLDS}</p> : null}
                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="text-xs font-medium text-slate-700">CSV</p>
                        <p className="text-xs text-slate-500">Tabular data for spreadsheets</p>
                      </div>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={onExportCsv}
                        disabled={!completed || run.keep === "groups"}
                      >
                        <Download className="mr-1 h-3.5 w-3.5" /> Export CSV
                      </Button>
                    </div>
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="text-xs font-medium text-slate-700">Parquet</p>
                        <p className="text-xs text-slate-500">
                          Columnar format for programmatic analysis
                        </p>
                      </div>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={onExportParquet}
                        disabled={!completed || run.keep === "groups"}
                      >
                        <Download className="mr-1 h-3.5 w-3.5" /> Export Parquet
                      </Button>
                    </div>
                  </div>
                </div>
              </div>
            </TabsContent>

            {/* Detail tab */}
            <TabsContent value="detail">
              {detailLoading || (resultDetail === null && !detailError) ? (
                <div aria-busy="true" role="status" className="space-y-2">
                  <span className="sr-only">Loading detail</span>
                  <Skeleton className="h-3 w-full" />
                  <Skeleton className="h-3 w-5/6" />
                  <Skeleton className="h-3 w-full" />
                  <Skeleton className="h-3 w-2/3" />
                </div>
              ) : detailError ? (
                <p className="text-xs text-slate-400">Detail unavailable.</p>
              ) : resultDetail !== null ? (
                <ResultDetailView detail={resultDetail} />
              ) : null}
            </TabsContent>
          </div>
        </div>
      </Tabs>
    </section>
  );
}
