// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Which households: some values of some columns, of the population or of another decision. */

import { Trash2 } from "lucide-react";

import type { ConditionColumn } from "@/components/decisions/useConditionColumns";
import { Checkbox } from "@/components/ui/checkbox";
import { Select } from "@/components/ui/select";
import { t } from "@/language";
import type { Condition } from "@/utils/written-decision";

interface ConditionsProps {
  condition: Condition | undefined;
  columns: ConditionColumn[];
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
  return (
    <div className="space-y-2">
      {shown.map((column) => {
        const known = columns.find(({ name }) => name === column);
        const accepted = Array.isArray(condition[column]) ? (condition[column] as unknown[]) : null;
        const title = known?.title ?? column;
        const values = known?.values ?? accepted?.map((value) => ({ value, title: String(value) })) ?? [];
        return (
          <fieldset key={column} className="min-w-0 rounded border border-slate-200 px-3 pb-2">
            <legend className="flex items-center gap-1 px-1 font-medium">
              {title}
              <button type="button" aria-label={t.editor.removeCondition(title)} onClick={() => { change(column, null); }}><Trash2 className="h-3 w-3 text-red-600" /></button>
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
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        {shown.length === 0 ? <span>{empty}</span> : null}
        {columns.length > 0 ? (
          <Select aria-label={`${t.editor.addCondition}${t.colon}${label}`} className="h-7 w-auto max-w-full text-xs" value="" onChange={(event) => { change(event.target.value, []); }}>
            <option value="">{t.editor.addCondition}…</option>
            {columns.filter(({ name }) => !(name in condition) && !own.includes(name)).map(({ name, title }) => <option key={name} value={name}>{title}</option>)}
          </Select>
        ) : null}
      </div>
    </div>
  );
}
