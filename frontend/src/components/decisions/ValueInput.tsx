// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** One value of a decision: the same number for all, one by tenth or one by group, in euros or in % of a price. */

import type { Amount, Decision, InvestmentParameter, Numbers } from "@/api/types";
import { NumberInput } from "@/components/ui/number-input";
import { Select } from "@/components/ui/select";
import { say, t } from "@/language";
import { signOf, wordOf } from "@/utils/decisions";

/** How the numbers are given. A column names the last one. */
const [ALL, TENTHS, YEARS] = ["", "tenths", "year"];

interface ValueInputProps {
  label: string;
  parameter: InvestmentParameter;
  amount: Required<Amount>;
  /** For its groups, and how they are said. */
  decision: Pick<Decision, "classes" | "words">;
  /** The price that it can be a share of. */
  price?: InvestmentParameter;
  /** Whether it can be below zero, such as what is earned each year. */
  signed?: boolean;
  onChange: (amount: Required<Amount>) => void;
}

/** The same groups, each with another number. */
const mapped = (value: Numbers, change: (number: number | null, key: string) => number | null): Numbers => {
  if (value === null || typeof value === "number") return change(value, "");
  if (Array.isArray(value)) return value.map((number, i) => change(number, String(i)));
  return Object.fromEntries(Object.entries(value).map(([key, number]) => [key, change(number, key)]));
};

const firstOf = (value: Numbers): number | null =>
  (value !== null && typeof value === "object" ? Object.values(value)[0] ?? null : value);

export function ValueInput({ label, parameter, amount, decision, price, signed, onChange }: ValueInputProps) {
  const { value, by, percent_of } = amount;
  const { classes, words } = decision;
  const groups = value !== null && typeof value === "object" && !Array.isArray(value) ? Object.keys(value) : null;
  const form = Array.isArray(value) ? TENTHS : groups ? by || YEARS : ALL;
  const sign = signOf(parameter, percent_of);

  const forms = [
    { key: ALL, name: t.decisions.forAll },
    { key: TENTHS, name: t.decisions.byTenth },
    ...[...new Set([...Object.keys(classes), ...(groups ? [form] : [])])].map((key) => ({ key, name: key === YEARS ? t.decisions.byYear : t.decisions.byGroup(wordOf(key, words)) })),
  ];
  const changeForm = (next: string) => {
    const first = firstOf(value);
    if (next === ALL) onChange({ ...amount, value: first });
    else if (next === TENTHS) onChange({ ...amount, value: Array.from({ length: 10 }, () => first) });
    else onChange({ ...amount, value: Object.fromEntries(classes[next].map((group) => [group, first])), by: next });
  };
  const input = (number: number | null, name: string, change: (next: number | null) => void) => (
    <NumberInput label={name} value={number} unit={sign ?? undefined} signed={signed} className="w-20" onChange={(next = null) => { change(next); }} />
  );

  const unit = price ? (
    <Select
      className="h-7 w-auto max-w-full px-1 text-xs"
      aria-label={t.decisions.unitOf(label)}
      value={percent_of ?? ""}
      // 1,000 euros are not 1,000 % of the price: the number has to be typed again
      onChange={(event) => { onChange({ ...amount, value: mapped(value, () => null), percent_of: event.target.value || null }); }}
    >
      <option value="">€</option>
      <option value={price.name}>{t.decisions.ofPrice}</option>
    </Select>
  ) : null;

  const forWhom = (
    <Select
      className="h-7 w-auto max-w-full px-1 text-xs"
      aria-label={t.decisions.whoGets(label)}
      value={form}
      onChange={(event) => { changeForm(event.target.value); }}
    >
      {forms.map(({ key, name }) => <option key={key} value={key}>{name}</option>)}
    </Select>
  );

  return (
    <div className="space-y-1">
      {value === null || typeof value === "number" ? (
        <div className="flex flex-wrap items-center gap-1">
          {input(value, label, (next) => { onChange({ ...amount, value: next }); })}
          {unit ?? <span className="text-slate-600">{sign ?? say(parameter.unit)}</span>}
          {forWhom}
        </div>
      ) : (
        <>
          <div className="grid grid-cols-[repeat(auto-fill,minmax(6rem,1fr))] gap-1">
            {Object.entries(value).map(([key, number], i) => {
              const group = Array.isArray(value) ? t.decisions.tenth(i + 1) : wordOf(key, words);
              return (
                <div key={key} className="flex flex-wrap items-end">
                  <span className="basis-full text-slate-600">{group}</span>
                  {input(number, t.decisions.valueFor(label, group), (next) => {
                    onChange({ ...amount, value: mapped(value, (kept, other) => (other === key ? next : kept)) });
                  })}
                </div>
              );
            })}
          </div>
          <div className="flex flex-wrap gap-1">{unit}{forWhom}</div>
        </>
      )}
    </div>
  );
}
