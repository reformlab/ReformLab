// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The questions that the results of a run answer: for each, what to ask the server and what to draw. */

import type { AboutRun, Payer } from "@/api/types";
import { OTHER_VALUES, type ViewRequest, type ViewResponse } from "@/api/views";
import type { ChartProps } from "@/components/charts/Chart";
import {
  COLORS, type Column, GAIN, type Line, linesOf, LOSS, type Measure, type Parts, partsOf, SAME, type Value,
} from "@/components/charts/table";
import { type Range, type RangeColumn, signed, signedCount, signedShare, signedTotal, together as aboutAll, wordsOf } from "@/components/simulation/effects";
import { say, t, textsOf, type Written } from "@/language";
import { formatCount, formatCurrency, formatExact, formatMark, formatNumber, formatPercent, formatTotal } from "@/utils/formatters";
import { listText, onlyAids, underText } from "@/utils/policies";
import { labelOf } from "@/utils/population";
import { columnLabel } from "@/utils/results-kept";

export const YEAR = "year";
export const TENTH = "decile";
export const NOTHING = "";
/** The colours of what policies pay to households: those that the other bars of the State budget do not have. */
const PAID = [COLORS[1], COLORS[3], COLORS[4]];

/** In the order in which a reader asks them: what each reads `by` which group, and which other group gives its colours. */
export const LOOKS = {
  effect: { view: "means", by: true, then: true },
  winners: { view: "means", by: true, then: true },
  share: { view: "means", by: true, then: true },
  spread: { view: "spread", by: true, then: true },
  distribution: { view: "distribution", by: false, then: true },
  points: { view: "points", by: false, then: true },
  aid: { view: "aid", by: true, then: false },
  owned: { view: "owned", by: true, then: false },
  budget: { view: "budget", by: false, then: false },
} as const satisfies Record<string, { view: ViewRequest["view"]; by: boolean; then: boolean }>;
export type Look = keyof typeof LOOKS;

/** What these runs can show. With aids alone, the effect on incomes is zero for all. */
export function looksOf(runs: AboutRun[]): Look[] {
  const some: Partial<Record<Look, boolean>> = {
    aid: runs.every((run) => Object.keys(run.aid_paid_by).length > 0),
    owned: runs.every((run) => run.investment_decisions),
  };
  return (Object.keys(LOOKS) as Look[]).filter((look) => some[look] ?? (look === "budget" || !onlyAids(runs)));
}

/** What households own is first read year after year, the rest by tenth. */
export const firstGroupOf = (look: Look, years: number[]): string => (look === "owned" && years.length > 1 ? YEAR : TENTH);

/** What is looked at, by which groups and in which year. `then` can be `NOTHING`, and `by` until the reader chooses. */
export interface Choice {
  look: Look;
  by: string;
  then: string;
  year: number;
}

export const FIRST_CHOICE: Omit<Choice, "year"> = { look: "effect", by: NOTHING, then: NOTHING };

/** The groups that this choice reads. */
export function groupsOf({ look, by, then }: Choice): string[] {
  return [...(LOOKS[look].by ? [by] : []), ...(LOOKS[look].then && then !== NOTHING ? [then] : [])];
}

export const requestOf = (choice: Choice): ViewRequest => ({ view: LOOKS[choice.look].view, by: groupsOf(choice), year: choice.year });

/** The answer for one run. */
export interface Answer {
  id: string;
  label: string;
  view: ViewResponse;
}
export type RangeOf = (run: string, column: RangeColumn, year: number) => Range | null;

const text = (value: Value) => String(value);
const number = (format: (value: number) => string) => (value: Value) => (typeof value === "number" ? format(value) : "—");
const share = number((value) => formatPercent(value / 100));

/** A group in words: a year, a tenth, or what the population says of its column. */
export function columnOf(name: string, { group_columns, unit }: ViewResponse["metadata"]): Column {
  if (name === YEAR) return { key: YEAR, name: t.views.year, text };
  if (name === TENTH) return { key: TENTH, name: textsOf(unit).views.tenth, text };
  const column = group_columns.find((one) => one.name === name);
  return {
    key: name,
    name: column ? columnLabel(column) : name,
    text: (value) => (value === OTHER_VALUES ? t.views.others : value === null || value === "" ? t.notKnown : labelOf(column?.labels, value)),
  };
}

/** The columns that at least one run has, each once. */
const allOf = <One extends { column: string }>(lists: (One[] | undefined)[]): One[] =>
  [...new Map(lists.flatMap((list) => list ?? []).map((one) => [one.column, one])).values()];

/** What to draw for a choice. Several runs share a chart when the colours are free, else each has its own. */
export function chartOf(choice: Choice, answers: Answer[], rangeOf: RangeOf): Omit<ChartProps, "source"> {
  const { look, year } = choice;
  const groups = groupsOf(choice);
  const by = LOOKS[look].by ? groups[0] : undefined;
  const second = LOOKS[look].by ? groups[1] : groups[0];
  const metadata = { ...answers[0].view.metadata, ...aboutAll(answers.map(({ view }) => view.metadata)) };
  const [several, words] = [answers.length > 1, textsOf(metadata.unit).views];
  const under = underText(metadata.compared_with, metadata.policy_names);
  // One bar for what each type of policy pays, and one for what comes from each law
  const paid = allOf(answers.map(({ view }) => view.metadata.payments));
  const law = allOf(answers.map(({ view }) => view.metadata.law));
  const paidColor = (type: string) => {
    const rank = paid.findIndex(({ column }) => column === `paid_${type}`);
    return PAID[(rank < 0 ? paid.length : rank) % PAID.length];
  };
  // The range is known by tenth, for all, and for the State
  const ranged = look === "budget" || (look === "effect" && groups.every((name) => name === YEAR || name === TENTH));

  // Two runs can have the same name, and still have to be told apart
  const named = answers.map(({ label }, i) => (answers.findIndex((other) => other.label === label) === i ? label : `${label} (${i + 1})`));
  // The values that have a colour are the same in every view. Put together with others, numbers come as text
  const known = second === undefined ? [] : inOrder(
    [...new Map(answers.flatMap(({ view }) => view.metadata.colours ?? []).map((value) => [String(value), value])).values()].map((value) => ({ [second]: value })),
    [second], metadata,
  ).map((line) => line[second]);
  const all = answers.flatMap(({ id, view }, i) => inOrder(linesOf(view.data), groupsOf(choice), metadata).map((line): Line => {
    const ends = (column: RangeColumn, name: string, below = false): Line => {
      const range = ranged ? rangeOf(id, column, (line[YEAR] as number | undefined) ?? year) : null;
      if (!range) return {};
      const [low, high] = below ? [0 - range[1], 0 - range[0]] : range;
      return { [`${name}_lowest`]: low, [`${name}_highest`]: high };
    };
    return {
      ...(several ? { run: named[i] } : {}),
      ...line,
      ...(second === undefined ? {} : { [second]: known.find((value) => String(value) === String(line[second])) ?? line[second] }),
      ...(look === "effect" ? ends(`mean_effect_d${(line[TENTH] ?? 0) as number}`, "effect") : {}),
      ...(look === "budget"
        // What the State pays is below zero
        ? Object.assign(ends("revenue", "received"), ends("budget", "change"), ...paid.map(({ column }) => ends(column, column, true))) as Line
        : {}),
    };
  }));
  // The first and the last bands of amounts, where nobody is in any run, say nothing
  const used = all.filter((line) => (line.share as number) > 0).map((line) => line.band as number);
  // Each thing that households own has its own chart, and its lines follow each other in the table
  const names = Object.assign({}, ...answers.map(({ view }) => view.metadata.things)) as Record<string, Written>;
  const lines = look === "distribution" ? all.filter(({ band }) => (band as number) >= Math.min(...used) && (band as number) <= Math.max(...used))
    : look === "owned" ? Object.keys(names).flatMap((thing) => all.filter((line) => line.thing === thing)) : all;
  const range = (name: string, write: Column["text"]): Pick<Measure, "range"> =>
    (lines.some((line) => line[`${name}_lowest`] !== undefined)
      ? { range: [{ key: `${name}_lowest`, name: words.lowest, text: write }, { key: `${name}_highest`, name: words.highest, text: write }] }
      : {});

  // An aid is told apart by who pays it, when several do
  const payers = look === "aid" && new Set(lines.map((line) => line.paid_by)).size > 1
    ? partsOf({ key: "paid_by", name: t.views.paidBy, text: (payer) => say(metadata.aid_paid_by[payer as Payer] ?? String(payer)) }, lines)
    : undefined;
  const colours = second === undefined ? payers : partsOf(columnOf(second, metadata), lines, known);
  const runs: Parts | undefined = several ? partsOf({ key: "run", name: words.run, text }, lines) : undefined;
  const together = runs !== undefined && colours === undefined && LOOKS[look].by;
  const things = look === "owned" ? partsOf({ key: "thing", name: t.views.thing, text: (thing) => say(names[thing as string]) }, lines) : undefined;
  const parts = together ? runs : colours;

  const rows: Column = { key: "rows", name: words.rows, text: number(formatNumber) };
  const households: Column = { key: "households", name: words.households, text: number(formatNumber) };
  const income: Column = { key: "mean_income", name: wordsOf(metadata).income(under), text: number(formatCurrency) };
  const effect: Column = { key: "mean_effect", name: t.effects.effect, text: number(signed) };
  const ofIncome: Column = { key: "share_of_income", name: t.effects.share, text: number(signedShare) };
  // An average hides those who gain a voucher and those who lose
  const vouchers: Column[] = lines.some((line) => line.entitled !== undefined)
    ? [{ key: "entitled", name: t.voucher.haveRight, text: share }, { key: "losers", name: t.voucher.lose, text: share }]
    : [];
  const losing: Column = { key: "households_losing", name: words.losing, text: number(formatNumber) };
  const [losers, unchanged, winners]: Measure[] = [
    { key: "losers", name: words.lose, text: share, color: LOSS, beside: { ...losing, text: number((count) => words.many(formatNumber(count))) } },
    { key: "unchanged", name: words.same, text: share, color: SAME },
    { key: "winners", name: words.gain, text: share, color: GAIN },
  ];
  // An amount written as zero is neither a gain nor a loss
  const signs = (of: (line: Line) => number | null, smallest = 0) => (parts ? {} : {
    tones: { of: (line: Line) => (Math.abs(of(line) ?? 0) <= smallest ? SAME : of(line)! < 0 ? LOSS : GAIN), legend: [{ name: words.loses, color: LOSS }, { name: words.gains, color: GAIN }] },
  });
  const total = number(signedTotal);
  const step = answers[0].view.metadata.bands?.[2] ?? 1;
  const across = by === undefined ? undefined : columnOf(by, metadata);

  const drawn: Record<Look, () => Pick<ChartProps, "drawing" | "more"> & { note: string }> = {
    effect: () => ({
      note: words.effect(under),
      drawing: { form: "bars", by: across!, values: [{ ...effect, ...range("effect", effect.text) }], parts, ...signs((line) => line.mean_effect as number, 0.5) },
      more: [rows, households, income, ...vouchers],
    }),
    winners: () => (parts
      ? { note: words.losers(under), drawing: { form: "bars", by: across!, values: [losers], parts }, more: [rows, households, winners, unchanged, losing] }
      : { note: words.winners(under), drawing: { form: "bars", by: across!, values: [losers, unchanged, winners], stacked: "values" }, more: [rows, households, losing] }),
    share: () => ({
      note: words.share(under),
      drawing: { form: "bars", by: across!, values: [ofIncome], parts, ...signs((line) => line.share_of_income as number | null, 0.005) },
      more: [rows, households, income, effect],
    }),
    spread: () => ({
      note: words.spread,
      drawing: {
        form: "spread", by: across!, parts,
        quantiles: [10, 25, 50, 75, 90].map((below) => ({ key: `p${below}`, name: below === 50 ? words.half : words.below(formatPercent(below / 100)), text: number(signed) })),
      },
      more: [rows, households],
    }),
    distribution: () => ({
      note: words.distribution,
      drawing: {
        form: "bars", lying: true, stacked: "parts", parts,
        by: { key: "band", name: words.amount, text: (_, line) => band(line?.from as number | null, line?.to as number | null, step) },
        values: [{ key: "share", name: words.ofAll, text: number((value) => formatPercent(value / 100, { decimals: 1 })), tick: share }],
        ...signs((line) => (line.from === null ? -1 : (line.from as number) < 0 ? -1 : (line.to as number | null) ?? 1)),
      },
      more: [households],
    }),
    points: () => ({
      note: words.points(words.from[metadata.tenths_by]),
      drawing: {
        form: "points", parts,
        x: { key: "sorted_by", name: words.sortedBy[metadata.tenths_by], text: number(formatCurrency) },
        y: { ...effect, key: "effect" },
        size: households,
      },
    }),
    aid: () => {
      const count = number(formatCount);
      const aid: Measure = { key: "aid", name: t.views.withPolicies, text: number(formatTotal), color: COLORS[3] };
      const byLaw: Measure = { key: "aid_by_law", name: t.views.withLaw, text: number(formatTotal), color: COLORS[3], pale: true };
      // Side by side, runs share the law: their colours are for the policies of each
      const law = !together && lines.some((line) => line.aid_by_law !== 0);
      return {
        note: t.views.aidNote(listText(Object.values(metadata.aid_paid_by).map(say)), law),
        drawing: { form: "bars", by: across!, parts, values: law ? [byLaw, aid] : [aid], ...(payers ? { stacked: "parts" } : {}) },
        more: [
          ...(law ? [{ key: "aid_change", name: t.views.aidChange, text: total }] : [byLaw]),
          { key: "aided", name: t.views.aided, text: count },
          { key: "aided_change", name: t.views.aidedMore, text: number(signedCount) },
          { key: "mean_aid", name: t.views.meanAid, text: number(formatCurrency) },
          ...(by === YEAR ? [] : [{ key: "share", name: t.views.aidShare, text: share }]),
        ],
      };
    },
    owned: () => {
      const percent = number((value) => formatPercent(value / 100, { decimals: 2 }));
      const tick = (value: number) => t.percent(formatExact(Number(value.toFixed(2))));
      const own: Measure = { key: "share", name: t.views.withPolicies, text: percent, tick, color: COLORS[0], ...range("share", percent) };
      const byLaw: Measure = { key: "share_by_law", name: t.views.withLaw, text: percent, tick, color: COLORS[0], pale: true };
      const count = number(formatCount);
      return {
        note: t.views.ownedNote(!together),
        drawing: { form: "bars", by: across!, parts, values: together ? [own] : [byLaw, own] },
        more: [
          rows, households, ...(together ? [byLaw] : []),
          { key: "own", name: t.views.owned, text: count },
          { key: "own_change", name: t.views.ownedMore, text: number(signedCount) },
          { key: "out_of", name: t.views.outOf, text: count },
        ],
      };
    },
    budget: () => ({
      note: [
        words.budget(under, metadata.weighted),
        ...(several && law.length > 1 ? [t.effects.eachReplaces] : []),
        ...(lines.some((line) => law.some(({ column }) => column.startsWith("moved_") && line[column])) ? [words.newChoices] : []),
      ].join(" "),
      drawing: {
        form: "bars",
        by: columnOf(YEAR, metadata),
        // The reader adds the bars up: their figures are all written, unless there are too many years
        lying: new Set(lines.map((line) => line[YEAR])).size <= 5,
        // Those that are always possible keep their colour when another is not there
        values: [
          { key: "received", name: words.received, color: COLORS[0] },
          ...paid.map(({ column, name }) => ({ key: column, name: say(name), color: paidColor(column.replace("paid_", "")) })),
          // Pale: a tax in the colour of what households pay, and an aid in its own
          ...law.map(({ column, name, tax }) => ({
            key: column, name: say(name), pale: true, color: tax ? COLORS[0] : paidColor(column.replace(/^[a-z]+_/, "")),
          })),
          { key: "change", name: words.change, color: COLORS[2] },
        ]
          .filter(({ key }) => key === "change" || lines.some((line) => (line[key] ?? 0) !== 0))
          .map((bar) => ({ ...bar, text: total, tick: formatMark, ...range(bar.key, total) })),
      },
    }),
  };
  const { note, ...drawing } = drawn[look]();
  const lined = drawing.drawing.form === "bars" && drawing.drawing.values.some(({ range: ends, text: write }) =>
    ends && lines.some((line) => write(line[ends[0].key]) !== write(line[ends[1].key])));
  return {
    title: words.questions[look](by === YEAR, metadata.tenths_by),
    note: [note, whom(choice, lines, metadata, across, colours), ...(lined ? [words.blackLine] : []), ...remarks(answers, lines, look, colours), ...(look === "effect" && !ranged && rangeOf(answers[0].id, "mean_effect_d0", year) ? [words.noGroupRange] : [])].filter(Boolean).join(" "),
    lines,
    ...drawing,
    panels: things ?? (together ? undefined : runs),
    ownScales: things !== undefined,
    file: [look, ...groups, ...(by === YEAR || look === "budget" ? [] : [String(year)])].join("-"),
  };
}

/**
 * The values of a group are always in the same order, so that each keeps its colour from a view to the next: the order
 * of the population ("under 30 m²" is before "30 to 39 m²"), else of numbers or letters. The other values come last.
 */
function inOrder(lines: Line[], groups: string[], { group_columns }: ViewResponse["metadata"]): Line[] {
  return [...groups].reverse().reduce((sorted, name) => {
    const known = Object.keys(group_columns.find((column) => column.name === name)?.labels ?? {});
    const rank = (value: Value) => {
      if (value === OTHER_VALUES || value === null) return known.length + 1;
      const place = known.indexOf(String(value));
      return place < 0 ? known.length : place;
    };
    return [...sorted].sort((one, other) => {
      const [a, b] = [one[name], other[name]];
      return rank(a) - rank(b) || (typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b)));
    });
  }, lines);
}

/** An amount between two others, in words. The one that is nearest to zero is in, the other is out. */
function band(from: number | null, to: number | null, step: number): string {
  const size = (value: number) => formatCurrency(Math.abs(value), { decimals: step < 1 ? 2 : 0 });
  if (from === 0 && to === 0) return t.views.noChange;
  if (from === null) return to ? t.views.losesMore(size(to)) : t.views.loses;
  if (to === null) return from ? t.views.gainsMore(size(from)) : t.views.gains;
  if (from === 0) return t.views.gainsUpTo(size(to));
  if (to === 0) return t.views.losesUpTo(size(from));
  return from < 0 ? t.views.losesBetween(size(to), size(from)) : t.views.gainsBetween(size(from), size(to));
}

/** In which year, and by which groups. */
function whom(choice: Choice, lines: Line[], metadata: ViewResponse["metadata"], across: Column | undefined, colours: Parts | undefined): string {
  if (choice.look === "budget") return "";
  const years = groupsOf(choice).includes(YEAR);
  // A small population does not have all ten
  const tenths = lines.map((line) => line[TENTH] as number);
  const inWords = (column: Column) => (column.key === TENTH
    ? textsOf(metadata.unit).views.byTenth(t.sorted[metadata.tenths_by].fromTo(Math.min(...tenths), Math.max(...tenths)))
    : `${column.name.charAt(0).toLowerCase()}${column.name.slice(1)}`);
  return t.views.whom(
    years ? null : choice.year,
    across ? inWords(across) : null,
    colours && choice.look !== "aid" ? inWords(colours) : null, // the note already names those who pay the aid
  );
}

/** What the reader could get wrong: values put together, some years only, some points only, groups of few rows. */
function remarks(answers: Answer[], lines: Line[], look: Look, colours: Parts | undefined): string[] {
  const { put_together: merged, shown, rows, drawn, outside, no_range, averages, few_rows: few = 0, unit } = answers[0].view.metadata;
  const alone = lines.length > 0 && lines.every((line) => line.rows === 1);
  const groups = lines.filter((line) => line.paid_by === lines[0].paid_by && line.thing === lines[0].thing);
  const small = averages ? 0 : groups.filter((line) => (line.rows as number) < few).length;
  return [
    ...(no_range ? [say(no_range)] : []),
    ...(merged && colours ? [t.views.merged(merged)] : []),
    ...(shown && colours ? [t.views.someOnly(colours.name, shown.join(", "))] : []),
    ...(drawn !== undefined && rows !== undefined ? [t.views.sampled(formatNumber(drawn), formatNumber(rows))] : []),
    ...(outside ? [t.views.outside(formatPercent(outside / 100, { decimals: 1 }))] : []),
    ...(alone && (look === "winners" || look === "spread") ? [textsOf(unit).views.alone] : []),
    ...(small > 0 && !alone ? [textsOf(unit).views.fewRows(few, small, groups.length)] : []),
  ];
}
