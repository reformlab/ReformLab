// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the screen of example families shows of the answer of the server: a table, a curve and a file. */

import type { Adult, Amounts, FamiliesAnswer, FamiliesForm, FamiliesRequest, Family } from "@/api/families";
import type { Parameter } from "@/api/types";
import type { ChartProps } from "@/components/charts/Chart";
import { COLORS, type Column, type Line, linesOf, type Parts } from "@/components/charts/table";
import { say, t } from "@/language";
import { formatCurrency, formatDate, formatNumber, formatPercent } from "./formatters";
import { isOutOfBounds, listText } from "./policies";

export const MOST_FAMILIES = 4;
export const DISPOSABLE = "disposable_income";
export const KEPT = "kept";
/** What the family pays. */
export const TAX = "income_tax";
const AFTER = "_after";

/** An answer with what it answers. */
export interface Answered {
  asked: FamiliesRequest;
  answer: FamiliesAnswer;
}

/** What the user asks, and the last answer. */
export interface Study extends FamiliesRequest {
  found: Answered | null;
}

export const newAdult = (wage = 0): Adult => ({ age: 40, wage, pension: 0, disabled: false });
/** A couple with two children and one minimum wage. */
export const newStudy = (minimumWage: number): Study => ({
  families: [{ adults: [newAdult(Math.round(minimumWage * 100) / 100), newAdult()], children: [4, 8], home: "tenant", rent: 700, zone: 2 }],
  changes: {}, vary: "wage", found: null,
});

export const askedIn = ({ families, changes, vary }: Study): FamiliesRequest => ({ families, changes, vary });
export const sameQuestion = (one: FamiliesRequest, other: FamiliesRequest): boolean => JSON.stringify(one) === JSON.stringify(other);

/** Whether every number can be read, and those of the law are inside their limits. The server says what is wrong in a family. */
export const isComplete = ({ families, changes }: FamiliesRequest, parameters: Parameter[]): boolean =>
  families.every(({ adults, children, rent }) =>
    children !== null && rent !== null && adults.every(({ age, wage, pension }) => age !== null && wage !== null && pension !== null))
  && parameters.every((parameter) => {
    const value = changes[parameter.name];
    return value === undefined || (value !== null && !isOutOfBounds(parameter, value));
  });

/** "4, 8 and 12" → [4, 8, 12]. Null when something else than whole numbers is written. */
export function agesIn(typed: string): number[] | null {
  const words = typed.split(/[\s,;]+|\b(?:and|et)\b/).filter(Boolean);
  return words.every((word) => /^\d{1,2}$/.test(word)) ? words.map(Number) : null;
}

/** "1 adult, 2 children of 4 and 8, tenant". */
export function familyText({ adults, children, home }: Family): string {
  return [
    t.families.adultsOf(listText(adults.map(({ age }) => age ?? "")), adults.length),
    children && children.length > 0 ? t.families.childrenOf(listText(children), children.length) : null,
    t.families.homes[home].toLowerCase(),
  ].filter(Boolean).join(", ");
}

/** The laws that the answer compares: the end of the names of their columns. */
const lawsOf = (amounts: Amounts): string[] => (`${DISPOSABLE}${AFTER}` in amounts ? ["", AFTER] : [""]);
export const isChanged = (amounts: Amounts): boolean => lawsOf(amounts).length > 1;

/** What a family receives, and what it pays with a minus sign: the lines then add up to the disposable income. */
export function amountOf(amounts: Amounts, name: string, family: number, after = false): number {
  const amount = amounts[after ? `${name}${AFTER}` : name][family] ?? 0;
  return name === TAX ? -amount : amount;
}

/** The lines that say something for one family at least. */
export const linesShown = (form: FamiliesForm, amounts: Amounts): string[] =>
  Object.keys(form.lines).filter((name) => lawsOf(amounts).some((law) => amounts[`${name}${law}`].some((amount) => amount !== 0)));

export const nameOf = (form: FamiliesForm, name: string): string =>
  (name === DISPOSABLE ? t.families.disposable : name === KEPT ? t.families.kept : say(form.lines[name].label));

/** What a curve can show: only the wage says what is left of one more euro. */
export const curvesOf = (form: FamiliesForm, curve: Amounts): string[] =>
  [DISPOSABLE, ...(KEPT in curve ? [KEPT] : []), ...linesShown(form, curve)];

/** The curve of one amount: a line for each family, or for each law beside one another when the law changes. */
export function curveOf(form: FamiliesForm, { asked, answer }: Answered, shown: string): ChartProps | null {
  const { curve } = answer;
  const { vary } = asked;
  if (!curve || !vary) return null;
  const laws = lawsOf(curve);
  const rows = linesOf(curve);
  const lines: Line[] = laws.flatMap((law) =>
    rows.map((row) => {
      const amount = row[`${shown}${law}`] as number | null;
      return { family: row.family, law: law ? "after" : "before", [vary]: row[vary], [shown]: shown === TAX && amount !== null ? -amount : amount };
    })).filter((line) => line[shown] !== null);

  const euros = (value: unknown) => formatCurrency(value as number);
  const x: Column = { key: vary, name: t.families.axis[vary], text: (value) => (vary === "children" ? formatNumber(value as number) : euros(value)) };
  const y: Column = { key: shown, name: nameOf(form, shown), text: shown === KEPT ? (value) => formatPercent(value as number) : euros };
  const families: Parts = {
    key: "family", name: t.families.one, text: (value) => t.families.family(value as number),
    values: asked.families.map((_, i) => ({ value: i + 1, name: t.families.family(i + 1), color: COLORS[i] })),
  };
  const law: Parts = {
    key: "law", name: t.families.law, text: (value) => (value === "after" ? t.families.after : t.families.before),
    values: [
      { value: "before", name: t.families.before, color: COLORS[1] },
      { value: "after", name: t.families.after, color: COLORS[0] },
    ],
  };
  const changed = laws.length > 1;
  const several = families.values.length > 1;
  return {
    title: t.families.question(nameOf(form, shown), vary),
    note: t.families.aboutCurve(vary, shown === KEPT),
    lines,
    drawing: { form: "points", joined: true, x, y, parts: changed ? law : several ? families : undefined },
    panels: changed && several ? families : undefined,
    source: `${say(form.limits[0])}. ${t.families.scale(formatDate(answer.month))}. ${answer.computed_by}`,
    file: `reformlab-${shown}-by-${vary}`,
  };
}

/** The table as a file: a line for each family and law, with what the family is, the change and the versions. */
export function fileOf(form: FamiliesForm, { asked, answer }: Answered): Record<string, unknown>[] {
  const { described } = answer;
  const changes = Object.entries(asked.changes).map(([name, value]) => `${name}=${value}`).join(" ");
  return asked.families.flatMap(({ adults, children, home, rent, zone }, rank) =>
    lawsOf(described).map((law) => ({
      family: rank + 1,
      ...Object.fromEntries([0, 1].flatMap((i) => (["age", "wage", "pension", "disabled"] as const).map((key) => [`adult_${i + 1}_${key}`, adults[i]?.[key]]))),
      children: children?.join(" "), home, rent, zone,
      law: law ? changes : "in force",
      ...Object.fromEntries([...Object.keys(form.lines), DISPOSABLE].map((name) => [`${name}_eur_per_month`, described[`${name}${law}`][rank]])),
      not_compared: law ? "all" : answer.not_compared[rank].lines.join(" "),
      scale: answer.month,
      computed_by: answer.computed_by,
    })));
}
