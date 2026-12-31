// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Which households: some values of some columns, of the population or of another decision, or some limits. */

import { Trash2 } from "lucide-react";

import { Choices } from "@/components/decisions/Choices";
import type { ConditionColumn } from "@/components/decisions/useConditionColumns";
import { NumberEditor, type Terms } from "@/components/rules/NumberEditor";
import { Checkbox } from "@/components/ui/checkbox";
import { Select } from "@/components/ui/select";
import { t } from "@/language";
import { COLUMN, NAMED, type RuleNumber } from "@/utils/rules";
import type { Condition } from "@/utils/written-decision";

interface ConditionsProps {
  condition: Condition | undefined;
  columns: ConditionColumn[];
  /** The columns that the decision fills: it says by itself who has not chosen yet. */
  own: string[];
  /** What it is for a reader, and what holds without any condition. */
  label: string;
  empty: string;
  /** What limits can be about, and made of. Without it, they are only shown. */
  terms?: Terms;
  onChange: (condition: Condition | undefined) => void;
}

/** What starts the key of a column in the list when the condition is on limits, not on some of its values. */
const LIMITS = "limits:";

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
  // A limit is on a column or on a number with a name: the condition only has the name
  const limited = (terms?.numbers ?? []).map(({ key, name }) => ({ key: key.replace(COLUMN, "").replace(NAMED, ""), name }));
  const free = (name: string) => !(name in condition) && !own.includes(name);
  const toAdd = [
    { key: "", name: `${t.editor.addCondition}…` },
    ...columns.filter(({ name }) => free(name)).map(({ name, title }) => ({ key: name, name: title, ...(terms ? { group: t.rules.someValues } : {}) })),
    ...limited.filter(({ key }) => free(key)).map(({ key, name }) => ({ key: LIMITS + key, name, group: t.rules.someLimits })),
  ];
  return (
    <div className="space-y-2">
      {shown.map((column) => {
        const known = columns.find(({ name }) => name === column);
        const accepted = Array.isArray(condition[column]) ? (condition[column] as unknown[]) : null;
        const title = known?.title ?? limited.find(({ key }) => key === column)?.name ?? column;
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
              )) : terms ? (
                <Limits label={title} limits={condition[column] as LimitsOf} terms={terms} onChange={(limits) => { change(column, limits); }} />
              ) : <code>{JSON.stringify(condition[column])}</code>}
            </div>
            {accepted?.length === 0 ? <p role="alert" className="text-red-600">{t.editor.tickOne}</p> : null}
          </fieldset>
        );
      })}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        {shown.length === 0 ? <span>{empty}</span> : null}
        {toAdd.length > 1 ? (
          <Choices label={`${t.editor.addCondition}${t.colon}${label}`} value="" choices={toAdd} onChange={(key) => {
            if (key.startsWith(LIMITS)) change(key.slice(LIMITS.length), { at_least: null });
            else change(key, []);
          }} />
        ) : null}
      </div>
    </div>
  );
}
