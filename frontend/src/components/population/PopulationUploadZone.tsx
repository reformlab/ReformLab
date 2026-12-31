// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Send a table of households, of tax households for a reform of the income tax, or of families for one of family
 * benefits. The server checks it, and what it answers is shown as it is.
 */

import { useEffect, useRef, useState } from "react";
import { CheckCircle2, Upload } from "lucide-react";

import { getTableColumns, uploadPopulation } from "@/api/populations";
import type { PopulationLibraryItem, Problem, TableColumn, Unit } from "@/api/types";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { both, say, t, textsOf } from "@/language";
import { describeError } from "@/utils/errors";
import { sizeOf } from "@/utils/population";
import { PopulationWarnings } from "./PopulationWarnings";

const GUIDE = "https://docs.reform-lab.eu/your-own-table/";

export interface PopulationUploadZoneProps {
  /** What each row stands for: the columns shown are those of this kind of table. The server accepts all of them. */
  unit: Unit;
  onClose: () => void;
  /** The server has accepted the file: the population is in the library. */
  onUploaded: (population: PopulationLibraryItem) => void;
  /** Use the new population in the scenario. */
  onSelect: (id: string) => void;
}

type Step =
  | { name: "choose" }
  | { name: "sending"; file: string }
  | { name: "refused"; error: Problem }
  | { name: "added"; population: PopulationLibraryItem };

function ExpectedColumns({ unit, columns }: { unit: Unit; columns: TableColumn[] }) {
  return (
    <table className="w-full text-xs text-slate-700">
      <caption className="pb-1 text-left text-slate-700">{textsOf(unit).upload.columns}</caption>
      <tbody>
        {columns.map(({ name, label, unit, rule, required, energy }) => (
          <tr key={name} className="border-t border-slate-100 align-top">
            <td className="py-1 pr-3 font-mono text-slate-900">{name}</td>
            <td className="py-1 pr-3">{t.upload.column(say(label), unit && say(unit), say(rule))}</td>
            <td className="whitespace-nowrap py-1">{required ? t.upload.required : energy ? t.upload.oneOfThese : t.upload.optional}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function PopulationUploadZone({ unit, onClose, onUploaded, onSelect }: PopulationUploadZoneProps) {
  const [step, setStep] = useState<Step>({ name: "choose" });
  const [dragging, setDragging] = useState(false);
  const [columns, setColumns] = useState<TableColumn[]>([]);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let current = true;
    // Without the list, a file can still be sent and the server says what it lacks
    getTableColumns(unit).then((list) => { if (current) setColumns(list); }).catch(() => {});
    return () => { current = false; };
  }, [unit]);

  async function send(file: File | undefined) {
    if (!file) return;
    setStep({ name: "sending", file: file.name });
    try {
      const population = await uploadPopulation(file);
      setStep({ name: "added", population });
      onUploaded(population);
    } catch (error) {
      setStep({ name: "refused", error: describeError(error, both(() => t.upload.notSent(file.name))) });
    }
  }

  return (
    <Dialog title={t.populations.upload} onClose={onClose} className="max-w-2xl">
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
              aria-label={t.upload.dropZone}
            >
              <Upload className="h-8 w-8 text-slate-400" />
              <p className="text-sm font-medium text-slate-700">
                {t.upload.dropHere}
                <button
                  type="button"
                  className="text-blue-600 underline hover:text-blue-700"
                  onClick={() => { fileInputRef.current?.click(); }}
                >
                  {t.upload.chooseOne}
                </button>
              </p>
            </div>
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,.parquet"
              aria-label={textsOf(unit).upload.file}
              className="hidden"
              onChange={(e) => { void send(e.target.files?.[0]); }}
            />
            {columns.length > 0 ? <ExpectedColumns unit={unit} columns={columns} /> : null}
            {t.upload.limits[unit] ? <p className="text-xs text-slate-700">{t.upload.limits[unit]}</p> : null}
            <p className="text-xs text-slate-600">
              {t.upload.shared}{" "}
              <a href={GUIDE} target="_blank" rel="noreferrer" className="text-blue-700 underline">{t.upload.guide}</a>
            </p>
          </>
        ) : null}

        {step.name === "sending" ? (
          <p role="status" className="py-8 text-center text-sm text-slate-600">{t.upload.sending(step.file)}</p>
        ) : null}

        {step.name === "refused" ? (
          <>
            <ErrorAlert {...step.error} />
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={onClose}>{t.close}</Button>
              <Button size="sm" onClick={() => { setStep({ name: "choose" }); }}>{t.upload.another}</Button>
            </div>
          </>
        ) : null}

        {step.name === "added" ? (
          <>
            <p role="status" className="flex items-start gap-2 text-sm text-slate-800">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <span>
                <span className="font-medium">{say(step.population.name)}</span>{t.upload.added(sizeOf(step.population))}
              </span>
            </p>
            <PopulationWarnings warnings={step.population.warnings} />
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={onClose}>{t.close}</Button>
              <Button size="sm" onClick={() => { onSelect(step.population.id); }}>{t.upload.use}</Button>
            </div>
          </>
        ) : null}
    </Dialog>
  );
}
