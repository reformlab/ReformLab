// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Send a table of households. The server checks it, and what it answers is shown as it is. */

import { useEffect, useRef, useState } from "react";
import { CheckCircle2, Upload } from "lucide-react";

import { getTableColumns, uploadPopulation } from "@/api/populations";
import type { PopulationLibraryItem, TableColumn } from "@/api/types";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { describeError, type ErrorState } from "@/utils/errors";
import { sizeOf } from "@/utils/population";
import { PopulationWarnings } from "./PopulationWarnings";

const GUIDE = "https://docs.reform-lab.eu/your-own-table/";

export interface PopulationUploadZoneProps {
  onClose: () => void;
  /** The server has accepted the file: the population is in the library. */
  onUploaded: (population: PopulationLibraryItem) => void;
  /** Use the new population in the scenario. */
  onSelect: (id: string) => void;
}

type Step =
  | { name: "choose" }
  | { name: "sending"; file: string }
  | { name: "refused"; error: ErrorState }
  | { name: "added"; population: PopulationLibraryItem };

function ExpectedColumns({ columns }: { columns: TableColumn[] }) {
  return (
    <table className="w-full text-xs text-slate-700">
      <caption className="pb-1 text-left text-slate-700">One row per household, with these columns:</caption>
      <tbody>
        {columns.map(({ name, label, unit, rule, required, energy }) => (
          <tr key={name} className="border-t border-slate-100 align-top">
            <td className="py-1 pr-3 font-mono text-slate-900">{name}</td>
            <td className="py-1 pr-3">{label}{unit ? <>, in <span className="font-medium">{unit}</span></> : null}, {rule}</td>
            <td className="whitespace-nowrap py-1">{required ? "Required" : energy ? "At least one of these" : "Optional"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function PopulationUploadZone({ onClose, onUploaded, onSelect }: PopulationUploadZoneProps) {
  const [step, setStep] = useState<Step>({ name: "choose" });
  const [dragging, setDragging] = useState(false);
  const [columns, setColumns] = useState<TableColumn[]>([]);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let current = true;
    // Without the list, a file can still be sent and the server says what it lacks
    getTableColumns().then((list) => { if (current) setColumns(list); }).catch(() => {});
    return () => { current = false; };
  }, []);

  async function send(file: File | undefined) {
    if (!file) return;
    setStep({ name: "sending", file: file.name });
    try {
      const population = await uploadPopulation(file);
      setStep({ name: "added", population });
      onUploaded(population);
    } catch (error) {
      setStep({ name: "refused", error: describeError(error, `${file.name} was not sent`) });
    }
  }

  return (
    <Dialog title="Upload your own table" onClose={onClose} className="max-w-2xl">
        {step.name === "choose" ? (
          <>
            <div
              className={`flex flex-col items-center gap-3 rounded-lg border-2 border-dashed p-8 text-center transition-colors ${
                dragging ? "border-blue-500 bg-blue-50" : "border-slate-300 bg-slate-50 hover:border-slate-400"
              }`}
              onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => { setDragging(false); }}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                void send(e.dataTransfer.files[0]);
              }}
              aria-label="Drop zone for population file"
            >
              <Upload className="h-8 w-8 text-slate-400" />
              <p className="text-sm font-medium text-slate-700">
                Drop a CSV or Parquet file here, or{" "}
                <button
                  type="button"
                  className="text-blue-600 underline hover:text-blue-700"
                  onClick={() => { fileInputRef.current?.click(); }}
                >
                  choose one
                </button>
              </p>
            </div>
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,.parquet"
              aria-label="Table of households"
              className="hidden"
              onChange={(e) => { void send(e.target.files?.[0]); }}
            />
            {columns.length > 0 ? <ExpectedColumns columns={columns} /> : null}
            <p className="text-xs text-slate-600">
              Everyone who can open this ReformLab sees the file you send.{" "}
              <a href={GUIDE} target="_blank" rel="noreferrer" className="text-blue-700 underline">How to prepare a table</a>
            </p>
          </>
        ) : null}

        {step.name === "sending" ? (
          <p role="status" className="py-8 text-center text-sm text-slate-600">Sending and checking {step.file}…</p>
        ) : null}

        {step.name === "refused" ? (
          <>
            <ErrorAlert {...step.error} />
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={onClose}>Close</Button>
              <Button size="sm" onClick={() => { setStep({ name: "choose" }); }}>Send another file</Button>
            </div>
          </>
        ) : null}

        {step.name === "added" ? (
          <>
            <p role="status" className="flex items-start gap-2 text-sm text-slate-800">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <span>
                <span className="font-medium">{step.population.name}</span> is in the library: {sizeOf(step.population)}.
              </span>
            </p>
            <PopulationWarnings warnings={step.population.warnings} />
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={onClose}>Close</Button>
              <Button size="sm" onClick={() => { onSelect(step.population.id); }}>Use it in the scenario</Button>
            </div>
          </>
        ) : null}
    </Dialog>
  );
}
