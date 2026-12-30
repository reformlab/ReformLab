// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Everything about a run that few people need: its downloads, what it kept and its identifiers. */

import { useEffect, useState } from "react";
import { Download } from "lucide-react";

import { exportResult, type ExportFormat, getResult } from "@/api/results";
import type { ResultDetailResponse, ResultListItem } from "@/api/types";
import { Button } from "@/components/ui/button";
import { t } from "@/language";
import { reasonOf, toastError } from "@/utils/errors";
import { formatNumber, formatTimestamp } from "@/utils/formatters";

/** Its part 6 does a run again from such a package. */
const REPLICATION_GUIDE = "https://github.com/reformlab/reformlab/blob/master/notebooks/quickstart.ipynb";

const downloads = (): { format: ExportFormat; label: string; what: string }[] => [
  { format: "csv", label: "CSV", what: t.details.csv },
  { format: "parquet", label: "Parquet", what: t.details.parquet },
  { format: "replication", label: t.details.package, what: t.details.packageText },
];

function linesOf(run: ResultDetailResponse): [label: string, value: string][] {
  const { keep, row_count: rows, investment_decisions: investment } = run;
  return [
    [t.details.rowsKept, t.details.rows(formatNumber(rows), keep === "groups")],
    [t.details.purchases, investment === null ? t.details.notRecorded : investment ? t.details.simulated : t.details.notSimulated],
    [t.details.started, formatTimestamp(run.started_at, "full")],
    [t.details.finished, formatTimestamp(run.finished_at, "full")],
    [t.details.population, run.population_id ?? t.details.notRecorded],
    [t.details.run, run.run_id],
    [t.details.record, run.manifest_id],
    [t.details.version, run.adapter_version],
    ...(run.columns ? [[t.details.columns, run.columns.join(", ")] as [string, string]] : []),
  ];
}

export function RunDetails({ run }: { run: ResultListItem }) {
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState<ResultDetailResponse | null>(null);
  const [problem, setProblem] = useState<unknown>(null);

  useEffect(() => {
    if (!open) return;
    let current = true;
    getResult(run.run_id)
      .then((answer) => { if (current) setDetail(answer); })
      .catch((error: unknown) => { if (current) setProblem(error); });
    return () => { current = false; };
  }, [open, run.run_id]);

  const downloadable = run.data_available && run.keep === "households";
  return (
    <details
      className="rounded-lg border border-slate-200 bg-white p-3 text-xs"
      onToggle={(event) => { setOpen(event.currentTarget.open); }}
    >
      <summary className="cursor-pointer text-sm font-medium text-slate-700">{t.details.title}</summary>
      <ul className="mt-3 space-y-2">
        {downloads().map(({ format, label, what }) => (
          <li key={format} className="flex items-center gap-3">
            <Button
              variant="outline"
              size="sm"
              className="w-44 shrink-0 justify-start"
              disabled={!downloadable}
              onClick={() => { exportResult(run.run_id, format).catch((error: unknown) => { toastError(error, t.details.failed); }); }}
            >
              <Download className="h-3.5 w-3.5" /> {label}
            </Button>
            <span className="text-slate-600">
              {what}{format === "replication" ? (
                <> <a href={REPLICATION_GUIDE} target="_blank" rel="noopener noreferrer" className="text-blue-700 underline">{t.details.packageGuide}</a></>
              ) : null}
            </span>
          </li>
        ))}
      </ul>
      {run.keep === "groups" ? <p className="mt-2 text-slate-700">{t.details.noHouseholds}</p> : null}
      {problem ? <p role="alert" className="mt-3 text-slate-700">{t.details.notAvailable(reasonOf(problem))}</p> : null}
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
