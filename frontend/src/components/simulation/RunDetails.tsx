// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Everything about a run that few people need: its downloads, what it kept and its identifiers. */

import { type ReactNode, useEffect, useState } from "react";
import { Download } from "lucide-react";

import { exportResult, type ExportFormat, getResult } from "@/api/results";
import type { ResultDetailResponse, ResultListItem } from "@/api/types";
import { Button } from "@/components/ui/button";
import { reasonOf, toastError } from "@/utils/errors";
import { formatNumber, formatTimestamp } from "@/utils/formatters";
import { NO_HOUSEHOLDS } from "@/utils/results-kept";

/** Its part 6 does a run again from such a package. */
const REPLICATION_GUIDE = "https://github.com/reformlab/reformlab/blob/master/notebooks/quickstart.ipynb";

const DOWNLOADS: { format: ExportFormat; label: string; what: ReactNode }[] = [
  { format: "csv", label: "CSV", what: "Every household and year, for a spreadsheet." },
  { format: "parquet", label: "Parquet", what: "The same table, for Python or R." },
  {
    format: "replication",
    label: "Replication package",
    what: (
      <>
        The same table with the record of the run: policies, assumptions and the fingerprint of the file of households.
        This file is not inside. <a href={REPLICATION_GUIDE} target="_blank" rel="noopener noreferrer" className="text-blue-700 underline">How to do the run again</a>
      </>
    ),
  },
];

function linesOf(run: ResultDetailResponse): [label: string, value: string][] {
  const { keep, row_count: rows, investment_decisions: investment } = run;
  return [
    ["Rows kept", `${formatNumber(rows)}, ${keep === "groups" ? "one per group of households and year" : "one per row of the population and year"}`],
    ["Cars and heating systems bought", investment === null ? "Not recorded" : investment ? "Simulated" : "Not simulated"],
    ["Started", formatTimestamp(run.started_at, "full")],
    ["Finished", formatTimestamp(run.finished_at, "full")],
    ["Identifier of the population", run.population_id ?? "Not recorded"],
    ["Identifier of the run", run.run_id],
    ["Identifier of its record", run.manifest_id],
    ["Version of the calculation", run.adapter_version],
    ...(run.columns ? [["Columns", run.columns.join(", ")] as [string, string]] : []),
  ];
}

export function RunDetails({ run }: { run: ResultListItem }) {
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState<ResultDetailResponse | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    let current = true;
    getResult(run.run_id)
      .then((answer) => { if (current) setDetail(answer); })
      .catch((error: unknown) => { if (current) setProblem(reasonOf(error)); });
    return () => { current = false; };
  }, [open, run.run_id]);

  const downloadable = run.data_available && run.keep === "households";
  return (
    <details
      className="rounded-lg border border-slate-200 bg-white p-3 text-xs"
      onToggle={(event) => { setOpen(event.currentTarget.open); }}
    >
      <summary className="cursor-pointer text-sm font-medium text-slate-700">Downloads and details of this run</summary>
      <ul className="mt-3 space-y-2">
        {DOWNLOADS.map(({ format, label, what }) => (
          <li key={format} className="flex items-center gap-3">
            <Button
              variant="outline"
              size="sm"
              className="w-44 shrink-0 justify-start"
              disabled={!downloadable}
              onClick={() => { exportResult(run.run_id, format).catch((error: unknown) => { toastError(error, "The download failed"); }); }}
            >
              <Download className="h-3.5 w-3.5" /> {label}
            </Button>
            <span className="text-slate-600">{what}</span>
          </li>
        ))}
      </ul>
      {run.keep === "groups" ? <p className="mt-2 text-slate-700">{NO_HOUSEHOLDS}</p> : null}
      {problem ? <p role="alert" className="mt-3 text-slate-700">The details are not available: {problem}.</p> : null}
      {detail ? (
        <dl className="mt-4 grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1">
          {linesOf(detail).map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-slate-600">{label}</dt>
              <dd className="break-words text-slate-900">{value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
    </details>
  );
}
