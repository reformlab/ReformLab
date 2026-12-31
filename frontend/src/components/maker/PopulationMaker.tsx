// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Make a population from published tables: the tables, the number of households, what they burn, and what goes with
 * what. The page changes the description that the command line reads, so what it does not show stays, and it can be
 * downloaded at any time. The server makes the households and compares them with each table.
 */

import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowLeft, Download, FileUp, Pencil, Plus, Table2, Trash2 } from "lucide-react";

import { buildPopulation, getArchive, getExampleInputs, getPopulationInputs, getTableColumns, readInputs } from "@/api/populations";
import type { PopulationDetail, Problem, TableColumn } from "@/api/types";
import { Energies } from "@/components/maker/Energies";
import { Links } from "@/components/maker/Links";
import { NumberField } from "@/components/maker/NumberField";
import { TableReader } from "@/components/maker/TableReader";
import { Comparison } from "@/components/population/Comparison";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import { Button } from "@/components/ui/button";
import { DropZone } from "@/components/ui/drop-zone";
import { Input } from "@/components/ui/input";
import { NumberInput } from "@/components/ui/number-input";
import { both, say, t } from "@/language";
import { cn } from "@/lib/utils";
import { describeError, toastError } from "@/utils/errors";
import { sizeOf } from "@/utils/population";
import { saveFile } from "@/utils/save-file";
import { isPopulationKeptForNextTab, loadPopulation, storePopulation } from "@/utils/storage";
import {
  amountsOf, columnsOf, emptyPopulation, HOUSEHOLDS, INCOME, type Inputs, inPasted, inputsOf, isComplete, lacking, madeFrom, nameOf, notShown, numberNamed, sent, tablesOf,
  withDescription, withNumber, withoutTable,
} from "@/utils/written-population";

export const GUIDE = "https://docs.reform-lab.eu/make-a-population/";

/** A policy can be simulated with one of these in place of an energy: a carbon tax, or an energy voucher. */
const USED = ["carbon_emissions", "tax_income"];

interface PopulationMakerProps {
  /** A population of the library to change, with its name, or null. */
  from: { id: string; name: string } | null;
  /** The names that the library has already. */
  names: string[];
  onBack: () => void;
  /** It is in the library. */
  onKept: (id: string) => void;
}

/** The population that was made last, and what it was made from. */
interface Made { inputs: Inputs; population: PopulationDetail }

export function PopulationMaker({ from, names, onBack, onKept }: PopulationMakerProps) {
  const [inputs, setInputs] = useState<Inputs | null>(loadPopulation);
  const [started, setStarted] = useState(inputs !== null && from === null);
  const [made, setMade] = useState<Made | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [busy, setBusy] = useState(false);
  const [columns, setColumns] = useState<TableColumn[]>([]);
  /** The table in the window: its file, null for a new one, undefined when it is closed. */
  const [table, setTable] = useState<string | null>();
  /** What there was before a table or an energy was removed, until something else changes. */
  const [before, setBefore] = useState<{ inputs: Inputs; part: "tables" | "energies" } | null>(null);
  const result = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let current = true;
    getTableColumns("household").then((list) => { if (current) setColumns(list); }).catch(() => {});
    return () => { current = false; };
  }, []);
  // Nothing to choose: the one to change is opened at once
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { if (from && loadPopulation() === null) void begin(() => openedAgain(from.id), true); }, []);
  useEffect(() => {
    // Each tab has its own. The next one opens the last that changed: the browser asks before it closes this one
    const ask = (event: Event) => { if (inputs && started && !isPopulationKeptForNextTab(inputs)) event.preventDefault(); };
    window.addEventListener("beforeunload", ask);
    return () => { window.removeEventListener("beforeunload", ask); };
  }, [inputs, started]);

  function change(next: Inputs) {
    const fewer = (count: (all: Inputs) => number) => inputs !== null && count(next) < count(inputs);
    const part = fewer(({ tables }) => Object.keys(tables).length) ? "tables" : fewer(({ description }) => amountsOf(description).length) ? "energies" : null;
    setBefore(inputs && part ? { inputs, part } : null);
    setInputs(next);
    setProblem(null);
    storePopulation(next);
  }
  /** Begin with what `get` gives. */
  async function begin(get: () => Promise<Inputs> | Inputs, thenMake: boolean) {
    setBusy(true);
    setProblem(null);
    try {
      const next = await get();
      change(next);
      setBefore(null);
      setMade(null);
      setStarted(true);
      if (thenMake) await make(next, false);
    } catch (error) {
      setProblem(describeError(error, both(() => t.maker.notOpened)));
    } finally {
      setBusy(false);
    }
  }
  async function make(next: Inputs, keep: boolean) {
    setBusy(true);
    setProblem(null);
    try {
      const population = await buildPopulation(sent(next), keep);
      setMade({ inputs: next, population });
      if (keep) {
        storePopulation(null); // the library has it now
        onKept(population.id);
      }
      result.current?.scrollIntoView?.({ block: "nearest" });
    } catch (error) {
      setProblem(describeError(error, both(() => t.maker.notMade)));
    } finally {
      setBusy(false);
    }
  }
  async function download(all: Inputs) {
    try {
      const ready = sent(all);
      saveFile((await getArchive(ready)).blob, `${ready.description.id}.zip`);
    } catch (error) {
      toastError(error, t.maker.notDownloaded);
    }
  }

  if (!started || inputs === null) {
    return (
      <Start from={from} draft={inputs} busy={busy} problem={problem} onBack={onBack} onGoOn={() => { setProblem(null); setStarted(true); }}
        onDownload={(all) => void download(all)} onBegin={(get, thenMake) => void begin(get, thenMake)} />
    );
  }

  const { description } = inputs;
  const name = (column: string) => nameOf(description, column, columns);
  const given = columnsOf(description);
  const isTaken = names.includes(say(description.title));
  const missing = [
    ...(say(description.title) === "" ? [t.maker.missing.name] : []),
    ...(given.includes(INCOME) || description.start.file ? [] : [t.maker.missing.income]),
    ...lacking(inputs).map((column) => t.maker.missing.table(name(column))),
    ...(columns.length === 0 || description.start.file || given.some((column) => USED.includes(column) || columns.some(({ name: one, energy }) => energy && one === column)) ? [] : [t.maker.missing.energy]),
    ...(isComplete(inputs) ? [] : [t.maker.missing.boxes]),
  ];
  const isOld = made !== null && madeFrom(made.inputs) !== madeFrom(inputs);
  const hasYear = (description.years[0] ?? 0) > 1000;
  const households = numberNamed(description, description.start.households ?? HOUSEHOLDS);
  const kept = notShown(description);
  const words = problem ? `${say(problem.what)} ${say(problem.why)}` : "";
  const refused = Object.keys(inputs.tables).find((file) => words.includes(file));
  // It counts the lines of the file, and the user knows those of the text pasted
  const lines = refused === undefined ? undefined : inputs.pasted?.[refused]?.lines;
  const refusal = problem && { ...problem, what: both(() => inPasted(say(problem.what), lines)), why: both(() => inPasted(say(problem.why), lines)) };
  const putBack = (part: "tables" | "energies") => (before?.part === part ? (
    <p role="status" className="flex flex-wrap items-center gap-2">
      {t.maker.removed[part]} <Button size="sm" variant="outline" onClick={() => { change(before.inputs); }}>{t.maker.putBack}</Button>
    </p>
  ) : null);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <Button size="sm" variant="ghost" onClick={onBack}><ArrowLeft className="h-3.5 w-3.5" /> {t.populations.all}</Button>
          <h1 className="text-lg font-semibold text-slate-900">{t.maker.title}</h1>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => void download(inputs)}><Download className="h-3.5 w-3.5" /> {t.maker.download}</Button>
          <Button size="sm" variant="outline" onClick={() => { setStarted(false); }}>{t.maker.other}</Button>
        </div>
      </div>

      <section aria-label={t.maker.result} ref={result} className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 text-xs text-slate-700">
        {made ? (
          <div className={cn("space-y-2", isOld && "opacity-60")}>
            <p className="text-sm font-medium text-slate-900">{sizeOf(made.population)}</p>
            <Comparison tables={made.population.tables} closeness={made.population.closeness} />
          </div>
        ) : null}
        {isOld ? <p className="font-medium text-amber-800">{t.maker.isOld}</p> : null}
        {refusal ? <ErrorAlert {...refusal} /> : null}
        {missing.length > 0 ? (
          <div>
            <p className="font-medium text-slate-900">{t.maker.stillMissing}</p>
            <ul className="list-disc pl-4">{missing.map((one) => <li key={one}>{one}</li>)}</ul>
          </div>
        ) : null}
        <div className="flex flex-wrap items-center gap-3">
          {made && !isOld ? (
            <Button disabled={busy || missing.length > 0 || isTaken} onClick={() => void make(inputs, true)}>{t.maker.keep}</Button>
          ) : (
            <Button disabled={busy || missing.length > 0} onClick={() => void make(inputs, false)}>{made ? t.maker.makeAgain : t.maker.make}</Button>
          )}
          <p role="status" className="text-slate-600">{busy ? t.maker.making : made && !isOld ? t.upload.shared : null}</p>
        </div>
      </section>

      <Part title={t.maker.parts.tables} text={t.maker.parts.tablesText}>
        <ul>
          {tablesOf(inputs).map(({ file, source, gives, by, aside, isSurvey }) => (
            <li key={file} className="flex items-start justify-between gap-2 border-t border-slate-100 py-2">
              <div className="min-w-0 space-y-0.5">
                <p className="text-slate-900">
                  {isSurvey ? t.maker.survey : gives.length === 0 ? t.maker.unused : t.maker.table.does(gives.map(name).join(t.maker.and), by.map(name).join(t.and), aside)}{" "}
                  <span className="font-mono text-slate-600">{file}</span>
                </p>
                <p className="break-words text-slate-600">{t.source}{t.colon}{source ? say(source.title) : "—"}</p>
                {refused === file && refusal ? <p role="alert" className="text-red-600">{say(refusal.why)}. {say(refusal.fix)}.</p> : null}
              </div>
              {isSurvey ? null : (
                <div className="flex shrink-0">
                  <Button size="sm" variant="ghost" aria-label={t.maker.changeTable(file)} onClick={() => { setTable(file); }}><Pencil className="h-3.5 w-3.5" /></Button>
                  <Button size="sm" variant="ghost" aria-label={t.maker.removeTable(file)} onClick={() => { change(withoutTable(inputs, file)); }}><Trash2 className="h-3.5 w-3.5 text-red-600" /></Button>
                </div>
              )}
            </li>
          ))}
        </ul>
        {putBack("tables")}
        <Button size="sm" variant="outline" onClick={() => { setTable(null); }}><Plus className="h-3.5 w-3.5" /> {t.maker.table.add}</Button>
      </Part>

      <Part title={t.maker.parts.households} text={t.maker.parts.householdsText}>
        <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_8rem_10rem]">
          <div className="space-y-1">
            <label htmlFor="maker-name" className="block font-medium text-slate-900">{t.maker.name}</label>
            <Input id="maker-name" aria-describedby="maker-name-taken" value={say(description.title)} aria-invalid={say(description.title) === "" || isTaken} placeholder={t.maker.nameExample} className={cn("h-7 text-xs", (say(description.title) === "" || isTaken) && "border-red-400")}
              onChange={(event) => { change(withDescription(inputs, { title: event.target.value })); }} />
            {isTaken ? <p id="maker-name-taken" className="text-red-600">{t.maker.nameTaken}</p> : null}
          </div>
          <label className="space-y-1 font-medium text-slate-900">
            {t.maker.year}
            <Input inputMode="numeric" aria-invalid={!hasYear} className={cn("h-7 text-xs font-normal", !hasYear && "border-red-400")} value={description.years[0] || ""}
              onChange={(event) => { change(withDescription(inputs, { years: [Number(event.target.value.replace(/\D/g, "").slice(0, 4))] })); }} />
          </label>
          <div className="space-y-1">
            <label htmlFor="maker-rows" className="block font-medium text-slate-900">{t.maker.rows}</label>
            <NumberInput id="maker-rows" value={description.start.rows} onChange={(rows = null) => { change(withDescription(inputs, { start: { ...description.start, rows } })); }} />
          </div>
        </div>
        <p className="text-slate-600">{t.maker.rowsText}</p>
        {households ? <NumberField number={households} onChange={(next) => { change(withNumber(inputs, households.name, next)); }} /> : null}
      </Part>

      <Part title={t.maker.parts.energies} text={t.maker.parts.energiesText}>
        <Energies inputs={inputs} columns={columns} onChange={change} onTable={() => { setTable(null); }} />
        {putBack("energies")}
      </Part>

      <Part title={t.maker.parts.links} text={t.maker.parts.linksText}>
        {made ? <Links inputs={inputs} pairs={made.population.pairs} columns={columns} onChange={change} /> : <p>{t.maker.linksLater}</p>}
      </Part>

      <p className="text-xs text-slate-600">
        {t.maker.leftOut}{" "}
        {kept.length > 0 ? <span className="font-medium">{t.maker.inThisFile(kept.join(", "))} </span> : null}
        <a href={GUIDE} target="_blank" rel="noreferrer" className="text-blue-700 underline">{t.maker.guide}</a>
      </p>

      {table === undefined ? null : (
        <TableReader inputs={inputs} columns={columns} file={table} onClose={() => { setTable(undefined); }} onKeep={(next) => { change(next); setTable(undefined); }} />
      )}
    </div>
  );
}

/** One of the library, under another name: it becomes one more. */
async function openedAgain(id: string): Promise<Inputs> {
  const inputs = inputsOf(await getPopulationInputs(id));
  return withDescription(inputs, { title: both(() => t.sets.modified(say(inputs.description.title))) });
}

const Part = ({ title, text, children }: { title: string; text: string; children: ReactNode }) => (
  <section aria-label={title} className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 text-xs text-slate-700">
    <div>
      <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
      <p className="text-slate-600">{text}</p>
    </div>
    {children}
  </section>
);

interface StartProps {
  from: PopulationMakerProps["from"];
  /** What the user was making in this browser. */
  draft: Inputs | null;
  busy: boolean;
  problem: Problem | null;
  onBack: () => void;
  onGoOn: () => void;
  onDownload: (inputs: Inputs) => void;
  onBegin: (get: () => Promise<Inputs> | Inputs, thenMake: boolean) => void;
}

/** Where to start from: an example, one's own tables, a file, or a population of the library. */
function Start({ from, draft, busy, problem, onBack, onGoOn, onDownload, onBegin }: StartProps) {
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <Button size="sm" variant="ghost" onClick={onBack}><ArrowLeft className="h-3.5 w-3.5" /> {t.populations.all}</Button>
        <h1 className="text-lg font-semibold text-slate-900">{t.maker.title}</h1>
      </div>
      <p className="max-w-3xl text-sm text-slate-700">{t.maker.intro}</p>
      {draft ? (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-blue-200 bg-blue-50 p-3 text-xs text-slate-800">
          <p className="min-w-60 flex-1">{t.maker.start.inProgress(say(draft.description.title) || t.maker.start.noName)}</p>
          <Button size="sm" onClick={onGoOn}>{t.maker.start.goOn}</Button>
          <Button size="sm" variant="outline" onClick={() => { onDownload(draft); }}>{t.maker.download}</Button>
        </div>
      ) : null}
      {problem ? <ErrorAlert {...problem} /> : null}
      <div className="grid gap-3 text-xs text-slate-700 md:grid-cols-3">
        {from ? (
          <Choice title={t.maker.start.change(from.name)} text={t.maker.start.changeText}>
            <Button disabled={busy} onClick={() => { onBegin(() => openedAgain(from.id), true); }}><Pencil className="h-3.5 w-3.5" /> {t.maker.start.changeButton}</Button>
          </Choice>
        ) : (
          <Choice title={t.maker.start.example} text={t.maker.start.exampleText}>
            <Button disabled={busy} onClick={() => { onBegin(async () => inputsOf(await getExampleInputs()), true); }}>{t.maker.start.exampleButton}</Button>
          </Choice>
        )}
        <Choice title={t.maker.start.tables} text={t.maker.start.tablesText}>
          <Button disabled={busy} variant="outline" onClick={() => { onBegin(emptyPopulation, false); }}><Table2 className="h-3.5 w-3.5" /> {t.maker.start.tablesButton}</Button>
        </Choice>
        <Choice title={t.maker.start.file} text={t.maker.start.fileText}>
          <DropZone label={t.maker.start.dropZone} field={t.maker.start.fileField} accept=".yaml,.yml,.csv,.zip,.json" multiple className="gap-1 p-3"
            onFiles={(files) => { if (files.length > 0) onBegin(async () => inputsOf(await readInputs(files)), false); }}>
            <FileUp className="mr-1 inline h-3.5 w-3.5" />{t.maker.start.drop}
          </DropZone>
        </Choice>
      </div>
      <p role="status" className="text-xs text-slate-600">{busy ? t.maker.making : null}</p>
    </div>
  );
}

const Choice = ({ title, text, children }: { title: string; text: string; children: ReactNode }) => (
  <section aria-label={title} className="flex flex-col justify-between gap-3 rounded-lg border border-slate-200 bg-white p-4">
    <div className="space-y-1">
      <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
      <p>{text}</p>
    </div>
    <div>{children}</div>
  </section>
);
