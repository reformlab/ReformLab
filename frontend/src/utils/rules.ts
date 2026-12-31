// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * The rules of a targeted aid or levy: who, and how much. `rules/reader.py` on the server describes the format, and
 * checks it. The form changes one piece at a time, and keeps what it does not show.
 */

import type { GroupColumnsResponse, Numbers, Policy } from "@/api/types";
import { say, t, type Written } from "@/language";
import { formatExact, formatRate, toPercent } from "@/utils/formatters";
import { labelOf } from "@/utils/population";
import { columnLabel } from "@/utils/results-kept";
import type { Condition, Ranged, WrittenValue } from "@/utils/written-decision";

export const TRANSFER = "transfer";
export const isTransfer = ({ policy_type }: Pick<Policy, "policy_type">): boolean => policy_type === TRANSFER;

/** Two columns that every population has for the rules: the tenth, and the year simulated. */
export const [TENTH, YEAR] = ["income_decile", "year"];

/** What starts the key of a column in a list, and of a number with a name. */
export const [COLUMN, NAMED] = ["column:", "named:"];

/** What is done to a number, in this order. */
export const OPS = ["times", "of", "plus", "minus", "at_least", "at_most"] as const;
export type Op = (typeof OPS)[number];
const SIGNS: Partial<Record<Op, string>> = { times: "×", of: "÷", plus: "+", minus: "−" };
const REPEATED: readonly Op[] = ["times", "plus", "minus"];

/** A number as it is, the name of one of the `values`, or something computed. Null: still to be typed. */
export type RuleNumber = number | null | string | (number | null)[] | Computed;
export interface Computed extends Partial<Record<Op, RuleNumber | RuleNumber[]>> {
  value?: Numbers | string;
  by?: string;
  column?: string;
}

/** A number with a name: what an amount, a share or a limit can start from. In "%", 8 is a share of 0.08. */
export type NamedNumber = Computed & Pick<WrittenValue, "name"> & { label?: Written; unit?: Written; source?: Written };

const NUMBER: readonly string[] = ["value", "by", "column", ...OPS];
/** The number behind a name, without what is said of it. */
export const numberIn = (entry: NamedNumber): Computed =>
  Object.fromEntries(Object.entries(entry).filter(([key]) => NUMBER.includes(key)));
export const withNumber = (entry: NamedNumber, number: RuleNumber): NamedNumber =>
  ({ ...Object.fromEntries(Object.entries(entry).filter(([key]) => !NUMBER.includes(key))), ...computed(number) }) as NamedNumber;

/** Groups of households made from conditions: the first one met counts, the last one takes all others. */
type Group = { name: string; who?: Condition };

export interface Rules extends Ranged {
  who?: Condition;
  amount?: RuleNumber;
  take_up?: RuleNumber;
  paid_by?: "state" | "households";
  values?: NamedNumber[];
  classes?: Record<string, Group[]>;
  replaces?: string | Record<string, unknown>;
  source?: string;
}
export const rulesOf = ({ parameters }: Pick<Policy, "parameters">): Rules => parameters as Rules;

export const isComputed = (number: unknown): number is Computed => number instanceof Object && !Array.isArray(number);
export const computed = (number: RuleNumber): Computed => (isComputed(number) ? number : { value: number });
/** The same without a calculation when there is none. */
const simplest = (number: Computed): RuleNumber =>
  (Object.keys(number).length === 1 && number.value !== undefined && !isComputed(number.value) ? number.value : number);

/** What is done to a number, one after the other. */
export interface Step { op: Op; operand: RuleNumber }
export const stepsOf = (number: Computed): Step[] => OPS.flatMap((op) => {
  const given = number[op];
  if (given === undefined) return [];
  return (Array.isArray(given) && REPEATED.includes(op) ? given as RuleNumber[] : [given as RuleNumber]).map((operand) => ({ op, operand }));
});

/** What can still be done to a number. */
export const possibleSteps = (number: Computed): Op[] => OPS.filter((op) => REPEATED.includes(op) || !(op in number));

/** A number that starts from something, then what is done to it. */
export function withSteps(start: Pick<Computed, "value" | "by" | "column">, steps: Step[]): RuleNumber {
  const done = OPS.flatMap((op) => {
    const operands = steps.filter((step) => step.op === op).map(({ operand }) => operand);
    if (operands.length === 0) return [];
    // A list alone would be read as several numbers, not as one by tenth
    const alone = operands.length === 1 && !(REPEATED.includes(op) && Array.isArray(operands[0]));
    return [[op, alone ? operands[0] : operands] as const];
  });
  const { value, by, column } = start;
  return simplest({ ...(column === undefined ? { value } : { column }), ...(isComputed(value) && by ? { by } : {}), ...Object.fromEntries(done) });
}

/** What each group of a column is called, for a number that has one value for each. */
export type Groups = Record<string, string[]>;

export const groupsOf = ({ classes = {} }: Rules, years: number[]): Groups =>
  ({ [YEAR]: years.map(String), ...Object.fromEntries(Object.entries(classes).map(([name, groups]) => [name, groups.map((group) => group.name)])) });

/** What is only said of a number with a name. */
const ABOUT = ["label", "unit", "source", "assumption", "percent_of"];

/** Whether a part of the rules still has a number to type, for one of the groups at least. */
function lacks(part: unknown, groups: Groups): boolean {
  if (part === null) return true;
  if (Array.isArray(part)) return part.some((one) => lacks(one, groups));
  if (!isComputed(part)) return false;
  const { value, by } = part;
  return (by !== undefined && isComputed(value) && (groups[by] ?? []).some((group) => !(group in value)))
    || Object.entries(part).some(([key, one]) => !ABOUT.includes(key) && lacks(one, groups));
}

const isEmpty = (condition: Condition = {}): boolean =>
  Object.values(condition).some((given) => given instanceof Object && Object.keys(given).length === 0);

/** Whether every number is there, for these years too, and every condition accepts someone: the server is asked only then. */
export function isWritten(rules: Rules, years: number[] = []): boolean {
  const { who, amount = null, take_up = 1, values = [], classes = {}, variants = [] } = rules;
  const conditions = [who, ...Object.values(classes).flatMap((groups) => groups.map((group) => group.who))];
  return !conditions.some(isEmpty)
    && !lacks([amount, take_up, values, conditions, variants.map(({ set }) => set)], groupsOf(rules, years));
}

/** The rules where a group has another name, or none when it is gone: its number and the conditions follow. */
export function withGroupCalled(rules: Rules, of: string, from: string, to: string | null): Rules {
  const change = (part: unknown): unknown => {
    if (Array.isArray(part)) return part.map(change);
    if (!(part instanceof Object)) return part;
    const inside = Object.fromEntries(Object.entries(part).map(([key, one]) => [
      key, key === of && Array.isArray(one) ? one.flatMap((group: unknown) => (group !== from ? [change(group)] : to ?? [])) : change(one),
    ])) as Computed;
    if (inside.by !== of || !isComputed(inside.value)) return inside;
    const groups = Object.entries(inside.value).flatMap(([group, number]) => (group !== from ? [[group, number]] : to === null ? [] : [[to, number]]));
    return { ...inside, value: Object.fromEntries(groups) as Numbers };
  };
  return change(rules) as Rules;
}

/** A name that nothing has yet. */
export function freeName(wanted: string, taken: string[]): string {
  let [name, number] = [wanted, 1];
  while (taken.includes(name)) name = `${wanted} ${++number}`;
  return name;
}

/** The rules once their amount, or their share of claims, has a name: it can then have a source and a range. */
export function withNamed(rules: Rules, field: "amount" | "take_up", label: string): Rules {
  const name = freeName(field, (rules.values ?? []).map((value) => value.name));
  const [number, unit] = [rules[field] ?? 1, field === "amount" ? "EUR" : "%"];
  const value = typeof number === "number" && field === "take_up" ? toPercent(number) : number;
  return { ...rules, [field]: name, values: [...(rules.values ?? []), withNumber({ name, label, unit }, value)] };
}

/** What the columns and their values are called, when the population says it. */
export type About = Pick<GroupColumnsResponse, "columns" | "numbers"> | null;

/** "300 − 0.1 × (income − 10,000), at most 300". */
export function numberText(number: RuleNumber, { values = [] }: Rules, about: About, write: (number: number) => string = formatExact): string {
  const written = computed(number);
  const text = (one: number | null) => (one === null ? "?" : write(one));
  const start = ({ value, column }: Computed): string => {
    if (column !== undefined) return columnText(column, about);
    if (typeof value === "string") return nameText(value, values);
    if (Array.isArray(value)) return t.investment.byTenth(value.map(text).join(" · "));
    if (value === null || typeof value !== "object") return text(value ?? null);
    return Object.entries(value).map(([group, one]) => `${valueText(group, written.by ?? "", about)}${t.colon}${isComputed(one) ? "…" : text(one as number | null)}`).join(" · ");
  };
  const steps = stepsOf(written);
  const [of, limits] = [steps.filter(({ op }) => op in SIGNS), steps.filter(({ op }) => !(op in SIGNS))];
  const formula = of.reduce((before, { op, operand }) => {
    const other = numberText(operand, { values }, about);
    return `${before} ${SIGNS[op]} ${stepsOf(computed(operand)).length > 0 ? `(${other})` : other}`;
  }, start(written));
  return [formula, ...limits.map(({ op, operand }) => `${t.rules.ops[op]} ${numberText(operand, { values }, about, write)}`)].join(", ");
}

const nameText = (name: string, values: NamedNumber[]): string => say(values.find((value) => value.name === name)?.label ?? name);
function columnText(name: string, about: About): string {
  if (name === TENTH || name === YEAR) return name === TENTH ? t.rules.tenth : t.rules.year;
  return columnLabel([...(about?.columns ?? []), ...(about?.numbers ?? [])].find((column) => column.name === name) ?? { name, meaning: null });
}
const valueText = (value: unknown, column: string, about: About): string =>
  labelOf(about?.columns.find(({ name }) => name === column)?.labels, value);

const oneOf = (values: string[]): string => [values.slice(0, -1).join(", "), ...values.slice(-1)].filter(Boolean).join(t.rules.or);

/** "Tenth: 1, 2 or 3; and Heating: gas", or nothing for all households. */
function whoText(rules: Rules, about: About): string {
  const { who = {}, values = [] } = rules;
  return Object.entries(who).map(([column, given]) => {
    const name = values.some((value) => value.name === column) ? nameText(column, values) : columnText(column, about);
    return Array.isArray(given) ? `${name}${t.colon}${oneOf(given.map((value) => valueText(value, column, about)))}`
      : `${name}${t.colon}${Object.entries(given as Condition).map(([limit, number]) => `${t.rules.limits[limit as keyof typeof t.rules.limits]} ${numberText(number as RuleNumber, rules, about)}`).join(", ")}`;
  }).join(t.rules.and);
}

/** "2 000 € (Dixième : au plus 5)": how much, and for whom. */
export const ruleText = (rule: Pick<Rules, "amount" | "who">, about: About): string =>
  [numberText(rule.amount ?? null, rule, about, formatRate), whoText(rule, about)].filter(Boolean).map((part, i) => (i === 0 ? part : `(${part})`)).join(" ");

/** Who, how much and how many of them, in one line each. */
export function rulesText(policy: Policy, about: About = null): string[] {
  const rules = rulesOf(policy);
  const { amount = null, take_up = 1 } = rules;
  return [
    `${t.rules.who}${t.colon}${whoText(rules, about) || t.rules.everybody}`,
    `${t.rules.howMuch[rules.paid_by ?? "state"]}${t.colon}${numberText(amount, rules, about, formatRate)}`,
    ...(take_up === 1 ? [] : [`${t.rules.takeUp[rules.paid_by ?? "state"]}${t.colon}${numberText(take_up, rules, about, (share) => t.percent(formatExact(toPercent(share))))}`]),
  ];
}
