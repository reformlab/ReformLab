// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Which households: some values of some columns, of the population or of another decision, or some limits. */

import { Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { NumberEditor, type Terms } from "@/components/rules/NumberEditor";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Select } from "@/components/ui/select";
import { t } from "@/language";
import type { Column } from "@/utils/columns";
import { COLUMN, NAMED, type RuleNumber } from "@/utils/rules";
import type { Condition } from "@/utils/written-decision";

interface ConditionsProps {
  condition: Condition | undefined;
  columns: Column[];
  /** The columns that the decision fills: it says by itself who has not chosen yet. */
  own: string[];
  /** What it is for a reader, and what holds without any condition. */
  label: string;
  empty: string;
  /** What limits can be about, and made of. Without it, they are only shown. */
  terms?: Terms;
  onChange: (condition: Condition | undefined) => void;
}

type Limit = keyof typeof t.rules.limits;
type LimitsOf = Partial<Record<Limit, RuleNumber>>;

/** A lowest limit, a highest one, or one of each: with the limit itself, or without. */
function Limits({ label, limits, terms, onChange }: { label: string; limits: LimitsOf; terms: Terms; onChange: (limits: LimitsOf) => void }) {
  const ends: [Limit, Limit][] = [["at_least", "above"], ["at_most", "below"]];
  return (
    <>
      {ends.map((both, i) => {
        const limit = both.find((one) => one in limits);
        const others = Object.fromEntries(Object.entries(limits).filter(([one]) => one !== limit)) as LimitsOf;
        return (
          <div key={i} className="flex flex-wrap items-start gap-1">
            <Select aria-label={`${label}${t.colon}${t.rules.ends[i]}`} className="h-7 w-auto px-1 text-xs" value={limit ?? ""} onChange={(event) => {
              const next = event.target.value as Limit | "";
              onChange(next === "" ? others : { ...others, [next]: limit ? limits[limit] : null });
            }}>
              <option value="">{t.rules.noLimit[i]}</option>
              {both.map((one) => <option key={one} value={one}>{t.rules.limits[one]}</option>)}
            </Select>
            {limit ? <NumberEditor label={`${label}, ${t.rules.limits[limit]}`} number={limits[limit]!} terms={terms} narrow onChange={(number) => { onChange({ ...others, [limit]: number }); }} /> : null}
          </div>
        );
      })}
      {Object.keys(limits).length === 0 ? <p role="alert" className="text-red-600">{t.rules.oneLimit}</p> : null}
    </>
  );
}

export function Conditions({ condition = {}, columns, own, label, empty, terms, onChange }: ConditionsProps) {
  const shown = Object.keys(condition).filter((column) => !own.includes(column));
  const change = (column: string, given: unknown) => {
    const next = given === null ? Object.entries(condition).filter(([name]) => name !== column) : Object.entries({ ...condition, [column]: given });
    onChange(next.length > 0 ? Object.fromEntries(next) : undefined);
  };
  // The focus goes to the first value of the condition added, then back to the list when it is removed
  const [added, setAdded] = useState<{ column: string } | null>(null);
  const all = useRef<HTMLDivElement>(null);
  const more = useRef<HTMLDetailsElement>(null);
  useEffect(() => { if (added) all.current?.querySelector<HTMLElement>("fieldset:last-of-type :is(input, select)")?.focus(); }, [added]);
  const add = (column: string, given: unknown) => {
    if (more.current) more.current.open = false;
    change(column, given);
    setAdded({ column });
  };
  // A limit is on a column or on a number with a name: the condition only has the name
  const limited = (terms?.numbers ?? []).map(({ key, name }) => ({ name: key.replace(COLUMN, "").replace(NAMED, ""), title: name }));
  const free = ({ name }: { name: string }) => !(name in condition) && !own.includes(name);
  const addable = [
    { title: t.rules.someValues, columns: columns.filter(free), given: [] },
    { title: t.rules.someLimits, columns: limited.filter(free), given: { at_least: null } },
  ].filter((kind) => kind.columns.length > 0);
  return (
    <div ref={all} className="space-y-2">
      {shown.map((column) => {
        const known = columns.find(({ name }) => name === column);
        const accepted = Array.isArray(condition[column]) ? (condition[column] as unknown[]) : null;
        const title = known?.title ?? limited.find(({ name }) => name === column)?.title ?? column;
        const values = known?.values ?? accepted?.map((value) => ({ value, title: String(value) })) ?? [];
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
              )) : terms ? (
                <Limits label={title} limits={condition[column] as LimitsOf} terms={terms} onChange={(limits) => { change(column, limits); }} />
              ) : <code>{JSON.stringify(condition[column])}</code>}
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
          {addable.map((kind) => (
            <div key={kind.title} role={terms && "group"} aria-label={terms && kind.title} className="mt-1 flex flex-wrap items-center gap-1">
              {terms ? <span className="basis-full text-slate-600">{kind.title}</span> : null}
              {kind.columns.map(({ name, title }) => (
                <Button key={name} size="sm" variant="outline" className="h-auto min-h-7 whitespace-normal text-left" onClick={() => { add(name, kind.given); }}>{title}</Button>
              ))}
            </div>
          ))}
        </details>
      ) : null}
    </div>
  );
}
