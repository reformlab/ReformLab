// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * PopulationProfiler — column profiler with histograms, value counts, and cross-tabs.
 *
 * Profile View tab within the Full Data Explorer.
 * Story 20.4 — AC-3(b).
 */

import { useState } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import type { ColumnProfile, CountOf, PopulationProfileResponse, PopulationCrosstabResponse } from "@/api/types";
import { CHART_COLORS } from "@/components/simulation/chart-theme";
import type { Dataset } from "@/hooks/useApi";
import { formatNumber } from "@/utils/formatters";

/** A statistic: with decimals when they matter, as for tonnes of CO2. */
function figure(value: number): string {
  return formatNumber(value, { decimals: Number.isInteger(value) || Math.abs(value) >= 1000 ? 0 : 2 });
}
import { OTHER, toBars } from "./crosstab";
import { DatasetView } from "./DatasetView";

// ============================================================================
// Types
// ============================================================================

export interface PopulationProfilerProps {
  profile: PopulationProfileResponse;
  crosstab?: Dataset<PopulationCrosstabResponse>;
  /** Without it, columns cannot be crossed. */
  onCrosstabRequest?: (colA: string, colB: string, count: CountOf) => void;
}

/** Above this, a chart of one bar per value cannot be read. */
const MAX_CROSSED_VALUES = 50;

// ============================================================================
// Stats card
// ============================================================================

function StatCard({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="flex flex-col rounded border border-slate-200 bg-slate-50 px-2 py-1.5">
      <span className="text-[10px] font-medium uppercase tracking-wide text-slate-400">{label}</span>
      <span className="text-xs font-semibold text-slate-800">{typeof value === "number" ? figure(value) : value}</span>
    </div>
  );
}

// ============================================================================
// Percentile bar
// ============================================================================

interface PercentileBarProps {
  p10: number;
  p25: number;
  p50: number;
  p75: number;
  p90: number;
  min: number;
  max: number;
}

function PercentileBar({ p10, p25, p50, p75, p90, min, max }: PercentileBarProps) {
  const range = max - min || 1;
  const pct = (v: number) => `${((v - min) / range) * 100}%`;

  return (
    <div className="relative h-4 w-full rounded bg-slate-100">
      {/* IQR box */}
      <div
        className="absolute inset-y-0 rounded bg-blue-200"
        style={{ left: pct(p25), width: `calc(${pct(p75)} - ${pct(p25)})` }}
      />
      {/* Median line */}
      <div
        className="absolute inset-y-0 w-0.5 bg-blue-500"
        style={{ left: pct(p50) }}
      />
      {/* Whiskers */}
      <div className="absolute inset-y-[40%] w-px bg-slate-400" style={{ left: pct(p10) }} />
      <div className="absolute inset-y-[40%] w-px bg-slate-400" style={{ left: pct(p90) }} />
    </div>
  );
}

// ============================================================================
// Numeric profile panel
// ============================================================================

function NumericProfile({ name, profile }: { name: string; profile: Extract<ColumnProfile, { type: "numeric" }> }) {
  if (profile.histogram_buckets.length === 0) {
    return (
      <p className="text-sm text-slate-600">
        {profile.count === profile.nulls
          ? "This column is empty."
          : `The value is the same everywhere: ${figure(profile.min)}.`}
      </p>
    );
  }

  const histData = profile.histogram_buckets.map((b) => ({
    bin: figure(b.bin_start),
    count: b.count,
  }));

  return (
    <div className="flex flex-col gap-4">
      <div>
        <p className="mb-2 text-xs font-semibold text-slate-700">Distribution</p>
        <div aria-label={`Histogram for ${name}`}>
        <ResponsiveContainer width="100%" height={140}>
          <BarChart data={histData} margin={{ top: 2, right: 4, bottom: 2, left: 4 }}>
            <XAxis dataKey="bin" tick={{ fontSize: 9 }} interval="preserveStartEnd" />
            <YAxis tick={{ fontSize: 9 }} width={40} />
            <Tooltip
              formatter={(v) => [formatNumber(Number(v)), "count"]}
              contentStyle={{ fontSize: 11 }}
            />
            <Bar dataKey="count" fill="#94a3b8" radius={[2, 2, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
        </div>
      </div>

      {/* Percentile bar */}
      <div>
        <p className="mb-2 text-xs font-semibold text-slate-700">Percentiles</p>
        <PercentileBar
          p10={profile.percentiles.p10}
          p25={profile.percentiles.p25}
          p50={profile.percentiles.p50}
          p75={profile.percentiles.p75}
          p90={profile.percentiles.p90}
          min={profile.min}
          max={profile.max}
        />
        <p className="mt-1 text-[10px] text-slate-500">
          Box: middle half. Line: median. Small marks: 10% are below the first, 10% above the second.
        </p>
      </div>

      {/* Stats grid */}
      <div className="grid grid-cols-3 gap-1.5">
        <StatCard label="min" value={profile.min} />
        <StatCard label="max" value={profile.max} />
        <StatCard label="mean" value={Math.round(profile.mean)} />
        <StatCard label="p10" value={Math.round(profile.percentiles.p10)} />
        <StatCard label="median" value={Math.round(profile.median)} />
        <StatCard label="p90" value={Math.round(profile.percentiles.p90)} />
        <StatCard label="std" value={Math.round(profile.std)} />
        <StatCard label="nulls" value={`${profile.null_pct.toFixed(1)}%`} />
      </div>
    </div>
  );
}

// ============================================================================
// Categorical profile panel
// ============================================================================

function CategoricalProfile({
  name,
  profile,
  others,
  onCrosstab,
}: {
  name: string;
  profile: Extract<ColumnProfile, { type: "categorical" }>;
  /** Columns that can be crossed with this one. */
  others: string[];
  onCrosstab: (colB: string) => void;
}) {
  const [crosstabCol, setCrosstabCol] = useState("");

  const topValues = profile.value_counts.slice(0, 20);

  return (
    <div className="flex flex-col gap-4">
      <div>
        <div className="mb-2 flex items-center gap-2">
          <p className="text-xs font-semibold text-slate-700">Value counts</p>
          <Badge variant="secondary" className="text-[10px]">
            {formatNumber(profile.cardinality)} unique
          </Badge>
        </div>
        <div aria-label={`Value counts for ${name}`}>
        <ResponsiveContainer width="100%" height={Math.min(topValues.length * 22 + 20, 300)}>
          <BarChart
            data={topValues}
            layout="vertical"
            margin={{ top: 2, right: 40, bottom: 2, left: 4 }}
          >
            <XAxis type="number" tick={{ fontSize: 9 }} />
            <YAxis type="category" dataKey="value" tick={{ fontSize: 9 }} width={80} />
            <Tooltip
              formatter={(v) => [formatNumber(Number(v)), "count"]}
              contentStyle={{ fontSize: 11 }}
            />
            <Bar dataKey="count" fill="#94a3b8" radius={[0, 2, 2, 0]} />
          </BarChart>
        </ResponsiveContainer>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-1.5">
        <StatCard label="count" value={profile.count} />
        <StatCard label="nulls" value={`${profile.null_pct.toFixed(1)}%`} />
      </div>

      {/* Cross-tab selector */}
      {others.length > 0 && <div>
        <p className="mb-1.5 text-xs font-semibold text-slate-700">Cross-tabulate with</p>
        <select
          className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700"
          value={crosstabCol}
          onChange={(e) => {
            setCrosstabCol(e.target.value);
            if (e.target.value) onCrosstab(e.target.value);
          }}
          aria-label="Cross-tab column selector"
        >
          <option value="">Select column…</option>
          {others.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
      </div>}
    </div>
  );
}

// ============================================================================
// Boolean profile panel
// ============================================================================

function BooleanProfile({ profile }: { profile: Extract<ColumnProfile, { type: "boolean" }> }) {
  const trueRatio = profile.count > 0 ? profile.true_count / profile.count : 0;
  const falseRatio = 1 - trueRatio;

  return (
    <div className="flex flex-col gap-4">
      {/* Proportion bar */}
      <div>
        <p className="mb-2 text-xs font-semibold text-slate-700">Distribution</p>
        <div className="flex h-6 w-full overflow-hidden rounded">
          <div
            className="flex items-center justify-center bg-blue-500 text-[10px] font-medium text-white"
            style={{ width: `${trueRatio * 100}%` }}
          >
            {trueRatio > 0.1 ? `${(trueRatio * 100).toFixed(0)}%` : ""}
          </div>
          <div
            className="flex items-center justify-center bg-slate-300 text-[10px] font-medium text-slate-700"
            style={{ width: `${falseRatio * 100}%` }}
          >
            {falseRatio > 0.1 ? `${(falseRatio * 100).toFixed(0)}%` : ""}
          </div>
        </div>
        <div className="mt-1 flex justify-between text-[10px] text-slate-400">
          <span>True ({formatNumber(profile.true_count)})</span>
          <span>False ({formatNumber(profile.false_count)})</span>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-1.5">
        <StatCard label="count" value={profile.count} />
        <StatCard label="nulls" value={`${profile.null_pct.toFixed(1)}%`} />
      </div>
    </div>
  );
}

// ============================================================================
// Cross-tab chart
// ============================================================================

const [OTHER_COLOR, ...GROUP_COLORS] = CHART_COLORS;

function CrosstabChart({ crosstab }: { crosstab: PopulationCrosstabResponse }) {
  const { col_a: colA, col_b: colB, truncated } = crosstab;
  const { bars, groups } = toBars(crosstab, GROUP_COLORS.length);

  return (
    <div className="mt-4">
      <p className="mb-2 text-xs font-semibold text-slate-700">
        {colA} × {colB}
      </p>
      <div aria-label={`Cross-tab: ${colA} × ${colB}`}>
      <ResponsiveContainer width="100%" height={240}>
        <BarChart data={bars} margin={{ top: 2, right: 4, bottom: 20, left: 4 }}>
          <XAxis dataKey="value" tick={{ fontSize: 9 }} angle={-30} textAnchor="end" />
          <YAxis tick={{ fontSize: 9 }} width={40} />
          <Tooltip contentStyle={{ fontSize: 11 }} />
          <Legend verticalAlign="top" wrapperStyle={{ fontSize: 11 }} />
          {groups.map((group, i) => (
            <Bar
              key={group}
              dataKey={`n:${group}`}
              name={group}
              stackId="cross-tab"
              fill={group === OTHER ? OTHER_COLOR : GROUP_COLORS[i]}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
      </div>
      {truncated && (
        <p className="text-[10px] text-slate-500">Only the {formatNumber(crosstab.data.length)} most frequent pairs are counted.</p>
      )}
    </div>
  );
}

// ============================================================================
// Main component
// ============================================================================

export function PopulationProfiler({
  profile,
  crosstab,
  onCrosstabRequest,
}: PopulationProfilerProps) {
  const [selectedCol, setSelectedCol] = useState<string>(
    profile.columns[0]?.name ?? "",
  );

  const [counted, setCounted] = useState<CountOf>("households");
  const [crossedWith, setCrossedWith] = useState<string | null>(null);
  const hasHouseholds = profile.columns.some((c) => c.households);

  const selectedEntry = profile.columns.find((c) => c.name === selectedCol);
  const shown = (counted === "households" && selectedEntry?.households) || selectedEntry?.profile;
  const crossable = onCrosstabRequest
    ? profile.columns.filter((c) => c.profile.type === "categorical" && c.profile.cardinality <= MAX_CROSSED_VALUES)
    : [];
  const canCross = crossable.some((c) => c.name === selectedCol);
  const others = canCross ? crossable.map((c) => c.name).filter((name) => name !== selectedCol) : [];

  return (
    <div className="flex h-full">
      {/* Column list sidebar */}
      <div className="w-44 shrink-0 border-r border-slate-200">
        <div className="px-3 py-2">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Columns</p>
        </div>
        <ScrollArea className="h-[calc(100%-2rem)]">
          <div className="flex flex-col gap-0.5 px-2 pb-4">
            {profile.columns.map((col) => {
              const colProfile = col.profile;
              const badge =
                colProfile.type === "numeric"
                  ? "num"
                  : colProfile.type === "categorical"
                  ? "cat"
                  : "bool";
              return (
                <button
                  key={col.name}
                  type="button"
                  className={`flex w-full items-center gap-1.5 rounded px-2 py-1.5 text-left text-xs transition-colors ${
                    selectedCol === col.name
                      ? "bg-blue-50 text-blue-700 font-medium"
                      : "text-slate-600 hover:bg-slate-100"
                  }`}
                  onClick={() => {
                    setSelectedCol(col.name);
                    setCrossedWith(null);
                  }}
                >
                  <Badge variant="secondary" className="shrink-0 text-[9px] px-1 py-0">
                    {badge}
                  </Badge>
                  <span className="truncate">{col.name}</span>
                </button>
              );
            })}
          </div>
        </ScrollArea>
      </div>

      {/* Profile panel */}
      <div className="flex-1 overflow-y-auto p-4">
        {selectedEntry ? (
          <div>
            <div className="mb-3 flex items-center gap-2">
              <h3 className="text-sm font-semibold text-slate-900">{selectedEntry.name}</h3>
              <Badge variant="secondary" className="text-xs">
                {selectedEntry.profile.type}
              </Badge>
            </div>
            <Separator className="mb-4" />
            {!hasHouseholds && profile.why_rows ? (
              <p className="mb-4 text-xs text-slate-600">Counted in rows, not in households. {profile.why_rows}.</p>
            ) : null}
            {hasHouseholds && (
              <div className="mb-4 flex items-center gap-2 text-xs text-slate-600">
                <label htmlFor="counted">Count</label>
                <select
                  id="counted"
                  className="rounded border border-slate-200 bg-white px-2 py-1 text-slate-700"
                  value={counted}
                  onChange={(e) => {
                    const count = e.target.value as CountOf;
                    setCounted(count);
                    if (crossedWith) onCrosstabRequest?.(selectedCol, crossedWith, count);
                  }}
                >
                  <option value="households">Households (household_weight)</option>
                  <option value="rows">Rows of the file</option>
                </select>
                {counted === "households" && !selectedEntry.households && <span>This column is counted in rows.</span>}
              </div>
            )}

            {shown?.type === "numeric" && <NumericProfile name={selectedEntry.name} profile={shown} />}
            {shown?.type === "categorical" && (
              <CategoricalProfile
                name={selectedEntry.name}
                key={selectedEntry.name}
                profile={shown}
                others={others}
                onCrosstab={(colB) => {
                  setCrossedWith(colB);
                  onCrosstabRequest?.(selectedCol, colB, hasHouseholds ? counted : "rows");
                }}
              />
            )}
            {shown?.type === "boolean" && <BooleanProfile profile={shown} />}

            {/* Cross-tab result */}
            {canCross && crosstab && (crosstab.data === null || crosstab.data.col_a === selectedCol) && (
              <DatasetView dataset={crosstab}>{(data) => <CrosstabChart crosstab={data} />}</DatasetView>
            )}
          </div>
        ) : (
          <div className="flex h-full items-center justify-center text-sm text-slate-400">
            Select a column to profile
          </div>
        )}
      </div>
    </div>
  );
}
