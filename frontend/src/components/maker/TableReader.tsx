// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * The window where a user gives a published table: a file, or cells copied from a spreadsheet. The user says what each
 * column is, from a guess, and where the table comes from. One sentence says what the table will do.
 */

import { useMemo, useState } from "react";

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
import { columnLimits, inLines, isCrossed, numberOf, readCells } from "@/utils/read-table";
import {
  emptySource, guess, INCOME, type Inputs, isNumber, known, nameOf, type Role, summary, type TableRead, withTable, wordsOf, type WrittenSource,
} from "@/utils/written-population";

const LINES_SHOWN = 8;
const EQUAL_GROUPS = [3, 4, 5, 10, 20];
const TIMES = [1, 12, 1000] as const;
const OTHER = " other";

interface TableReaderProps {
  inputs: Inputs;
  columns: TableColumn[];
  /** The table to change, or null for a new one. */
  file: string | null;
  onKeep: (inputs: Inputs) => void;
  onClose: () => void;
}

const isFigure = (role: Role) => ["count", "share", "proportion"].includes(role) || role.startsWith("mean:");

export function TableReader({ inputs, columns, file, onKeep, onClose }: TableReaderProps) {
  const { description, tables } = inputs;
  const readers = description.steps.filter((step) => file !== null && [...(step.tables ?? []), ...(step.means ?? [])].includes(file));
  const [text, setText] = useState(file === null ? "" : tables[file] ?? "");
  const [asCrossed, setAsCrossed] = useState<boolean | null>(null);
  const [crossName, setCrossName] = useState("");
  const [chosen, setChosen] = useState<Record<number, Role>>({});
  const [times, setTimes] = useState(1);
  const [aside, setAside] = useState(readers.length > 0 && readers.every((step) => "check" in step));
  const [source, setSource] = useState<WrittenSource>(() => (
    description.sources.find((one) => file !== null && one.tables?.includes(file)) ?? description.sources.at(-1) ?? emptySource([])
  ));

  const { cells: read, leftOut } = useMemo(() => readCells(text), [text]);
  const crossed = asCrossed ?? isCrossed(read);
  const cells = useMemo(() => (crossed ? inLines(read, crossName || t.maker.table.cases, t.maker.table.figures) : read), [crossed, read, crossName]);
  const guessed = useMemo(() => (cells.length > 1 ? guess(cells, inputs, columns, file ?? undefined) : []), [cells, inputs, columns, file]);
  const roles = guessed.map((role, i) => chosen[i] ?? role);
  const table: TableRead = { ...(file === null ? {} : { file }), cells, roles, source, aside, times };
  const does = roles.length > 0 ? summary(table, inputs, columns) : null;
  const figures = roles.findIndex(isFigure);
  const wrong = figures < 0 ? undefined : cells.slice(1).find((row) => numberOf(row[figures]) === null);
  const ready = does !== null && wrong === undefined && say(source.title) !== "" && source.url !== "";

  function change(next: string) {
    setText(next);
    setChosen({});
    setAsCrossed(null);
  }
  function choose(place: number, role: Role) {
    // One column holds the figures: the one before is not read any more
    const others = isFigure(role) ? Object.fromEntries(roles.flatMap((other, i) => (i !== place && isFigure(other) ? [[i, "skip" as Role]] : []))) : {};
    setChosen({ ...chosen, ...others, [place]: role });
  }
  const about = (change: Partial<WrittenSource>) => { setSource({ ...source, ...change }); };

  return (
    <Dialog form title={file === null ? t.maker.table.add : t.maker.table.change(file)} onClose={onClose} className="max-w-4xl">
      <div className="space-y-4 text-xs text-slate-700">
        <div className="grid gap-3 sm:grid-cols-[14rem_minmax(0,1fr)]">
          <DropZone label={t.maker.table.dropZone} field={t.maker.table.file} accept=".csv,.tsv,.txt" className="gap-1 p-4" onFiles={([dropped]) => { void dropped?.text().then(change); }}>
            {t.maker.table.drop}
          </DropZone>
          <label className="block space-y-1 font-medium">
            {t.maker.table.paste}
            <textarea data-first rows={6} wrap="off" value={text} spellCheck={false} placeholder={t.maker.table.placeholder}
              className="block w-full rounded-md border border-slate-300 bg-white p-2 font-mono text-xs font-normal outline-none focus:border-blue-500"
              onChange={(event) => { change(event.target.value); }} />
          </label>
        </div>

        {cells.length > 1 ? (
          <>
            <section aria-label={t.maker.table.columns} className="space-y-2">
              <h3 className="text-sm font-semibold text-slate-900">{t.maker.table.columns}</h3>
              {(read[0]?.length ?? 0) > 2 ? (
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <label className="flex items-center gap-1.5">
                    <Checkbox checked={crossed} onChange={(event) => { setAsCrossed(event.target.checked); setChosen({}); }} /> {t.maker.table.crossed}
                  </label>
                  {crossed ? (
                    <label className="flex items-center gap-1.5">
                      {t.maker.table.whatCases}
                      <Input className="h-7 w-48 text-xs" value={crossName} placeholder={t.maker.table.casesExample} onChange={(event) => { setCrossName(event.target.value); }} />
                    </label>
                  ) : null}
                </div>
              ) : null}
              <div className="overflow-x-auto">
                <table className="tabular-nums">
                  <thead>
                    <tr className="align-top">
                      {cells[0].map((heading, i) => (
                        <th key={i} className="space-y-1 pb-1 pr-3 text-left font-medium text-slate-900">
                          <span className="block">{heading || "—"}</span>
                          <RoleSelect heading={heading} cells={cells.slice(1).map((row) => row[i] ?? "")} role={roles[i]} inputs={inputs} columns={columns} onChange={(role) => { choose(i, role); }} />
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {cells.slice(1, LINES_SHOWN + 1).map((row, line) => (
                      <tr key={line} className="border-t border-slate-100">
                        {cells[0].map((_, i) => {
                          const number = i === figures ? numberOf(row[i]) : null;
                          return <td key={i} className={cn("py-0.5 pr-3", roles[i] === "skip" && "text-slate-400 line-through")}>{number === null ? row[i] : formatExact(number)}</td>;
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="text-slate-600">
                {t.maker.table.lines(cells.length - 1)}{leftOut > 0 ? ` ${t.maker.table.leftOut(leftOut)}` : null}
              </p>
              {roles.some((role) => /^(limits|from|to):/.test(role)) ? (
                <label className="flex flex-wrap items-center gap-1.5">
                  {t.maker.table.amountsIn}
                  <Select className="h-7 w-auto max-w-full text-xs" value={times} onChange={(event) => { setTimes(Number(event.target.value)); }}>
                    {TIMES.map((one) => <option key={one} value={one}>{t.maker.table.times[one]}</option>)}
                  </Select>
                </label>
              ) : null}
              <p role="status" className={does && !wrong ? "font-medium text-slate-900" : "text-red-600"}>
                {wrong ? t.maker.table.notANumber(wrong.filter(Boolean).join(", ")) : does ? t.maker.table.does(does.gives, does.by.join(t.and), aside) : t.maker.table.noFigures}
              </p>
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
                      <Input className={cn("h-7 text-xs", missing && "border-red-400")} aria-invalid={missing} value={value} onChange={(event) => { about({ [name]: event.target.value }); }} />
                    </label>
                  );
                })}
              </div>
            </section>
          </>
        ) : text.trim() ? <p role="alert" className="text-red-600">{t.maker.table.notATable}</p> : null}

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
