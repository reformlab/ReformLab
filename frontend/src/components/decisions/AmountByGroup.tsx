// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * A number that is the same for all households or not: one for each tenth of incomes, or for each value of a column. The
 * columns are those of `utils/columns.ts`: of the population chosen, or of a decision.
 */

import type { ReactNode } from "react";

import type { Numbers } from "@/api/types";
import { type Choice, Choices } from "@/components/decisions/Choices";
import { NumberInput } from "@/components/ui/number-input";
import { t } from "@/language";
import type { Column } from "@/utils/columns";
import { mapped, uncapital } from "@/utils/decisions";

/** How the numbers are given. A column names the last one. */
const [ALL, TENTHS, YEARS] = ["", "tenths", "year"];

interface AmountByGroupProps {
  label: string;
  value: Numbers;
  /** The column whose values have each their number. Empty for all, by tenth, and by year. */
  by: string;
  columns: Column[];
  /** What the numbers are, after them: a sign, or something to choose it. */
  unit: ReactNode;
  /** A sign that can be typed with the number. */
  sign?: "€" | "%";
  signed?: boolean;
  /** What it can be instead of a number typed here, such as a column that holds numbers. */
  more?: Choice[];
  onMore?: (key: string) => void;
  /** Whether the list of forms is only an arrow while the number is the same for all. */
  narrow?: boolean;
  onChange: (value: Numbers, by: string) => void;
}

const firstOf = (value: Numbers): number | null =>
  (value !== null && typeof value === "object" ? Object.values(value)[0] ?? null : value);

export function AmountByGroup({ label, value, by, columns, unit, sign, signed, more = [], onMore, narrow, onChange }: AmountByGroupProps) {
  const groups = value !== null && typeof value === "object" && !Array.isArray(value) ? Object.keys(value) : null;
  const form = Array.isArray(value) ? TENTHS : groups ? by || YEARS : ALL;
  const column = columns.find(({ name }) => name === form);
  const titleOf = (key: string) => column?.values.find((one) => String(one.value) === key)?.title ?? key;

  const forms = [
    { key: ALL, name: t.decisions.forAll },
    { key: TENTHS, name: t.decisions.byTenth },
    ...(form === YEARS ? [{ key: YEARS, name: t.decisions.byYear }] : groups && !column ? [{ key: form, name: t.decisions.byGroup(form) }] : []),
    ...columns.map(({ name, title }) => ({ key: name, name: t.decisions.byGroup(uncapital(title)) })),
  ];
  const changeForm = (next: string) => {
    const first = firstOf(value);
    if (more.some(({ key }) => key === next)) onMore?.(next);
    else if (next === ALL) onChange(first, "");
    else if (next === TENTHS) onChange(Array.from({ length: 10 }, () => first), "");
    else onChange(Object.fromEntries(columns.find(({ name }) => name === next)!.values.map((group) => [String(group.value), first])), next);
  };
  const input = (number: number | null, name: string, change: (next: number | null) => void) => (
    <NumberInput label={name} value={number} unit={sign} signed={signed} className="w-20" onChange={(next = null) => { change(next); }} />
  );
  const forWhom = (
    <Choices label={t.decisions.whoGets(label)} value={form} choices={[...forms, ...more]} narrow={narrow && form === ALL} onChange={changeForm}
      // The longest of the other choices would make it too wide to stay beside the number
      className={more.length > 0 ? "max-w-44" : undefined} />
  );

  if (value === null || typeof value === "number") {
    return (
      <div className="flex min-w-0 flex-wrap items-center gap-1">
        {input(value, label, (next) => { onChange(next, by); })}
        {unit}
        {forWhom}
      </div>
    );
  }
  return (
    <div className="min-w-0 space-y-1">
      <div className="grid grid-cols-[repeat(auto-fill,minmax(6rem,1fr))] gap-1">
        {Object.entries(value).map(([key, number], i) => {
          const group = Array.isArray(value) ? t.decisions.tenth(i + 1) : titleOf(key);
          return (
            <div key={key} className="flex flex-wrap items-end">
              <span className="basis-full text-slate-600">{group}</span>
              {input(number, t.decisions.valueFor(label, group), (next) => {
                onChange(mapped(value, (kept, other) => (other === key ? next : kept)), by);
              })}
            </div>
          );
        })}
      </div>
      <div className="flex flex-wrap items-center gap-1">{unit}{forWhom}</div>
    </div>
  );
}
