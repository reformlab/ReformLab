// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Effects of several runs side by side, and how far each is from the first one. */

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download } from "lucide-react";

import { getEffects, getSensitivity } from "@/api/indicators";
import type { EffectsResponse, SensitivityResponse } from "@/api/types";
import { AXIS_TICK, CHART_COLORS, fromZero, GRID_PROPS, TOOLTIP_STYLE } from "@/components/simulation/chart-theme";
import {
  paymentsText,
  type RangeColumn,
  rangeOf,
  rangeOfDifference,
  rangeText,
  sameSize,
  signed,
  signedTotal,
  startingPoint,
  wordsOf,
} from "@/components/simulation/effects";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { say, t, textsOf } from "@/language";
import { reasonOf } from "@/utils/errors";
import { formatCount, formatRate, formatTotal } from "@/utils/formatters";
import { kindsOf, pointText, underText } from "@/utils/policies";
import { escapeCsvField, saveFile } from "@/utils/save-file";

export interface ComparedRun {
  id: string;
  /** Different for each run. */
  label: string;
  /** Its policies, with their rates and their fuels: the label can be a name that says something else. */
  computed: string;
}

/** What the server gives for a run, whatever the language. */
interface Figures {
  effects: EffectsResponse;
  sensitivity: SensitivityResponse | null;
  /** Why there is no range, when there is none. */
  noRange: unknown;
}
type LoadedRun = ComparedRun & Figures;

async function load(id: string): Promise<Figures> {
  let noRange: unknown = null;
  const [effects, sensitivity] = await Promise.all([
    getEffects(id),
    getSensitivity(id).catch((error: unknown) => { noRange = error; return null; }),
  ]);
  return { effects, sensitivity, noRange };
}

/** What a run gives in one year for one line: the revenue, or the mean effect on a tenth (0 = all). */
function valueOf(run: LoadedRun, column: RangeColumn, year: number): number | null {
  const { data } = run.effects;
  const total = !column.startsWith("mean_effect_d");
  const tenth = total ? 0 : Number(column.slice("mean_effect_d".length));
  const i = data.year.findIndex((value, index) => value === year && data.decile[index] === tenth);
  if (i < 0) return null;
  if (!total) return data.mean_effect[i];
  if (column === "entitled_households") return data.entitled?.[i] ?? null;
  // Without a policy that pays, the run has no column for it
  return column === "cost" ? -data.budget[i] : (data[column as "revenue"] as (number | null)[] | undefined)?.[i] ?? null;
}

/** Number of households in each tenth. */
function tenthsOf(run: LoadedRun, year: number): number[] {
  const { data } = run.effects;
  return data.households.filter((_, i) => data.year[i] === year && data.decile[i] > 0);
}

const TENTHS = Array.from({ length: 10 }, (_, i) => i + 1);

interface Line {
  label: string;
  column: RangeColumn;
  format: (value: number) => string;
  /** For a run minus another one, when `format` leaves out a plus sign. */
  difference?: (value: number) => string;
}

/** The types of policy that at least one of the runs has. */
const typesOf = (runs: LoadedRun[]): string[] => [...new Set(runs.flatMap((run) => run.effects.metadata.policy_types))];

const signedCount = (value: number): string => `${value > 0 ? "+" : ""}${formatCount(value)}`;

/** What several runs start from, with the policies of all of them. */
function ofAll(runs: LoadedRun[], current_law_rate: number | null): Parameters<typeof startingPoint>[0] {
  const once = (names: "policy_names" | "law_names") =>
    [...new Map(runs.flatMap((run) => run.effects.metadata[names]).map((name) => [say(name), name])).values()];
  const { compared_with } = runs[0].effects.metadata;
  return { compared_with, current_law_rate, policy_types: typesOf(runs), policy_names: once("policy_names"), law_names: once("law_names") };
}

/** Without weights, the households of a file say nothing about the State budget. */
function linesFor(runs: LoadedRun[]): Line[] {
  const { metadata } = runs[0].effects;
  const { lowest, highest } = t.sorted[metadata.tenths_by];
  const reform = metadata.compared_with === "tax_law";
  const types = typesOf(runs);
  const { tax, voucher } = kindsOf(types);
  const words = wordsOf({ ...metadata, policy_types: types });
  const payments = [...new Map(runs.flatMap((run) => run.effects.metadata.payments).map((one) => [one.column, one])).values()];
  const budget: Line = reform
    ? { label: t.taxReform.costOrGain, column: "cost", format: formatTotal, difference: signedTotal }
    : { label: words.budget, column: "budget", format: signedTotal };
  return [
    ...(tax && !reform ? [{ label: t.effects.tax, column: "revenue" as const, format: formatTotal, difference: signedTotal }] : []),
    ...(runs.every((run) => run.effects.metadata.weighted) ? [budget] : []),
    ...paymentsText(payments).map((line) => ({ ...line, format: formatTotal, difference: signedTotal })),
    ...(voucher ? [{ label: t.voucher.entitled, column: "entitled_households" as const, format: formatCount, difference: signedCount }] : []),
    { label: textsOf(metadata.unit).comparison.everyone, column: "mean_effect_d0", format: signed },
    ...TENTHS.map((tenth): Line => ({
      label: t.effects.oneTenth(tenth, tenth === 1 ? lowest : tenth === 10 ? highest : null),
      column: `mean_effect_d${tenth}`,
      format: signed,
    })),
  ];
}

function startOf({ effects: { metadata } }: LoadedRun): string {
  const point = pointText(metadata.compared_with, metadata.policy_names);
  return metadata.current_law_rate === null ? point : t.comparison.point(point, formatRate(metadata.current_law_rate));
}

/** The names of the columns are for programs: they stay the same in both languages. */
function exportCsv(runs: LoadedRun[], years: number[]) {
  const lines = [["run", "policies", "run_id", "compared_with", "year", "line", "value", "low", "high"].join(",")];
  for (const run of runs) {
    for (const year of years) {
      for (const { label, column } of linesFor(runs)) {
        const range = rangeOf(run.sensitivity, column, year);
        lines.push([run.label, run.computed, run.id, startOf(run), year, label, valueOf(run, column, year), range?.[0], range?.[1]].map(escapeCsvField).join(","));
      }
    }
  }
  saveFile(new Blob(["\ufeff", lines.join("\n")], { type: "text/csv" }), "comparison.csv");
}

export function RunsCompared({ runs }: { runs: ComparedRun[] }) {
  const [figures, setFigures] = useState<Record<string, Figures>>({});
  const [problem, setProblem] = useState<{ id: string; error: unknown } | null>(null);
  const [chosenYear, setChosenYear] = useState<number | null>(null);

  const ids = runs.map(({ id }) => id).join(" ");
  useEffect(() => {
    let current = true;
    setProblem(null);
    for (const id of ids.split(" ")) {
      load(id)
        .then((one) => { if (current) setFigures((others) => ({ ...others, [id]: one })); })
        .catch((error: unknown) => { if (current) setProblem((first) => first ?? { id, error }); });
    }
    return () => { current = false; };
  }, [ids]);

  const failed = problem && runs.find(({ id }) => id === problem.id);
  if (failed) {
    return (
      <p role="alert" className="text-xs text-red-700">
        {t.comparison.notPossible(`${failed.label}${t.colon}${reasonOf(problem.error)}`)}
      </p>
    );
  }
  const loaded = runs.flatMap((run): LoadedRun[] => (run.id in figures ? [{ ...run, ...figures[run.id] }] : []));
  if (loaded.length < runs.length) return <p role="status" className="text-xs text-slate-500">{t.results.loading}</p>;

  if (new Set(loaded.map((run) => run.effects.metadata.unit)).size > 1) {
    return <p role="alert" className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">{t.comparison.otherUnits}</p>;
  }
  const { metadata } = loaded[0].effects;
  const points = new Set(loaded.map(({ effects: { metadata: one } }) => pointText(one.compared_with, one.policy_names)));
  // A run without a carbon tax has no rate: the tax in force is the same for all
  const rates = [...new Set(loaded.flatMap((run) => run.effects.metadata.current_law_rate ?? []))];
  if (points.size > 1 || rates.length > 1) {
    return (
      <p role="alert" className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">
        {t.comparison.otherStart(loaded.map((run) => t.comparison.start(run.label, startOf(run))).join(", "))}
      </p>
    );
  }

  const years = [...new Set(loaded[0].effects.data.year)].filter((year) =>
    loaded.every((run) => run.effects.data.year.includes(year)));
  if (years.length === 0) {
    return <p role="alert" className="text-xs text-red-700">{t.comparison.noYear}</p>;
  }
  const year = chosenYear !== null && years.includes(chosenYear) ? chosenYear : years[0];
  const [reference, ...others] = loaded;
  const populations = new Set(loaded.map((run) => say(run.effects.metadata.population_name ?? "")));
  const { tenths_by: sortedBy } = metadata;
  const words = textsOf(reference.effects.metadata.unit).comparison;
  const purchases = new Set(loaded.map((run) => run.effects.metadata.investment_decisions));
  const bars = TENTHS.map((tenth) => ({
    tenth,
    ...Object.fromEntries(loaded.map((run) => [run.id, valueOf(run, `mean_effect_d${tenth}`, year)])),
  }));
  const effects = loaded.flatMap((run) => TENTHS.map((tenth) => valueOf(run, `mean_effect_d${tenth}`, year) ?? 0));

  return (
    <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-3">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm font-semibold text-slate-900">{words.title}</p>
        <div className="flex items-center gap-2">
          <Select
            aria-label={t.comparison.year}
            className="w-24"
            value={String(year)}
            onChange={(event) => { setChosenYear(Number(event.target.value)); }}
          >
            {years.map((value) => <option key={value} value={value}>{value}</option>)}
          </Select>
          <Button variant="outline" size="sm" onClick={() => { exportCsv(loaded, years); }}>
            <Download className="mr-1 h-3.5 w-3.5" />
            {t.comparison.export}
          </Button>
        </div>
      </div>

      {populations.size > 1 ? (
        <p role="alert" className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">
          {words.otherPopulations}
        </p>
      ) : null}
      {loaded.some((run) => run.effects.metadata.tenths_by !== sortedBy) ? (
        <p role="alert" className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">
          {words.otherSorting}
        </p>
      ) : null}
      {purchases.size > 1 ? (
        <p role="alert" className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">
          {t.comparison.purchases(loaded.filter((run) => run.effects.metadata.investment_decisions).map((run) => run.label).join(", "))}
        </p>
      ) : null}

      {loaded.every((run) => sameSize(tenthsOf(run, year))) ? null : (
        <p role="alert" className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">{wordsOf(reference.effects.metadata).uneven}</p>
      )}

      <p className="text-xs text-slate-700">{startingPoint(ofAll(loaded, rates[0] ?? null))}</p>
      <p className="text-xs text-slate-500">
        {words.chart(underText(metadata.compared_with, metadata.policy_names), t.sorted[sortedBy].fromTo(1, 10))}
      </p>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={bars} margin={{ top: 4, bottom: 0 }} barGap={2}>
            <CartesianGrid {...GRID_PROPS} vertical={false} />
            <XAxis dataKey="tenth" tick={AXIS_TICK} tickLine={false} axisLine={false} />
            <YAxis domain={fromZero(effects)} tick={AXIS_TICK} tickLine={false} axisLine={false} tickFormatter={signed} width={56} />
            <ReferenceLine y={0} stroke={AXIS_TICK.fill} />
            <Tooltip
              contentStyle={TOOLTIP_STYLE}
              labelFormatter={(tenth) => t.effects.oneTenth(Number(tenth), null)}
              formatter={(value) => signed(Number(value))}
            />
            <Legend
              itemSorter={null}
              wrapperStyle={{ fontSize: 12 }}
              formatter={(label: string) => <span className="text-slate-700">{label}</span>}
            />
            {loaded.map((run, i) => (
              <Bar key={run.id} dataKey={run.id} name={run.label} fill={CHART_COLORS[i]} maxBarSize={16} isAnimationActive={false} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-right text-xs tabular-nums">
          <thead className="align-bottom text-slate-500">
            <tr>
              <th className="text-left font-medium">{year}</th>
              {loaded.map((run) => (
                <th key={run.id} className="pl-3 font-medium">
                  {run.label}
                  {run.label.includes(run.computed) ? null : <span className="block font-normal">{run.computed}</span>}
                </th>
              ))}
              {others.map((run) => (
                <th key={run.id} className="pl-3 font-medium">{t.comparison.minus(run.label, reference.label)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {linesFor(loaded).map(({ label, column, format, difference = format }) => (
              <tr key={column} className="border-t border-slate-100 align-top">
                <td className="py-1 text-left text-slate-700">{label}</td>
                {loaded.map((run) => (
                  <Cell key={run.id} value={valueOf(run, column, year)} format={format} range={rangeText(rangeOf(run.sensitivity, column, year), format)} />
                ))}
                {others.map((run) => {
                  const [value, before] = [valueOf(run, column, year), valueOf(reference, column, year)];
                  return (
                    <Cell
                      key={run.id}
                      value={value === null || before === null ? null : value - before}
                      format={difference}
                      range={rangeText(rangeOfDifference(run.sensitivity, reference.sensitivity, column, year), difference)}
                    />
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-slate-500">
        {[
          t.comparison.ranges,
          t.sorted[sortedBy].note,
          ...loaded.flatMap((run) => (run.noRange ? [t.comparison.noRange(run.label, reasonOf(run.noRange))] : [])),
        ].join(" ")}
      </p>
    </div>
  );
}

function Cell({ value, format, range }: { value: number | null; format: (value: number) => string; range: string | null }) {
  if (value === null) return <td className="py-1 pl-3">—</td>;
  return (
    <td className="whitespace-nowrap py-1 pl-3">
      {format(value)}
      {range ? <span className="block text-slate-500">{range}</span> : null}
    </td>
  );
}
