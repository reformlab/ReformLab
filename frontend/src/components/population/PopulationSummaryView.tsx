// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * PopulationSummaryView — dataset-level overview tab.
 *
 * Shows row/column counts, type breakdown, and completeness table.
 * Summary View tab within the Full Data Explorer.
 */

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { PopulationProfileResponse, Unit } from "@/api/types";
import { t } from "@/language";
import { formatNumber, formatPercent } from "@/utils/formatters";

// ============================================================================
// Types
// ============================================================================

export interface PopulationSummaryViewProps {
  rows: number;
  /** How many households the rows stand for, once known. */
  households: number | null;
  unit: Unit;
  profile: PopulationProfileResponse;
  /** By column, what it holds. */
  meanings: Record<string, string>;
}

// ============================================================================
// Main component
// ============================================================================

export function PopulationSummaryView({ rows, households, unit, profile, meanings }: PopulationSummaryViewProps) {
  const count = (type: string) => profile.columns.filter((column) => column.profile.type === type).length;
  const numericCount = count("numeric");
  const categoricalCount = count("categorical");

  return (
    <div className="flex flex-col gap-6 p-4">
      {/* Overview cards */}
      <div>
        <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
          {t.summary.overview}
        </h3>
        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-center">
            <p className="text-2xl font-bold text-slate-900">
              {formatNumber(rows)}
            </p>
            <p className="text-xs text-slate-500">{t.summary.rows}</p>
          </div>
          {households !== null && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-center">
              <p className="text-2xl font-bold text-slate-900">{formatNumber(households)}</p>
              <p className="text-xs text-slate-500">{t.summary.standFor(t.units[unit])}</p>
            </div>
          )}
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-center">
            <p className="text-2xl font-bold text-slate-900">{profile.columns.length}</p>
            <p className="text-xs text-slate-500">{t.summary.columns}</p>
          </div>
        </div>
      </div>

      {/* Column type breakdown */}
      <div>
        <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
          {t.summary.types}
        </h3>
        <div className="flex flex-wrap gap-2">
          {numericCount > 0 && (
            <Badge variant="secondary">{t.summary.numeric(numericCount)}</Badge>
          )}
          {categoricalCount > 0 && (
            <Badge variant="outline">{t.summary.categorical(categoricalCount)}</Badge>
          )}
        </div>
      </div>

      {/* Completeness table */}
      <div>
        <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
          {t.summary.completeness}
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50">
                <th className="px-3 py-2 text-left font-semibold text-slate-700">{t.summary.column}</th>
                <th className="px-3 py-2 text-left font-semibold text-slate-700">{t.summary.type}</th>
                <th className="px-3 py-2 text-right font-semibold text-slate-700">
                  {t.summary.nulls}
                </th>
                <th className="px-3 py-2 text-right font-semibold text-slate-700">
                  {t.summary.distinct}
                </th>
              </tr>
            </thead>
            <tbody>
              {profile.columns.map(({ name, profile: col }) => (
                <tr
                  key={name}
                  className={cn(
                    "border-b border-slate-100",
                    col.null_pct > 50 && "bg-red-50",
                    col.null_pct > 10 && col.null_pct <= 50 && "bg-amber-50",
                  )}
                >
                  <td className="px-3 py-1.5 font-medium text-slate-800">
                    {name}
                    {meanings[name] ? <p className="font-normal text-slate-600">{meanings[name]}</p> : null}
                  </td>
                  <td className="px-3 py-1.5">
                    <Badge variant="secondary" className="text-[10px]">
                      {t.profile.kinds[col.type]}
                    </Badge>
                  </td>
                  <td
                    className={cn(
                      "px-3 py-1.5 text-right font-mono",
                      col.null_pct > 50 && "font-semibold text-red-700",
                      col.null_pct > 10 && col.null_pct <= 50 && "font-semibold text-amber-700",
                      col.null_pct === 0 && "text-slate-400",
                    )}
                  >
                    {formatPercent(col.null_pct / 100, { decimals: 1 })}
                  </td>
                  <td className="px-3 py-1.5 text-right font-mono text-slate-500">
                    {col.type === "categorical" ? formatNumber(col.cardinality) : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
