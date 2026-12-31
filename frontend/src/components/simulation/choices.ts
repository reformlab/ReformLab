// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the policies change in what households choose: the figures in words, and what to draw. */

import type { AboutRun, AidOfYear, ChoicesResponse } from "@/api/types";
import type { ChartProps } from "@/components/charts/Chart";
import { type Column, type Line, linesOf, type Parts, partsOf, type Value } from "@/components/charts/table";
import { rangeText, signedCount } from "@/components/simulation/effects";
import { columnOf, TENTH, YEAR } from "@/components/simulation/views";
import { say, t } from "@/language";
import { formatCurrency, formatPercent, formatTotal } from "@/utils/formatters";

/** One figure of a run, for one decision and one year. */
export interface AidFigure {
  label: string;
  value: string;
  about: string | null;
}

/** What each more purchase costs, or what each one less saves. The range has no end when nobody more buys in a part of it. */
function each({ cost_per_more: cost, more_so_far: more, paid_by }: AidOfYear, first: number, taxed: boolean): AidFigure[] {
  if (paid_by === "buyers" || !cost || !more || cost[0] === null || more[0] === 0) return [];
  const [, low, high] = cost;
  const range = low === null ? null : high === null ? t.choices.noEnd(formatCurrency(low)) : rangeText([low, high], formatCurrency);
  return [{
    label: (more[0] > 0 ? t.choices.perMore : t.choices.perLess)[paid_by],
    value: formatCurrency(cost[0]),
    about: [t.choices.since(first), taxed && paid_by === "state" ? t.choices.lessTax : null, range].filter(Boolean).join("\n"),
  }];
}

/** What the policies change in the aid for a decision: what it costs, what it brings, and what goes to those who would have done the same. */
export function figuresOf(rows: AidOfYear[], year: number): AidFigure[] {
  const first = Math.min(...rows.map((row) => row.year));
  const ofYear = rows.filter((row) => row.year === year);
  const paid = ofYear.filter(({ cost, windfall, withdrawn, cost_per_more: changed }) => changed !== undefined || [cost, windfall, withdrawn].some(([result]) => result !== 0));
  const about = ([, low, high]: [number, number, number], format: (value: number) => string) => rangeText([low, high], format);
  // The options whose aid changes are not those whose tax does. The payers of an aid share theirs
  const aided = ofYear.find(({ paid_by, more_so_far }) => paid_by !== "buyers" && more_so_far !== undefined);
  const taxed = ofYear.find(({ paid_by, more_so_far }) => paid_by === "buyers" && more_so_far !== undefined);
  return [
    ...paid.map(({ paid_by, cost }): AidFigure => ({
      label: t.choices.cost[paid_by](year),
      value: formatTotal(cost[0]),
      about: [about(cost, formatTotal), paid_by === "energy_suppliers" ? t.choices.notState : null].filter(Boolean).join("\n") || null,
    })),
    ...([[aided, t.choices.more, t.choices.moreOf], [taxed, t.choices.moreTaxed, t.choices.moreOfTaxed]] as const).flatMap(([brought, label, whose]): AidFigure[] => (brought?.more && brought.more_so_far ? [{
      label: label(first, year),
      value: signedCount(brought.more_so_far[0]),
      about: [about(brought.more_so_far, signedCount), year > first ? t.choices.moreInYear(year, signedCount(brought.more[0])) : null, whose].filter(Boolean).join("\n") || null,
    }] : [])),
    ...paid.filter(({ windfall }) => windfall[0] > 0).map(({ paid_by, windfall }): AidFigure => ({
      label: paid.length > 1 || paid_by === "buyers" ? t.choices.windfallFrom[paid_by] : t.choices.windfall,
      value: t.choices.atMost(formatTotal(windfall[0])),
      about: about(windfall, formatTotal),
    })),
    ...paid.flatMap((row) => each(row, first, paid.some(({ paid_by }) => paid_by === "buyers"))),
  ];
}

/** An option that nearly everybody takes everywhere, such as nothing: beside it, the others could not be seen. */
const NEARLY_ALL = 0.9;

export interface ChoiceShown {
  decision: string;
  way: string;
  /** A tenth, a year or a column of the population. */
  by: string;
  year: number;
}

/** The bars before and after the policies, option by option. Several runs each have their own chart. */
export function chartOfChoices(
  { decision, way, by, year }: ChoiceShown, answers: { label: string; choices: ChoicesResponse }[], metadata: AboutRun,
): Omit<ChartProps, "source"> {
  const about = answers[0].choices.metadata.decisions[decision];
  const across: Column = columnOf(by, metadata);
  const optionName = (value: Value) => say(about.options[String(value)] ?? String(value));
  const all = answers.flatMap(({ label, choices }) => linesOf(choices.data)
    .filter((line) => line.decision === decision && line.way === way && (by === YEAR ? line.group === 0 : line.year === year && !(by === TENTH && line.group === 0)))
    .map((line): Line => ({ ...(answers.length > 1 ? { run: label } : {}), ...line, [by]: by === YEAR ? line.year : line.group })));
  const options = [...new Set(all.map((line) => line.option))];
  const everywhere = options.find((option) => all.filter((line) => line.option === option).every((line) => Math.min(line.before as number, line.after as number) >= NEARLY_ALL));
  const left = options.length > 1 ? everywhere : undefined;
  const lines = all.filter((line) => line.option !== left);
  const lowest = Math.min(...all.filter((line) => line.option === left).flatMap((line) => [line.before as number, line.after as number]));
  const small = Math.max(...lines.map((line) => Math.max(line.before as number, line.after as number))) < 0.1;
  const share = (value: Value) => (typeof value === "number" ? formatPercent(value, { decimals: small ? 2 : 0 }) : "—");
  const count = (value: Value) => (typeof value === "number" ? signedCount(value) : "—");
  const runs: Parts | undefined = answers.length > 1 ? partsOf({ key: "run", name: t.views.run, text: String }, lines) : undefined;
  return {
    title: t.choices.question(say(about.name), by === YEAR),
    note: [
      t.choices.note, t.views.whom(by === YEAR ? null : year, across.name.toLowerCase(), null),
      ...(left === undefined ? [] : [t.choices.noteLeft(optionName(left), formatPercent(Math.floor(lowest * 100) / 100))]),
    ].join(" "),
    lines,
    drawing: {
      form: "bars", by: across, stacked: "parts",
      parts: partsOf({ key: "option", name: t.choices.option, text: optionName }, lines, options.filter((option) => option !== left)),
      values: [
        { key: "before", name: t.choices.before, text: share, pale: true },
        { key: "after", name: t.choices.after, text: share },
      ],
    },
    more: [
      { key: "more", name: t.choices.moreColumn, text: count },
      { key: "more_lowest", name: t.views.lowest, text: count },
      { key: "more_highest", name: t.views.highest, text: count },
    ],
    panels: runs,
    file: ["choices", decision, by, ...(by === YEAR ? [] : [String(year)])].join("-"),
  };
}
