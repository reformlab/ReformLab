// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * A number of the rules of a policy: typed, for all or for each group, or taken from a column of the population; then
 * what is done to it, such as "multiplied by" another number. That one is written the same way.
 */

import { Trash2 } from "lucide-react";

import type { Labels, Numbers } from "@/api/types";
import { type Choice, Choices } from "@/components/decisions/Choices";
import { ValueInput } from "@/components/decisions/ValueInput";
import { t, type Text } from "@/language";
import { mapped } from "@/utils/decisions";
import { fromPercent, toPercent } from "@/utils/formatters";
import { COLUMN, computed, isComputed, NAMED, type Op, possibleSteps, type RuleNumber, stepsOf, withSteps } from "@/utils/rules";

/** What the rules can name. */
export interface Terms {
  /** The columns that hold numbers, then the numbers with a name. */
  numbers: Choice[];
  /** The columns that can have one number for each value, and what they are called. */
  groups: Record<string, { name: Text; values: string[]; labels?: Labels }>;
}

interface NumberEditorProps {
  label: string;
  number: RuleNumber;
  terms: Terms;
  /** The sign after a number that nothing multiplies. A "share" is typed in %, and kept from 0 to 1. */
  unit?: "€" | "%" | "share";
  /** Whether what it can be instead of a number typed for all is behind an arrow. */
  narrow?: boolean;
  onChange: (number: RuleNumber) => void;
}

const UNITS = { "€": { en: "EUR", fr: "EUR" }, "%": { en: "%", fr: "%" }, share: { en: "%", fr: "%" }, none: { en: "", fr: "" } };
const A_NUMBER = "";
/** What starts the key of something to do to the number, in the same list. */
const DO = "do:";

export function NumberEditor({ label, number, terms, unit, narrow, onChange }: NumberEditorProps) {
  const written = computed(number);
  const { value = null, by = "", column } = written;
  const steps = stepsOf(written);
  const start = { value: written.value, by: written.by, column };
  const name = column !== undefined ? COLUMN + column : typeof value === "string" ? NAMED + value : null;
  const sign = steps.some(({ op }) => op === "times" || op === "of") ? undefined : unit;
  const change = (read: (typed: number) => number, numbers: Numbers) => (sign === "share" ? mapped(numbers, (one) => (one === null ? null : read(one))) : numbers);
  const choose = (key: string) => {
    if (key.startsWith(DO)) onChange(withSteps(start, [...steps, { op: key.slice(DO.length) as Op, operand: null }]));
    else onChange(withSteps(key.startsWith(COLUMN) ? { column: key.slice(COLUMN.length) } : { value: key === A_NUMBER ? null : key.slice(NAMED.length) }, steps));
  };
  // A name that the lists do not have stays: the server says what is wrong
  const unknown = name === null || terms.numbers.some(({ key }) => key === name) ? [] : [{ key: name, name: name.slice(name.indexOf(":") + 1) }];
  const more = [...possibleSteps(written).map((op) => ({ key: DO + op, name: `${t.rules.ops[op]}…`, group: t.rules.calculate })), ...unknown, ...terms.numbers];

  /** One number for each group that the column has now. */
  function shown(): Numbers {
    if (!isComputed(value) || !by) return value as Numbers;
    const numbers = value as Record<string, number | null>;
    return Object.fromEntries([...new Set([...(terms.groups[by]?.values ?? []), ...Object.keys(numbers)])].map((group) => [group, numbers[group] ?? null]));
  }
  const inFile = isComputed(value) && Object.values(value).some(isComputed);

  return (
    <div className="min-w-0 space-y-1">
      {inFile ? <p className="text-slate-600">{t.rules.asInFile} <code className="break-all">{JSON.stringify(value)}</code></p>
        : name !== null ? (
          <Choices label={t.decisions.whoGets(label)} value={name} choices={[{ key: A_NUMBER, name: t.rules.aNumber }, ...more]} onChange={choose} />
        ) : (
          <ValueInput
            label={label}
            parameter={{ unit: UNITS[sign ?? "none"] }}
            amount={{ value: change(toPercent, shown()), by, percent_of: null }}
            decision={{
              classes: Object.fromEntries(Object.entries(terms.groups).map(([name, { values }]) => [name, values])),
              words: { ...Object.fromEntries(Object.entries(terms.groups).map(([name, group]) => [name, group.name])), ...terms.groups[by]?.labels },
            }}
            more={more}
            onMore={choose}
            narrow={narrow}
            onChange={(amount) => { onChange(withSteps({ value: change(fromPercent, amount.value), by: amount.by }, steps)); }}
          />
        )}
      {steps.map(({ op, operand }, i) => {
        const said = `${label}, ${t.rules.ops[op]}`;
        return (
          <div key={i} className="flex items-start gap-1.5 border-l-2 border-slate-200 pl-2">
            <span className="shrink-0 pt-1.5 text-slate-600">{t.rules.ops[op]}</span>
            <NumberEditor label={said} number={operand} terms={terms} unit={op === "times" || op === "of" ? undefined : unit} narrow
              onChange={(next) => { onChange(withSteps(start, steps.map((step, other) => (other === i ? { op, operand: next } : step)))); }} />
            <button type="button" className="shrink-0 pt-2" aria-label={t.rules.removeStep(said)} onClick={() => { onChange(withSteps(start, steps.filter((_, other) => other !== i))); }}>
              <Trash2 className="h-3 w-3 text-red-600" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
