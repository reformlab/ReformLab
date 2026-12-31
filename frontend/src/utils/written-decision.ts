// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * A decision that a user writes: the JSON of the server, changed one piece at a time. What the form does not show stays
 * as it is in the copy or in the file. The server alone says whether it can be used.
 */

import type { Decision, Numbers, WrittenDecision } from "@/api/types";
import { say, t, type Written } from "@/language";

/** A number of the decision, with its source. The options name it. */
export interface WrittenValue {
  name: string;
  role: string;
  label: Written;
  unit: Written;
  value: Numbers;
  by?: string;
  percent_of?: string | null;
  source: Written;
  assumption?: Written;
}

export type Field = "share" | "price" | "aid" | "bill";
export const FIELDS: readonly Field[] = ["share", "price", "aid", "bill"];

export interface WrittenOption extends Partial<Record<Field, unknown>> {
  id: string;
  name: Written;
  sets?: Record<string, string>;
  /** Who can take it, when it is not all those who choose. */
  only_if?: Condition;
}

/** Another value for some numbers: what gives the range. */
interface Variant {
  name: string;
  label: Written;
  source: Written;
  set: Record<string, Numbers>;
}

/** Whose values are accepted in each column. Another condition than a list is only kept. */
export type Condition = Record<string, unknown>;

export interface Draft extends WrittenDecision {
  who?: Condition;
  /** What the decision fills, and holds at first. */
  start?: Record<string, unknown>;
  /** Absent when there are several markets. */
  options?: WrittenOption[];
  values: WrittenValue[];
  variants?: Variant[];
}

const EUR = { en: "EUR", fr: "euros" };
const PERCENT = { en: "%", fr: "%" };

/** What the form starts from: a decision of the user to change, one to copy, or null for a new one. */
export type Start = { own: Draft } | { copy: Decision } | null;

/** What the form holds. The browser remembers it until the user keeps the decision, or starts again. */
export interface Form {
  /** What a new decision was started from. */
  from: string;
  /** The decision before the user typed anything, and as it is now. */
  opened: Draft;
  draft: Draft;
  /** Whether the user typed it before the window was closed. */
  found?: true;
}

/** Tells one form from another. Two scenarios can each have a `my_decision`: what it was before the changes counts. */
export const formKey = (start: Start): string => JSON.stringify(start && ("own" in start ? start.own : { copy: start.copy.id }));

/** An id that none of these decisions has. */
export function freeId(wanted: string, others: Pick<WrittenDecision, "id">[]): string {
  const taken = new Set(others.map(({ id }) => id));
  let [id, number] = [wanted, 1];
  while (taken.has(id)) id = `${wanted}_${++number}`;
  return id;
}

/** The same decision under another id. The column that `emptyDecision` calls after it follows. */
export const withId = (draft: Draft, id: string): Draft =>
  ({ ...(JSON.parse(JSON.stringify(draft).replaceAll(`"${draft.id}_taken"`, `"${id}_taken"`)) as Draft), id });

/** The value of a new option. */
function valueOf(option: WrittenOption, field: Field): WrittenValue {
  return {
    name: `${option.id}_${field}`,
    role: field === "share" ? "chosen" : "cost",
    label: labelOf(field, option),
    unit: field === "share" ? PERCENT : EUR,
    value: field === "aid" ? 0 : null,
    source: field === "aid" ? t.editor.noSource : "",
  };
}

const labelOf = (field: Field, option: WrittenOption): string =>
  t.editor.ofOption(t.editor.labels[field], say(option.name));

const HOW_MUCH_MORE = "more_sales";

/** Something that households buy once: nothing, or one option, whose numbers the user gives. */
export function emptyDecision(id: string): Draft {
  const column = `${id}_taken`;
  const start: Draft = {
    id,
    name: t.editor.newName,
    who: { [column]: ["none"] },
    start: { [column]: "none" },
    options: [{ id: "none", name: t.editor.nothing }],
    sales_if_10_percent_cheaper: HOW_MUCH_MORE,
    values: [{ name: HOW_MUCH_MORE, role: "reaction", label: t.editor.moreSales, unit: PERCENT, value: null, source: "" }],
  };
  return withOption(start);
}

/** What the server reads: a decision that started empty also says how to call the column that it fills. */
export function sent(draft: Draft): Draft {
  const column = `${draft.id}_taken`;
  if (!(column in (draft.start ?? {}))) return draft;
  const options = Object.fromEntries((draft.options ?? []).map(({ id, name }) => [id, name]));
  return { ...draft, words: { [column]: draft.name, ...options, none: { en: "not yet", fr: "pas encore" } } };
}

/** A copy of a decision that is known, to be changed. */
export const copyOf = ({ written }: Pick<Decision, "written">, id: string): Draft => {
  const name = written.name;
  const copied = typeof name === "string" ? t.editor.copyOf(name) : { en: `${name.en} (copy)`, fr: `${name.fr} (copie)` };
  return { ...(structuredClone(written) as Draft), id, name: copied };
};

/** The decision with one option more, which has a share, a price and an aid. */
export function withOption(draft: Draft): Draft {
  const options = draft.options ?? [];
  const ids = new Set(options.map(({ id }) => id));
  let number = options.length;
  while (ids.has(`option_${number}`)) number++;
  const [column] = ownColumns(draft);
  const option: WrittenOption = { id: `option_${number}`, name: t.editor.newOption(number), ...(column ? { sets: { [column]: `option_${number}` } } : {}) };
  return (["share", "price", "aid"] as const).reduce<Draft>(
    (made, field) => withField(made, options.length, field), { ...draft, options: [...options, option] },
  );
}

/** The columns that the decision fills with what is chosen, not with energy. */
export const ownColumns = ({ start = {} }: Pick<Draft, "start">): string[] => Object.keys(start).filter((column) => typeof start[column] === "string");

/** The decision with one cost more for an option. A bill also needs the years that count, and an interest rate. */
export function withField(draft: Draft, i: number, field: Field): Draft {
  const options = draft.options ?? [];
  const value = valueOf(options[i], field);
  const bills = field === "bill" && !("years" in draft) ? {
    more: { years: "years", interest: "interest" },
    values: [
      { name: "years", role: "reaction", label: t.editor.yearsCounted, unit: { en: "years", fr: "années" }, value: null, source: "" },
      { name: "interest", role: "reaction", label: t.editor.interest, unit: { en: "% a year", fr: "% par an" }, value: null, source: "" },
    ],
  } : { more: {}, values: [] };
  return {
    ...draft,
    ...bills.more,
    options: options.map((option, other) => (other === i ? { ...option, [field]: value.name } : option)),
    values: [...draft.values, value, ...bills.values],
  };
}

export function withoutOption(draft: Draft, i: number): Draft {
  const gone = draft.options?.[i];
  const options = draft.options?.filter((_, other) => other !== i);
  // Its values, unless something else in the decision reads them
  const read = JSON.stringify({ ...draft, options, values: draft.values.map(({ percent_of }) => percent_of), variants: [] });
  const own = FIELDS.flatMap((field) => behind(gone?.[field]) ?? []).filter((name) => !read.includes(`"${name}"`));
  return {
    ...draft, options,
    values: draft.values.filter(({ name }) => !own.includes(name)),
    ...(draft.variants ? { variants: draft.variants.filter(({ set }) => !Object.keys(set).some((name) => own.includes(name))) } : {}),
  };
}

export const withNamedOption = (draft: Draft, i: number, name: string): Draft => ({
  ...draft,
  options: draft.options?.map((option, other) => (other === i ? { ...option, name } : option)),
  // The labels that this form wrote follow
  values: draft.values.map((value) => {
    const option = draft.options![i];
    const field = FIELDS.find((one) => value.name === `${option.id}_${one}` && value.label === labelOf(one, option));
    return field ? { ...value, label: labelOf(field, { ...option, name }) } : value;
  }),
});

/** The name of the value that a number of an option starts from. */
export function behind(number: unknown): string | null {
  const name = number instanceof Object && "value" in number ? number.value : number;
  return typeof name === "string" ? name : null;
}

export const withValue = (draft: Draft, name: string, change: Partial<WrittenValue>): Draft =>
  ({ ...draft, values: draft.values.map((value) => (value.name === name ? { ...value, ...change } : value)) });

export type End = "low" | "high";

/** The variant that only changes this value, below or above. */
function variantOf({ values, variants = [] }: Draft, name: string, end: End): Variant | undefined {
  const central = values.find((value) => value.name === name)?.value;
  return variants.find((variant) => {
    const other = variant.set[name];
    if (Object.keys(variant.set).length !== 1 || other === undefined) return false;
    if (variant.name === `${name}_${end}`) return true;
    return typeof other === "number" && typeof central === "number" && (end === "low" ? other < central : other > central);
  });
}

/** The lowest or the highest number of the range. Undefined when there is none. */
export const rangeEnd = (draft: Draft, name: string, end: End): number | null | undefined =>
  variantOf(draft, name, end)?.set[name] as number | null | undefined;

export function withRangeEnd(draft: Draft, name: string, end: End, number: number | null | undefined): Draft {
  const variants = draft.variants ?? [];
  const known = variantOf(draft, name, end);
  const value = draft.values.find((one) => one.name === name)!;
  const label = (end === "low" ? t.editor.lowerValue : t.editor.higherValue)(say(value.label));
  const made = { ...(known ?? { name: `${name}_${end}`, label, source: value.source || t.editor.noSource }), set: { [name]: number ?? null } };
  const others = variants.filter((variant) => variant !== known);
  return { ...draft, variants: number === undefined ? others : known ? variants.map((variant) => (variant === known ? made : variant)) : [...others, made] };
}

/** Whether every number can be read and has a source, and every condition accepts someone: the server is asked only then. */
export const isComplete = ({ who, options = [], values, variants = [] }: Draft): boolean =>
  ![who, ...options.map(({ only_if }) => only_if)].some((condition) => Object.values(condition ?? {}).some((accepted) => Array.isArray(accepted) && accepted.length === 0))
  && values.every(({ source }) => say(source) !== "")
  && ![...values.map(({ value }) => value), ...variants.flatMap(({ set }) => Object.values(set))]
    .some((value) => value === null || (value instanceof Object && Object.values(value).includes(null)));

/**
 * Whether two decisions are the same purchase, as a copy and its original: they give the same thing, and who has not
 * chosen in one has not chosen in the other. With both, the same households would choose twice.
 */
export function samePurchase(one: WrittenDecision, other: WrittenDecision): boolean {
  const [given, givenByOther] = [one, other].map((written) => {
    const { options = [], ways = [] } = written as Draft & { ways?: { options: WrittenOption[] }[] };
    return [...options, ...ways.flatMap((way) => way.options)].flatMap(({ sets = {} }) => Object.keys(sets));
  });
  return given.filter((column) => givenByOther.includes(column)).some((column) => {
    const [who, whoOther] = [one, other].map((written) => (written as Draft).who?.[column]);
    return !Array.isArray(who) || !Array.isArray(whoOther) || who.some((value) => whoOther.includes(value));
  });
}

/**
 * What households decide before this decision, from the first to the last: the decisions that fill the columns it reads,
 * and what comes before these. A copy fills the same column as its original: the first of `all` counts. `after` stops a
 * circle: the server refuses it.
 */
export function takenBefore(written: WrittenDecision, all: WrittenDecision[], after: string[] = []): string[] {
  const { who, options } = written as Draft;
  const read = new Set([who, ...(options ?? []).map(({ only_if }) => only_if)].flatMap((condition) => Object.keys(condition ?? {})));
  const later = [...after, written.id];
  const own = ownColumns(written as Draft);
  return [...new Set([...read].filter((column) => !own.includes(column)).flatMap((column) => {
    const filling = all.find((other) => !later.includes(other.id) && ownColumns(other as Draft).includes(column));
    return filling ? [...takenBefore(filling, all, later), filling.id] : [];
  }))];
}

/** What a file holds, or null when it is no object in JSON: the server says what is wrong with the rest. */
export function readFile(text: string): WrittenDecision | null {
  try {
    const found: unknown = JSON.parse(text);
    return found instanceof Object && !Array.isArray(found) ? found as WrittenDecision : null;
  } catch {
    return null;
  }
}
