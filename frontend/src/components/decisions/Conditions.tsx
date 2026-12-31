// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Which households: some values of some columns, of the population or of another decision. */

import { Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { t } from "@/language";
import type { Column } from "@/utils/columns";
import { type Condition, isTaken } from "@/utils/written-decision";

interface ConditionsProps {
  condition: Condition | undefined;
  columns: Column[];
  /** The columns that the decision fills: it says by itself who has not chosen yet. */
  own: string[];
  /** What it is for a reader, and what holds without any condition. */
  label: string;
  empty: string;
  onChange: (condition: Condition | undefined) => void;
}

export function Conditions({ condition = {}, columns, own, label, empty, onChange }: ConditionsProps) {
  const shown = Object.keys(condition).filter((column) => !own.includes(column));
  const change = (column: string, values: unknown[] | null) => {
    const next = values === null ? Object.entries(condition).filter(([name]) => name !== column) : Object.entries({ ...condition, [column]: values });
    onChange(next.length > 0 ? Object.fromEntries(next) : undefined);
  };
  // The focus goes to the first value of the condition added, then back to the list when it is removed
  const [added, setAdded] = useState<{ column: string } | null>(null);
  const all = useRef<HTMLDivElement>(null);
  const more = useRef<HTMLDetailsElement>(null);
  useEffect(() => { if (added) all.current?.querySelector<HTMLElement>("fieldset:last-of-type input")?.focus(); }, [added]);
  const add = (column: string) => {
    if (more.current) more.current.open = false;
    change(column, []);
    setAdded({ column });
  };
  const addable = columns.filter(({ name }) => !(name in condition) && !own.includes(name));
  return (
    <div ref={all} className="space-y-2">
      {shown.map((column) => {
        const known = columns.find(({ name }) => name === column);
        const accepted = Array.isArray(condition[column]) ? (condition[column] as unknown[]) : null;
        const gone = !known && isTaken(column); // the decision before this one was deleted, with its words
        const title = gone ? t.editor.followsNothing : known?.title ?? column;
        const values = gone ? [] : known?.values ?? accepted?.map((value) => ({ value, title: String(value) })) ?? [];
        return (
          <fieldset key={column} className="min-w-0 rounded border border-slate-200 px-3 pb-2">
            <legend className="flex items-center gap-1 px-1 font-medium">
              {title}
              <button type="button" aria-label={t.editor.removeCondition(title)} onClick={() => { more.current?.querySelector("summary")?.focus(); change(column, null); }}><Trash2 className="h-3 w-3 text-red-600" /></button>
            </legend>
            <div className="flex flex-wrap gap-x-4 gap-y-1">
              {accepted ? values.map(({ value, title: said }) => (
                <label key={String(value)} className="flex items-center gap-1.5">
                  <Checkbox checked={accepted.includes(value)} onChange={(event) => {
                    change(column, event.target.checked ? [...accepted, value] : accepted.filter((other) => other !== value));
                  }} /> {said}
                </label>
              )) : <code>{JSON.stringify(condition[column])}</code>}
            </div>
            {accepted?.length === 0 ? <p role="alert" className="text-red-600">{t.editor.tickOne}</p> : null}
          </fieldset>
        );
      })}
      {shown.length === 0 ? <p>{empty}</p> : null}
      {/* Not a list to choose in: with the arrows of the keyboard, each step would add a condition */}
      {addable.length > 0 ? (
        <details ref={more}>
          <summary aria-label={`${t.editor.addCondition}${t.colon}${label}`} className="w-fit cursor-pointer text-blue-700">{t.editor.addCondition}</summary>
          <div className="mt-1 flex flex-wrap gap-1">
            {addable.map(({ name, title }) => <Button key={name} size="sm" variant="outline" className="h-auto min-h-7 whitespace-normal text-left" onClick={() => { add(name); }}>{title}</Button>)}
          </div>
        </details>
      ) : null}
    </div>
  );
}
