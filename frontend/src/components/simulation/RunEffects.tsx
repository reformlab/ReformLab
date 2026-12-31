// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What a run changes for households, with the range given by the documented inputs. */

import { useEffect, useId, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ErrorBar,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { getEffects, getEffectsByColumn, getSensitivity } from "@/api/indicators";
import type { EffectsResponse, GroupEffectsResponse, Labels, Policy, SensitivityResponse } from "@/api/types";
import { AXIS_TICK, fromZero, GRID_PROPS, RELATIVE_COLORS } from "@/components/simulation/chart-theme";
import {
  endsOf,
  paymentsText,
  type Range,
  type RangeColumn,
  rangeOf,
  rangeText,
  sameSize,
  signed,
  signedTotal,
  startingPoint,
  whoPays,
  wordsOf,
} from "@/components/simulation/effects";
import { RunEquipment } from "@/components/simulation/RunEquipment";
import { Source } from "@/components/population/Source";
import { Select } from "@/components/ui/select";
import { say, t } from "@/language";
import { brand } from "@/lib/brand-tokens";
import { reasonOf } from "@/utils/errors";
import { formatCount, formatCurrency, formatExact, formatNumber, formatPercent, formatTotal } from "@/utils/formatters";
import { kindsOf, underText } from "@/utils/policies";
import { labelOf } from "@/utils/population";
import { columnLabel } from "@/utils/results-kept";

/** The choice of tenths, next to the names of columns. */
const TENTHS = "";

interface GroupRow {
  /** The number of a tenth, or a value of the column chosen. */
  group: string;
  households: number;
  income: number;
  effect: number;
  range: Range | null;
  /** Distances from the bar to the ends of the range, as Recharts expects them. */
  whiskers: Range;
  /** The place of the line in the answer. */
  at: number;
}

/** One of the figures at the top. */
interface KeyFigure {
  label: string;
  /** What gives its range, or null when it has none. */
  column: RangeColumn | null;
  value: number;
  format: (value: number) => string;
}

function Figure({ label, value, range }: { label: string; value: string; range: string | null }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="text-lg font-semibold text-slate-900">{value}</p>
      {range ? <p className="whitespace-pre-line text-xs text-slate-500">{range}</p> : null}
    </div>
  );
}

/** The lines of one year. `group` and `range` give the name and the range of a line of the answer. */
function rowsOf(
  data: Pick<EffectsResponse["data"], "year" | "households" | "mean_income" | "mean_effect">,
  year: number,
  group: (i: number) => string,
  rangeAt: (i: number) => Range | null,
): GroupRow[] {
  return data.year.flatMap((value, i) => {
    if (value !== year) return [];
    const effect = data.mean_effect[i];
    const range = rangeAt(i);
    return [{
      group: group(i),
      households: data.households[i],
      income: data.mean_income[i],
      effect,
      range,
      whiskers: range ? [effect - range[0], range[1] - effect] as Range : [0, 0] as Range,
      at: i,
    }];
  });
}

const nameOf = (value: string | number | boolean | null, labels: Labels) =>
  (value === null || value === "" ? t.notKnown : labelOf(labels, value));

interface GroupTooltipProps {
  active?: boolean;
  payload?: { payload: GroupRow }[];
  unit: string;
  perOne: (amount: string) => string;
}

function GroupTooltip({ active, payload, unit, perOne }: GroupTooltipProps) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="rounded border border-slate-200 bg-white p-2 text-xs text-slate-700 shadow-sm">
      <p className="font-semibold">{unit}{t.colon}{row.group}</p>
      <p>{perOne(signed(row.effect))}</p>
      {row.range ? <p>{t.range(signed(row.range[0]), signed(row.range[1]))}</p> : null}
    </div>
  );
}

export function RunEffects({ runId, policies }: { runId: string; policies: Policy[] }) {
  const [effects, setEffects] = useState<EffectsResponse | null>(null);
  const [sensitivity, setSensitivity] = useState<SensitivityResponse | null>(null);
  const [problem, setProblem] = useState<unknown>(null);
  const [noRange, setNoRange] = useState<unknown>(null);
  const [chosenYear, setChosenYear] = useState<number | null>(null);
  const byId = useId();
  const [column, setColumn] = useState(TENTHS);
  const [byColumn, setByColumn] = useState<GroupEffectsResponse | null>(null);
  const [columnProblem, setColumnProblem] = useState<unknown>(null);

  useEffect(() => {
    let current = true;
    setColumn(TENTHS);
    setEffects(null);
    setSensitivity(null);
    setProblem(null);
    setNoRange(null);
    getEffects(runId)
      .then((response) => { if (current) setEffects(response); })
      .catch((error: unknown) => { if (current) setProblem(error); });
    getSensitivity(runId)
      .then((response) => { if (current) setSensitivity(response); })
      .catch((error: unknown) => { if (current) setNoRange(error); });
    return () => { current = false; };
  }, [runId]);

  useEffect(() => {
    let current = true;
    setByColumn(null);
    setColumnProblem(null);
    if (column !== TENTHS) {
      getEffectsByColumn(runId, column)
        .then((response) => { if (current) setByColumn(response); })
        .catch((error: unknown) => { if (current) setColumnProblem(error); });
    }
    return () => { current = false; };
  }, [runId, column]);

  if (problem) {
    return <p className="text-xs text-slate-500">{t.effects.notAvailable(reasonOf(problem))}</p>;
  }
  if (!effects) {
    return <p role="status" className="text-xs text-slate-500">{t.effects.loading}</p>;
  }

  const { data, metadata } = effects;
  const words = wordsOf(metadata);
  const reform = metadata.compared_with === "tax_law";
  const { tax, onlyTax, voucher } = kindsOf(metadata.policy_types);
  const takeUp = metadata.energy_voucher?.take_up;
  const under = underText(metadata.compared_with, metadata.policy_names);
  const years = [...new Set(data.year)];
  const year = chosenYear !== null && years.includes(chosenYear) ? chosenYear : years[0];
  const first = data.year.indexOf(year);
  const everyoneAndTenths = rowsOf(
    data, year, (i) => String(data.decile[i]), (i) => rangeOf(sensitivity, `mean_effect_d${data.decile[i]}`, year),
  );
  const everyone = everyoneAndTenths.find((row) => row.group === "0");
  const tenths = everyoneAndTenths.filter((row) => row.group !== "0");
  // A small population does not have all ten
  const [lowest, highest] = [Number(tenths[0]?.group), Number(tenths[tenths.length - 1]?.group)];
  const chosen = metadata.group_columns.find(({ name }) => name === column);
  const unit = chosen ? columnLabel(chosen) : words.tenth;
  // Just after a change of column, the answer is still the one of the former column
  const values = byColumn?.data[column];
  const shown = chosen
    ? byColumn && values ? rowsOf(byColumn.data, year, (i) => nameOf(values[i], chosen.labels), () => null) : null
    : tenths;
  // About 100 letters fit side by side under the chart
  const tilted = Math.max(0, ...(shown ?? []).map((row) => row.group.length)) * (shown?.length ?? 0) > 100;
  const sorted = t.sorted[metadata.tenths_by];
  const households = data.households[first];
  // An average hides those who gain a voucher and those who lose
  const shares = voucher && !chosen
    ? [{ label: t.voucher.haveRight, counts: data.entitled ?? [] }, { label: t.voucher.lose, counts: data.losers }]
    : [];
  const [revenue, entitled] = [data.revenue[first], data.entitled?.[first] ?? null];
  const rangeAt = (name: RangeColumn | null) => (name === null ? null : rangeOf(sensitivity, name, year));
  const budget = metadata.compared_with !== "none" && metadata.weighted ? data.budget[first] : null;
  const average: KeyFigure[] = everyone
    ? [{ label: words.everyone, column: "mean_effect_d0", value: everyone.effect, format: signed }]
    : [];
  const figures: KeyFigure[] = reform ? [
    ...(budget === null ? [] : [budget > 0
      ? { label: t.taxReform.gain, column: "budget" as const, value: budget, format: formatTotal }
      : { label: t.taxReform.cost, column: "cost" as const, value: -budget, format: formatTotal }]),
    ...average,
  ] : [
    ...(revenue === null ? [] : [{
      label: metadata.weighted ? words.tax : words.taxOfFile,
      column: "revenue" as const, value: revenue, format: formatTotal,
    }]),
    ...paymentsText(metadata.payments).map((line) => ({ ...line, value: data[line.column][first] ?? 0, format: formatTotal })),
    ...(budget === null ? [] : [{
      label: words.budget, column: "budget" as const, value: budget, format: signedTotal,
    }]),
    ...(entitled === null ? [] : [{
      label: t.voucher.entitled, column: "entitled_households" as const, value: entitled, format: formatCount,
    }]),
    ...average,
    ...(tenths.length > 1 ? [[sorted.lowest, tenths[0]] as const, [sorted.highest, tenths[tenths.length - 1]] as const] : []).map(
      ([which, row]) => ({
        label: words.oneTenth(Number(row.group), which),
        column: `mean_effect_d${Number(row.group)}` as const, value: row.effect, format: signed,
      }),
    ),
  ];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h2 className="text-sm font-semibold text-slate-900">{words.title}</h2>
        <div className="flex min-w-0 items-center gap-2">
          {metadata.group_columns.length > 0 ? (
            <>
              <label htmlFor={byId} className="text-xs text-slate-500">{words.by}</label>
              <Select id={byId} className="w-auto min-w-0 max-w-56" value={column} onChange={(event) => { setColumn(event.target.value); }}>
                <option value={TENTHS}>{words.tenthOfHouseholds}</option>
                {metadata.group_columns.map((option) => (
                  <option key={option.name} value={option.name}>{columnLabel(option)}</option>
                ))}
              </Select>
            </>
          ) : null}
          {years.length > 1 ? (
            <Select
              aria-label={words.year}
              className="w-24 shrink-0"
              value={String(year)}
              onChange={(event) => { setChosenYear(Number(event.target.value)); }}
            >
              {years.map((value) => <option key={value} value={value}>{value}</option>)}
            </Select>
          ) : <span className="text-xs text-slate-500">{year}</span>}
        </div>
      </div>

      {tenths.length > 1 ? (
        <p className="text-base text-slate-900">
          {whoPays(year, tenths, budget, words)} {sorted.whoIsWho(lowest, highest)}
        </p>
      ) : null}

      <p className="text-xs text-slate-700">{startingPoint(metadata, policies)}</p>

      {sameSize(tenths.map((row) => row.households)) ? null : (
        <p role="alert" className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">{words.uneven}</p>
      )}

      <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-[repeat(auto-fit,minmax(9rem,1fr))]">
        {figures.map(({ label, column: name, value, format }) => (
          <Figure key={label} label={label} value={format(value)} range={rangeText(rangeAt(name), format)} />
        ))}
        {reform ? ([
          [t.taxReform.winners, data.winners[first], data.mean_gain[first], 1],
          [t.taxReform.losers, data.losers[first], data.mean_loss[first], -1],
        ] as const).map(([label, count, mean, sign]) => (
          <Figure key={label} label={label} value={formatCount(count)} range={mean === null ? null : t.taxReform.onAverage(signed(sign * mean))} />
        )) : null}
      </div>

      {metadata.official_cost ? (
        <p className="text-xs text-slate-700">
          {words.official(formatPercent(Math.abs(metadata.official_cost.gap)), formatTotal(metadata.official_cost.amount, 2))}{" "}
          <Source text={metadata.official_cost.source} />
        </p>
      ) : onlyTax ? null : <p className="text-xs font-medium text-amber-800">{words.notVerified}</p>}
      {takeUp ? (
        <p className="text-xs text-slate-700">{say(takeUp.text)} (<Source text={takeUp.source} />)</p>
      ) : null}
      {metadata.energy_voucher?.precision ? <p className="text-xs text-amber-800">{say(metadata.energy_voucher.precision)}</p> : null}
      {metadata.energy_voucher && metadata.energy_voucher.failed_checks.length > 0 ? (
        <div className="text-xs text-amber-800">
          <p>{t.voucher.knownErrors}</p>
          <ul className="list-disc pl-4">
            {metadata.energy_voucher.failed_checks.map(({ name, obtained, published, ours, unit: measure }) => {
              const other = (ours ? t.voucher.calculated : t.voucher.published)(formatExact(published));
              return <li key={say(name)}>{t.voucher.knownError(say(name), formatExact(obtained), other, say(measure))}</li>;
            })}
          </ul>
        </div>
      ) : null}
      {reform ? <p className="text-xs text-slate-700">{t.taxReform.limits}</p> : null}

      <div className="rounded-lg border border-slate-200 bg-white p-3">
        <p className="text-xs text-slate-500">
          {words.chart(
            under,
            chosen ? words.byGroup(unit.toLowerCase()) : words.byTenth(sorted.fromTo(lowest, highest)),
          )}
        </p>
        {shown ? (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={shown} margin={{ top: 12, bottom: 0 }}>
                <CartesianGrid {...GRID_PROPS} vertical={false} />
                <XAxis
                  dataKey="group"
                  tick={AXIS_TICK}
                  tickLine={false}
                  axisLine={false}
                  {...(tilted ? { interval: 0, angle: -30, textAnchor: "end", height: 72, tickMargin: 8 } : {})}
                />
                <YAxis domain={fromZero(shown.map((row) => row.effect))} tick={AXIS_TICK} tickLine={false} axisLine={false} tickFormatter={signed} width={56} />
                <ReferenceLine y={0} stroke={AXIS_TICK.fill} />
                <Tooltip content={<GroupTooltip unit={unit} perOne={words.perHousehold} />} />
                <Bar dataKey="effect" maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false}>
                  {shown.map((row) => (
                    <Cell key={row.group} fill={row.effect < 0 ? RELATIVE_COLORS.negative : RELATIVE_COLORS.positive} />
                  ))}
                  {sensitivity && !chosen ? <ErrorBar dataKey="whiskers" width={6} strokeWidth={1.5} stroke={brand.slate800} isAnimationActive={false} /> : null}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : columnProblem ? (
          <p role="alert" className="py-4 text-xs text-red-700">{words.groupsNotShown(reasonOf(columnProblem))}</p>
        ) : (
          <p role="status" className="py-4 text-xs text-slate-500">{words.loadingGroups}</p>
        )}
        {values && byColumn?.warnings.map(say).map((warning) => (
          <p key={warning} className="mt-2 text-xs font-medium text-amber-800">{warning}</p>
        ))}
      </div>

      <p className="text-xs text-slate-500">
        {[
          sensitivity ? words.whatRange : noRange ? words.noRange(reasonOf(noRange)) : words.loadingRange,
          ...(chosen && sensitivity ? [words.noGroupRange] : []),
          words.averages(formatNumber(households), chosen !== undefined),
          sorted.note,
          words.leftOut,
          ...(metadata.population_name ? [words.population(say(metadata.population_name))] : []),
          ...(metadata.population_years.length > 0
            ? [words.estimates(metadata.population_years.join(", "), metadata.investment_decisions)]
            : []),
        ].join(" ")}
      </p>

      {metadata.investment_decisions ? <RunEquipment runId={runId} year={year} /> : null}

      <details className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
        <summary className="cursor-pointer font-medium text-slate-700">{words.figures(chosen !== undefined)}</summary>
        <table className="mt-2 w-full text-right tabular-nums">
          <thead className="text-slate-500">
            <tr>
              <th className="text-left font-medium">{unit}</th>
              <th className="font-medium">{words.households}</th>
              <th className="font-medium">{words.income(under)}</th>
              <th className="font-medium">{words.effect}</th>
              <th className="font-medium">{words.share}</th>
              {chosen ? null : <th className="font-medium">{words.range}</th>}
              {shares.map(({ label }) => <th key={label} className="pl-3 font-medium">{label}</th>)}
            </tr>
          </thead>
          <tbody>
            {shown?.map((row) => (
              <tr key={row.group} className="border-t border-slate-100">
                <td className="text-left">{row.group}</td>
                <td>{formatNumber(row.households)}</td>
                <td>{formatCurrency(row.income)}</td>
                <td>{signed(row.effect)}</td>
                <td>{row.income > 0 ? formatPercent(row.effect / row.income, { decimals: 2 }) : "—"}</td>
                {chosen ? null : <td>{row.range ? t.to(signed(row.range[0]), signed(row.range[1])) : "—"}</td>}
                {shares.map(({ label, counts }) => <td key={label}>{formatPercent(counts[row.at] / row.households)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </details>

      {sensitivity ? (
        <details className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
          <summary className="cursor-pointer font-medium text-slate-700">{words.whereRange}</summary>
          <table className="mt-2 w-full text-left">
            <thead className="text-slate-500">
              <tr>
                <th className="font-medium">{words.inYear(year)}</th>
                <th className="pl-3 font-medium">{words.lowest}</th>
                <th className="pl-3 font-medium">{words.highest}</th>
              </tr>
            </thead>
            <tbody>
              {figures.map(({ label, column: name, format }) => {
                const range = rangeAt(name);
                const inputs = name && endsOf(sensitivity, name, year);
                return range && inputs ? (
                  <tr key={label} className="border-t border-slate-100 align-top text-slate-700">
                    <th className="py-1 font-normal">{label}</th>
                    {inputs.map((input, i) => (
                      <td key={i} className="py-1 pl-3">
                        <span className="tabular-nums text-slate-900">{format(range[i])}</span>{t.colon}{input}
                      </td>
                    ))}
                  </tr>
                ) : null;
              })}
            </tbody>
          </table>
          <p className="mt-3 font-medium text-slate-700">{words.taxByInput}</p>
          <ul className="mt-1 space-y-1">
            {sensitivity.data.variant.map((variant, i) => (
              sensitivity.data.year[i] === year ? (
                <li key={variant} className="flex justify-between gap-4 border-t border-slate-100 pt-1">
                  <span className="text-slate-700">
                    {say(sensitivity.data.label[i])} <span className="text-slate-500">(<Source text={say(sensitivity.data.source[i])} />)</span>
                  </span>
                  <span className="shrink-0 tabular-nums">{
                    tax ? formatTotal(sensitivity.data.revenue[i])
                      : reform ? formatTotal(-sensitivity.data.budget[i])
                        : voucher ? formatCount(sensitivity.data.entitled_households[i] ?? 0) : signedTotal(sensitivity.data.budget[i])
                  }</span>
                </li>
              ) : null
            ))}
          </ul>
          <p className="mt-2 text-slate-500">{words.listed}</p>
        </details>
      ) : null}
    </div>
  );
}
