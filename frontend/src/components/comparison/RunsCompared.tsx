// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Effects of several runs side by side, and how far each is from the first one. */

import { useEffect, useState } from "react";
import { Download } from "lucide-react";

import { getEffects, getSensitivity } from "@/api/indicators";
import type { EffectsResponse, SensitivityResponse } from "@/api/types";
import {
  type RangeColumn,
  rangeOf,
  rangeOfDifference,
  rangeText,
  sameSize,
  signed,
  signedCount,
  signedTotal,
  startingPoint,
  wordsOf,
} from "@/components/simulation/effects";
import { Computed } from "@/components/simulation/Computed";
import { RunChoices } from "@/components/simulation/RunChoices";
import { RunViews } from "@/components/simulation/RunViews";
import { FIRST_CHOICE } from "@/components/simulation/views";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { say, t, textsOf } from "@/language";
import { reasonOf } from "@/utils/errors";
import { formatCount, formatRate, formatTotal } from "@/utils/formatters";
import { kindsOf, onlyAids, pointText } from "@/utils/policies";
import { saveCsv } from "@/utils/save-file";

export interface ComparedRun {
  id: string;
  /** Different for each run. */
  label: string;
  /** Its policies, with their rates and their fuels: the label can be a name that says something else. */
  computed: string;
  /** The same, piece by piece. */
  values: string[];
}

/** Null until it comes, which can take a minute. `noRange` is why it will not. */
interface KnownRange {
  sensitivity: SensitivityResponse | null;
  noRange: unknown;
}
type LoadedRun = ComparedRun & KnownRange & { effects: EffectsResponse };

/** What a run gives in one year for one line: the revenue, or the mean effect on a tenth (0 = all). */
function valueOf(run: LoadedRun, column: RangeColumn, year: number): number | null {
  const { data } = run.effects;
  const total = !column.startsWith("mean_effect_d");
  const tenth = total ? 0 : Number(column.slice("mean_effect_d".length));
  const i = data.year.findIndex((value, index) => value === year && data.decile[index] === tenth);
  if (i < 0) return null;
  if (!total) return data.mean_effect[i];
  if (column === "entitled_households") return data.entitled?.[i] ?? null;
  return column === "cost" ? -data.budget[i] : data[column as "revenue" | "budget"][i];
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
  const { tax, voucher } = kindsOf(typesOf(runs));
  const aids = onlyAids(runs.map((run) => run.effects.metadata));
  const budget: Line = reform
    ? { label: t.taxReform.costOrGain, column: "cost", format: formatTotal, difference: signedTotal }
    : { label: t.effects.budget, column: "budget", format: signedTotal };
  return [
    ...(tax && !reform ? [{ label: t.effects.tax, column: "revenue" as const, format: formatTotal, difference: signedTotal }] : []),
    ...(runs.every((run) => run.effects.metadata.weighted) ? [budget] : []),
    ...(voucher ? [
      { label: t.voucher.cost, column: "spending" as const, format: formatTotal, difference: signedTotal },
      { label: t.voucher.entitled, column: "entitled_households" as const, format: formatCount, difference: signedCount },
    ] : []),
    // An aid changes no income
    ...(aids ? [] : [
      { label: textsOf(metadata.unit).comparison.everyone, column: "mean_effect_d0" as const, format: signed },
      ...TENTHS.map((tenth): Line => ({
        label: t.effects.oneTenth(tenth, tenth === 1 ? lowest : tenth === 10 ? highest : null),
        column: `mean_effect_d${tenth}`,
        format: signed,
      })),
    ]),
  ];
}

function startOf({ effects: { metadata } }: LoadedRun): string {
  const point = pointText(metadata.compared_with, metadata.policy_names);
  return metadata.current_law_rate === null ? point : t.comparison.point(point, formatRate(metadata.current_law_rate));
}

/** The names of the columns are for programs: they stay the same in both languages. */
const csvLines = (runs: LoadedRun[], years: number[]) => runs.flatMap((run) => years.flatMap((year) => linesFor(runs).map(({ label, column }) => {
  const [low, high] = rangeOf(run.sensitivity, column, year) ?? [null, null];
  return { run: run.label, policies: run.computed, run_id: run.id, compared_with: startOf(run), year, line: label, value: valueOf(run, column, year), low, high };
})));

export function RunsCompared({ runs }: { runs: ComparedRun[] }) {
  const [effects, setEffects] = useState<Record<string, EffectsResponse>>({});
  const [ranges, setRanges] = useState<Record<string, KnownRange>>({});
  const [problem, setProblem] = useState<{ id: string; error: unknown } | null>(null);
  const [chosenYear, setChosenYear] = useState<number | null>(null);
  const looking = useState(FIRST_CHOICE);

  const ids = runs.map(({ id }) => id).join(" ");
  useEffect(() => {
    let current = true;
    setProblem(null);
    for (const id of ids.split(" ")) {
      const keep = (range: KnownRange) => { if (current) setRanges((others) => ({ ...others, [id]: range })); };
      getEffects(id)
        .then((one) => { if (current) setEffects((others) => ({ ...others, [id]: one })); })
        .catch((error: unknown) => { if (current) setProblem((first) => first ?? { id, error }); });
      getSensitivity(id)
        .then((sensitivity) => { keep({ sensitivity, noRange: null }); })
        .catch((noRange: unknown) => { keep({ sensitivity: null, noRange }); });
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
  const loaded = runs.flatMap((run): LoadedRun[] => (
    run.id in effects ? [{ ...run, effects: effects[run.id], ...(ranges[run.id] ?? { sensitivity: null, noRange: null }) }] : []));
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
  const waiting = loaded.some((run) => !(run.id in ranges));
  const lines = linesFor(loaded);
  /** What helps the poorest costs the State: both are read together, before the chart. */
  const brief = lines.filter(({ column }) => column === "mean_effect_d1" || column === "budget" || column === "cost").reverse();
  const figure = (run: LoadedRun, column: RangeColumn, format: Line["format"]) =>
    ({ value: valueOf(run, column, year), format, range: rangeText(rangeOf(run.sensitivity, column, year), format) });
  const shown = {
    runs: loaded.map(({ id, label, effects: { metadata: about } }) => ({ id, label, metadata: about })),
    years,
    year,
    source: [...loaded.map(({ label, computed }) => (label.includes(computed) ? label : `${label}${t.colon}${computed}`)), "ReformLab"].join(" · "),
  };
  /** What tells a run apart comes first: a long list shows it, and folds the values that all the runs share. */
  const ownFirst = ({ values }: LoadedRun) => {
    const [own, shared] = [false, true].map((is) => values.filter((value) => loaded.every((run) => run.values.includes(value)) === is));
    return { values: [...own, ...shared], first: Math.min(2, Math.max(1, own.length)) };
  };

  return (
    <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-3">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm font-semibold text-slate-900">{t.comparison.title}</p>
        <Select
          aria-label={t.comparison.year}
          className="w-24"
          value={String(year)}
          onChange={(event) => { setChosenYear(Number(event.target.value)); }}
        >
          {years.map((value) => <option key={value} value={value}>{value}</option>)}
        </Select>
      </div>

      {waiting ? <p role="status" className="text-xs text-slate-500">{t.comparison.loadingRanges}</p> : null}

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

      {brief.length > 1 ? (
        <table className="text-right text-xs tabular-nums">
          <thead className="align-bottom text-slate-500">
            <tr>
              <th className="text-left font-medium">{year}</th>
              {brief.map(({ column, label }) => <th key={column} className="pl-3 font-medium">{label}</th>)}
            </tr>
          </thead>
          <tbody>
            {loaded.map((run) => (
              <tr key={run.id} className="border-t border-slate-100 align-top">
                <td className="py-1 text-left text-slate-900">{run.label}</td>
                {brief.map(({ column, format }) => <Cell key={column} {...figure(run, column, format)} />)}
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      <RunViews
        looking={looking}
        {...shown}
        rangeOf={(id, column, one) => rangeOf(ranges[id]?.sensitivity ?? null, column, one)}
      />

      {loaded.every((run) => run.effects.metadata.investment_decisions) ? <RunChoices {...shown} /> : null}

      <div className="flex items-center justify-between gap-3 border-t border-slate-200 pt-3">
        <h3 className="text-base font-semibold text-slate-900">{t.comparison.table}</h3>
        <Button variant="outline" size="sm" disabled={waiting} onClick={() => { saveCsv(csvLines(loaded, years), "comparison"); }}>
          <Download className="h-3.5 w-3.5" aria-hidden />{t.comparison.export}
        </Button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-right text-xs tabular-nums">
          <thead className="align-bottom text-slate-500">
            <tr>
              <th className="min-w-36 text-left font-medium">{year}</th>
              {loaded.map((run) => (
                <th key={run.id} className="pl-3 font-medium">
                  {run.label}
                  {run.label.includes(run.computed) ? null : <span className="block font-normal"><Computed text={run.computed} {...ownFirst(run)} /></span>}
                </th>
              ))}
              {others.map((run) => (
                <th key={run.id} className="pl-3 font-medium">{t.comparison.minus(run.label, reference.label)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {lines.map(({ label, column, format, difference = format }) => (
              <tr key={column} className="border-t border-slate-100 align-top">
                <td className="py-1 text-left text-slate-700">{label}</td>
                {loaded.map((run) => <Cell key={run.id} {...figure(run, column, format)} />)}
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
          startingPoint(ofAll(loaded, rates[0] ?? null)),
          ...(loaded.some((run) => Object.keys(run.effects.metadata.aid_paid_by).length > 0) ? [t.choices.notIncome] : []),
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
