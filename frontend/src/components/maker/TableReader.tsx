// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * The window where a user gives a published table: a file, or cells copied from a page or a spreadsheet. The page
 * proposes what to read and what each column is, says each line that it leaves out, and the user corrects it.
 */

import { type ClipboardEvent, useMemo, useState } from "react";

import type { TableColumn } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog } from "@/components/ui/dialog";
import { DropZone } from "@/components/ui/drop-zone";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { say, t } from "@/language";
import { cn } from "@/lib/utils";
import { formatExact } from "@/utils/formatters";
import { textOfTable } from "@/utils/pasted-html";
import { columnLimits, numberOf, textOfFile } from "@/utils/read-table";
import { newReading, propose, type Reading, type TableProposed } from "@/utils/table-reading";
import {
  emptySource, INCOME, type Inputs, isFigure, isNumber, known, nameOf, type Role, summary, type TableRead, withTable, wordsOf, type WrittenSource,
} from "@/utils/written-population";

const LINES_SHOWN = 200;
const EQUAL_GROUPS = [3, 4, 5, 10, 20];
const TIMES = [1, 12, 1000] as const;
const COUNTED = [1, 1000, 1_000_000] as const;
const OTHER = " other";

interface TableReaderProps {
  inputs: Inputs;
  columns: TableColumn[];
  /** The table to change, or null for a new one. */
  file: string | null;
  onKeep: (inputs: Inputs) => void;
  onClose: () => void;
}

export function TableReader({ inputs, columns, file, onKeep, onClose }: TableReaderProps) {
  const { description, tables, pasted = {} } = inputs;
  const readers = description.steps.filter((step) => file !== null && [...(step.tables ?? []), ...(step.means ?? [])].includes(file));
  const [reading, setReading] = useState<Reading>(() => (file === null ? newReading("") : pasted[file]?.reading ?? newReading(tables[file] ?? "")));
  const [notRead, setNotRead] = useState(false);
  const [aside, setAside] = useState(readers.length > 0 && readers.every((step) => "check" in step));
  const [source, setSource] = useState<WrittenSource>(() => (
    description.sources.find((one) => file !== null && one.tables?.includes(file)) ?? description.sources.at(-1) ?? emptySource([])
  ));

  const proposed = useMemo(() => propose(reading, inputs, columns, file ?? undefined), [reading, inputs, columns, file]);
  const { cells, lines, roles, toName, parts, versions, year, about, crossed, canCross, oneCase, canBeOneCase, figure, times, counted, noHeadings, lacksName } = proposed;
  const table: TableRead = { ...(file === null ? {} : { file }), cells, roles, source, aside, times, counted, year: about, pasted: { reading, lines } };
  const does = roles.length > 0 ? summary(table, inputs, columns) : null;
  const figures = roles.findIndex(isFigure);
  const wrong = figures < 0 ? undefined : cells.slice(1).find((row) => numberOf(row[figures]) === null);
  const ready = does !== null && wrong === undefined && !noHeadings && !lacksName && say(source.title) !== "" && source.url !== "";

  const change = (next: Partial<Reading>) => { setReading({ ...reading, ...next }); };
  const changeText = (text: string) => { setNotRead(false); setReading(newReading(text)); };
  // Other columns are read: what was said of them does not hold any more
  const readAgain = (next: Partial<Reading>) => { change({ roles: {}, names: {}, oneCase: undefined, figure: undefined, ...next }); };
  function choose(place: number, role: Role) {
    // One column holds the figures: the one before is not read any more
    const others = isFigure(role) ? Object.fromEntries(roles.flatMap((other, i) => (i !== place && isFigure(other) ? [[i, "skip" as Role]] : []))) : {};
    change({ roles: { ...reading.roles, ...others, [place]: role } });
  }
  function describe(change: Partial<WrittenSource>) {
    // The other tables of this source keep it as it is
    const isShared = source.tables?.some((name) => name !== file) ?? false;
    setSource({ ...source, ...(isShared ? { id: emptySource(description.sources).id, tables: [] } : {}), ...change });
  }
  /** A page and a spreadsheet give their table twice: as text, and with its merged cells. */
  function paste(event: ClipboardEvent<HTMLTextAreaElement>) {
    const text = textOfTable(event.clipboardData.getData("text/html"));
    if (text === null) return;
    event.preventDefault();
    const { value, selectionStart, selectionEnd } = event.currentTarget;
    changeText(value.slice(0, selectionStart) + text + value.slice(selectionEnd));
  }
  async function open(dropped: File | undefined) {
    if (!dropped) return;
    const text = textOfFile(await dropped.arrayBuffer());
    changeText(text ?? "");
    setNotRead(text === null);
  }

  return (
    <Dialog form title={file === null ? t.maker.table.add : t.maker.table.change(file)} onClose={onClose} className="max-w-4xl">
      <div className="space-y-4 text-xs text-slate-700">
        <div className="grid gap-3 sm:grid-cols-[14rem_minmax(0,1fr)]">
          <DropZone label={t.maker.table.dropZone} field={t.maker.table.file} accept=".csv,.tsv,.txt" className="gap-1 p-4" onFiles={([dropped]) => void open(dropped)}>
            {t.maker.table.drop}
          </DropZone>
          <label className="block space-y-1 font-medium">
            {t.maker.table.paste}
            <textarea data-first rows={6} wrap="off" value={reading.text} spellCheck={false} placeholder={t.maker.table.placeholder} onPaste={paste}
              className="block w-full rounded-md border border-slate-300 bg-white p-2 font-mono text-xs font-normal outline-none focus:border-blue-500"
              onChange={(event) => { changeText(event.target.value); }} />
          </label>
        </div>

        {notRead ? <p role="alert" className="text-red-600">{t.maker.table.notText}</p> : null}
        {reading.text.trim() && (cells.length < 2 || cells[0].length < 2 || noHeadings) ? (
          <p role="alert" className="text-red-600">{noHeadings ? t.maker.table.noHeadings : cells[0].length < 2 ? t.maker.table.notATable : t.maker.table.nothingPublished}</p>
        ) : null}
        {cells[0].length > 1 && !noHeadings ? (
          <>
            <section aria-label={t.maker.table.columns} className="space-y-2">
              <h3 className="text-sm font-semibold text-slate-900">{t.maker.table.columns}</h3>
              {parts.length > 0 ? <p className="text-slate-600">{t.maker.table.otherParts}</p> : null}
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                {parts.length > 0 ? (
                  <label className="flex items-center gap-1.5">
                    {t.maker.table.part}
                    <Select className="h-7 w-auto max-w-full text-xs" value={reading.part ?? 0} onChange={(event) => { readAgain({ part: Number(event.target.value) }); }}>
                      {parts.map(({ words }, i) => <option key={i} value={i}>{words}</option>)}
                    </Select>
                  </label>
                ) : null}
                {versions.years.length > 1 ? (
                  <label className="flex items-center gap-1.5">
                    {t.maker.table.year}
                    <Select className="h-7 w-auto text-xs" value={year} onChange={(event) => { readAgain({ year: event.target.value }); }}>
                      {versions.years.map((one) => <option key={one} value={one}>{one}</option>)}
                    </Select>
                  </label>
                ) : null}
                {versions.both ? (
                  <label className="flex items-center gap-1.5">
                    {t.maker.table.reads}
                    <Select className="h-7 w-auto text-xs" value={String(reading.percent ?? false)} onChange={(event) => { readAgain({ percent: event.target.value === "true" }); }}>
                      <option value="false">{t.maker.table.numbers}</option>
                      <option value="true">{t.maker.table.percents}</option>
                    </Select>
                  </label>
                ) : null}
                {canCross ? (
                  <label className="flex items-center gap-1.5">
                    <Checkbox checked={crossed} onChange={(event) => { readAgain({ crossed: event.target.checked }); }} /> {t.maker.table.crossed}
                  </label>
                ) : null}
                {canBeOneCase ? (
                  <label className="flex items-center gap-1.5">
                    <Checkbox checked={oneCase} onChange={(event) => { readAgain({ oneCase: event.target.checked, figure }); }} /> {t.maker.table.oneCase}
                  </label>
                ) : null}
              </div>
              {cells.length > 1 ? (
                <div className="max-h-72 overflow-auto">
                  <table className="tabular-nums">
                    <thead>
                      <tr className="align-top">
                        <th className="pb-1 pr-3 text-left font-medium">{t.maker.table.read}</th>
                        {cells[0].map((heading, i) => (
                          <th key={i} className="space-y-1 pb-1 pr-3 text-left font-medium text-slate-900">
                            {toName.includes(i) ? (
                              <Input aria-label={t.maker.table.nameOf(i + 1)} aria-invalid={heading === ""} placeholder={oneCase ? t.maker.table.nameCase : t.maker.table.nameIt} value={reading.names[i] ?? ""}
                                className={cn("h-7 w-56 text-xs", heading === "" && roles[i] !== "skip" && "border-red-400")}
                                onChange={(event) => { change({ names: { ...reading.names, [i]: event.target.value } }); }} />
                            ) : <span className="block">{heading}</span>}
                            <RoleSelect heading={heading || t.maker.table.column(i + 1)} cells={cells.slice(1).map((row) => row[i] ?? "")} role={roles[i]} inputs={inputs} columns={columns} onChange={(role) => { choose(i, role); }} />
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {cells.slice(1, LINES_SHOWN + 1).map((row, i) => (
                        <tr key={i} className="border-t border-slate-100">
                          <td>
                            {lines[i] === lines[i - 1] ? null : (
                              <Checkbox checked aria-label={t.maker.table.readLine(row[0])} onChange={() => { change({ lines: { ...reading.lines, [lines[i]]: false } }); }} />
                            )}
                          </td>
                          {cells[0].map((_, place) => {
                            const number = place === figures ? numberOf(row[place]) : null;
                            return <td key={place} className={cn("py-0.5 pr-3", roles[place] === "skip" && "text-slate-400 line-through")}>{number === null ? row[place] : formatExact(number)}</td>;
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : null}
              <p className="text-slate-600">{t.maker.table.lines(cells.length - 1)}{cells.length - 1 > LINES_SHOWN ? ` ${t.maker.table.firstOnes(LINES_SHOWN)}` : null}</p>
              <LeftOut proposed={proposed} onRead={(line) => { change({ lines: { ...reading.lines, [line]: true } }); }} />
              {roles.some((role) => /^(limits|from|to):/.test(role)) ? (
                <label className="flex flex-wrap items-center gap-1.5">
                  {t.maker.table.amountsIn}
                  <Select className="h-7 w-auto max-w-full text-xs" value={times} onChange={(event) => { change({ times: Number(event.target.value) }); }}>
                    {TIMES.map((one) => <option key={one} value={one}>{t.maker.table.times[one]}</option>)}
                  </Select>
                </label>
              ) : null}
              {roles[figures] === "count" ? (
                <label className="flex flex-wrap items-center gap-1.5">
                  {t.maker.table.countedIn}
                  <Select className="h-7 w-auto max-w-full text-xs" value={counted} onChange={(event) => { change({ counted: Number(event.target.value) }); }}>
                    {COUNTED.map((one) => <option key={one} value={one}>{t.maker.table.counted[one]}</option>)}
                  </Select>
                </label>
              ) : null}
              <Doubts proposed={proposed} />
              {cells.length > 1 ? (
                <p role="status" className={does && !wrong && !lacksName ? "font-medium text-slate-900" : "text-red-600"}>
                  {lacksName ? t.maker.table.lacksName : wrong ? t.maker.table.notANumber(wrong.filter(Boolean).join(", ")) : does ? t.maker.table.does(does.gives, does.by.join(t.and), aside) : t.maker.table.noFigures}
                </p>
              ) : null}
              <label className="flex items-center gap-1.5">
                <Checkbox checked={aside} onChange={(event) => { setAside(event.target.checked); }} /> {t.maker.table.aside}
              </label>
            </section>

            <section aria-label={t.source} className="space-y-2">
              <h3 className="text-sm font-semibold text-slate-900">{t.source}</h3>
              {description.sources.length > 0 ? (
                <Select aria-label={t.maker.table.chooseSource} className="h-7 text-xs" value={description.sources.some(({ id }) => id === source.id) ? source.id : OTHER}
                  onChange={(event) => { setSource(description.sources.find(({ id }) => id === event.target.value) ?? emptySource(description.sources)); }}>
                  {description.sources.map(({ id, title }) => <option key={id} value={id}>{say(title) || id}</option>)}
                  <option value={OTHER}>{t.maker.table.otherSource}</option>
                </Select>
              ) : null}
              <div className="grid gap-2 sm:grid-cols-2">
                {([["title", t.maker.table.sourceTitle], ["url", t.maker.table.sourceAddress], ["published", t.maker.table.sourceDate], ["licence", t.maker.table.sourceLicence]] as const).map(([name, label]) => {
                  const value = say((source[name] ?? "") as string);
                  const missing = ["title", "url"].includes(name) && value === "";
                  return (
                    <label key={name} className="space-y-1">
                      {label}
                      <Input className={cn("h-7 text-xs", missing && "border-red-400")} aria-invalid={missing} value={value} onChange={(event) => { describe({ [name]: event.target.value }); }} />
                    </label>
                  );
                })}
              </div>
            </section>
          </>
        ) : null}

        <div className="flex justify-end gap-2 border-t border-slate-200 pt-3">
          <Button variant="outline" size="sm" onClick={onClose}>{t.maker.cancel}</Button>
          <Button size="sm" disabled={!ready} onClick={() => {
            const made = withTable(inputs, table, columns);
            if (made) onKeep(made.inputs);
          }}>
            {file === null ? t.maker.table.keep : t.maker.table.keepChange}
          </Button>
        </div>
      </div>
    </Dialog>
  );
}

/** The lines that are not read, each with its reason. The user can take one back. */
function LeftOut({ proposed: { sorted: { leftOut } }, onRead }: { proposed: TableProposed; onRead: (line: number) => void }) {
  if (leftOut.length === 0) return null;
  return (
    <fieldset className="min-w-0">
      <legend>{t.maker.table.leftOut(leftOut.length)}</legend>
      <ul className="max-h-40 overflow-auto">
        {leftOut.map(({ line, words, why }) => (
          <li key={line}>
            <label className="flex items-start gap-1.5">
              <Checkbox className="mt-0.5" checked={false} aria-label={t.maker.table.readLine(words)} onChange={() => { onRead(line); }} />
              <span><span className="text-slate-900">{words}</span>{t.colon}{t.maker.table.why[why]}</span>
            </label>
          </li>
        ))}
      </ul>
    </fieldset>
  );
}

/** What makes a population wrong without any refusal: the user alone knows whether it is so. */
function Doubts({ proposed: { sorted: { wrongTotal, wrongWhole }, notWhole, otherTotal, otherWords, empty, loose } }: { proposed: TableProposed }) {
  const doubts = [
    ...(wrongTotal ? [t.maker.table.wrongTotal(wrongTotal.words, formatExact(wrongTotal.said), formatExact(wrongTotal.sum))] : []),
    ...(wrongWhole === null ? [] : [t.maker.table.wrongWhole(formatExact(wrongWhole))]),
    ...(notWhole ? [t.maker.table.notWhole] : []),
    ...(otherTotal ? [t.maker.table.otherTotal(formatExact(otherTotal.counted), formatExact(otherTotal.households))] : []),
    ...otherWords.map(({ column, words }) => t.maker.table.otherWords(column, words.join(", "))),
    ...(empty.length > 0 ? [t.maker.table.empty(empty.map(({ words }) => words).join(", "))] : []),
    ...(loose.length > 0 ? [t.maker.table.loose(loose.join(", "))] : []),
  ];
  return doubts.length === 0 ? null : (
    <ul aria-label={t.maker.table.doubts} className="list-disc space-y-1 rounded border border-amber-200 bg-amber-50 py-2 pl-6 pr-2 text-amber-900">
      {doubts.map((one) => <li key={one}>{one}</li>)}
    </ul>
  );
}

/** What a column is, among what its cells allow. The words between brackets are those of the file, that a refusal uses. */
function RoleSelect({ heading, cells, role, inputs, columns, onChange }: {
  heading: string; cells: string[]; role: Role; inputs: Inputs; columns: TableColumn[]; onChange: (role: Role) => void;
}) {
  const { description } = inputs;
  const words = [...new Set(cells)];
  const name = (column: string) => nameOf(description, column, columns);
  const given = [...new Set(known(inputs))];
  const isAmount = (column: string) => column !== INCOME && isNumber(inputs, column) && wordsOf(inputs, column).length === 0 && !columns.some((one) => one.name === column);
  const amounts = [INCOME, ...given.filter(isAmount)];
  const numbers = words.some((word) => numberOf(word) !== null);
  const options: { title: string; roles: [Role, string][] }[] = [
    {
      title: t.maker.roles.characteristic,
      roles: [["new", t.maker.roles.new(heading)], ...given.filter((column) => wordsOf(inputs, column).length > 0).map((column): [Role, string] => [`is:${column}`, name(column)])],
    },
    {
      title: t.maker.roles.amount,
      roles: [
        ...(columnLimits(words) ? [...amounts.map((column): [Role, string] => [`limits:${column}`, t.maker.roles.limits(name(column))]), ["limits:", t.maker.roles.newLimits(heading)] as [Role, string]] : []),
        ...(EQUAL_GROUPS.includes(words.length) ? [[`groups:${INCOME}`, t.maker.roles.groups(name(INCOME))] as [Role, string]] : []),
        ...(numbers ? amounts.flatMap((column): [Role, string][] => [[`from:${column}`, t.maker.roles.from(name(column))], [`to:${column}`, t.maker.roles.to(name(column))]]) : []),
      ],
    },
    {
      title: t.maker.table.figures,
      roles: numbers ? [
        ["count", t.maker.roles.count], ["share", t.maker.roles.share], ["proportion", t.maker.roles.proportion],
        ...columns.filter(({ energy }) => energy).map((column): [Role, string] => [`mean:${column.name}`, t.maker.roles.mean(`${say(column.label)}, ${say(column.unit ?? "")}`)]),
        ["mean:", t.maker.roles.newMean(heading)],
      ] : [],
    },
  ];
  // A role that the file has already, such as the mean of an amount of the user
  const listed = options.some(({ roles }) => roles.some(([one]) => one === role)) || role === "skip";
  return (
    <Select aria-label={t.maker.roles.what(heading)} className="h-7 w-56 px-1 text-xs font-normal" value={role} onChange={(event) => { onChange(event.target.value as Role); }}>
      {listed ? null : <option value={role}>{role.startsWith("mean:") ? t.maker.roles.mean(name(role.slice(5))) : role}</option>}
      {options.filter(({ roles }) => roles.length > 0).map(({ title, roles }) => (
        <optgroup key={title} label={title}>{roles.map(([one, label]) => <option key={one} value={one}>{label}</option>)}</optgroup>
      ))}
      <option value="skip">{t.maker.roles.skip}</option>
    </Select>
  );
}
