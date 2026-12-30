// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What a run changes for households, with the range given by the documented inputs. */

import { useEffect, useState } from "react";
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

import { getEffects, getSensitivity } from "@/api/indicators";
import type { EffectsResponse, SensitivityResponse } from "@/api/types";
import { AXIS_TICK, fromZero, GRID_PROPS, RELATIVE_COLORS } from "@/components/simulation/chart-theme";
import {
  COMPARISON_POINTS,
  money,
  type Range,
  rangeOf,
  rangeText,
  reasonOf,
  sameSize,
  signed,
  signedMoney,
  startingPoint,
  UNEVEN_TENTHS,
} from "@/components/simulation/effects";
import { RunEquipment } from "@/components/simulation/RunEquipment";
import { Select } from "@/components/ui/select";
import { brand } from "@/lib/brand-tokens";
import { formatCurrency, formatNumber } from "@/utils/formatters";

interface TenthRow {
  tenth: number;
  households: number;
  income: number;
  effect: number;
  range: Range | null;
  /** Distances from the bar to the ends of the range, as Recharts expects them. */
  whiskers: Range;
}

function Figure({ label, value, range }: { label: string; value: string; range: string | null }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="text-lg font-semibold text-slate-900">{value}</p>
      {range ? <p className="text-xs text-slate-500">{range}</p> : null}
    </div>
  );
}

function TenthTooltip({ active, payload }: { active?: boolean; payload?: { payload: TenthRow }[] }) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="rounded border border-slate-200 bg-white p-2 text-xs text-slate-700 shadow-sm">
      <p className="font-semibold">Tenth {row.tenth}</p>
      <p>{signed(row.effect)} per household and year</p>
      {row.range ? <p>from {signed(row.range[0])} to {signed(row.range[1])}</p> : null}
    </div>
  );
}

export function RunEffects({ runId }: { runId: string }) {
  const [effects, setEffects] = useState<EffectsResponse | null>(null);
  const [sensitivity, setSensitivity] = useState<SensitivityResponse | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [noRange, setNoRange] = useState<string | null>(null);
  const [chosenYear, setChosenYear] = useState<number | null>(null);

  useEffect(() => {
    let current = true;
    setEffects(null);
    setSensitivity(null);
    setProblem(null);
    setNoRange(null);
    getEffects(runId)
      .then((response) => { if (current) setEffects(response); })
      .catch((error: unknown) => { if (current) setProblem(reasonOf(error)); });
    getSensitivity(runId)
      .then((response) => { if (current) setSensitivity(response); })
      .catch((error: unknown) => { if (current) setNoRange(reasonOf(error)); });
    return () => { current = false; };
  }, [runId]);

  if (problem) {
    return <p className="text-xs text-slate-500">The effect on households is not available: {problem}.</p>;
  }
  if (!effects) {
    return <p role="status" className="text-xs text-slate-500">Loading the effect on households…</p>;
  }

  const { data, metadata } = effects;
  const years = [...new Set(data.year)];
  const year = chosenYear !== null && years.includes(chosenYear) ? chosenYear : years[0];
  const indexes = data.year.flatMap((value, i) => (value === year ? [i] : []));
  const rows: TenthRow[] = indexes.map((i) => {
    const effect = data.mean_effect[i];
    const range = rangeOf(sensitivity, `mean_effect_d${data.decile[i]}`, year);
    return {
      tenth: data.decile[i],
      households: data.households[i],
      income: data.mean_income[i],
      effect,
      range,
      whiskers: range ? [effect - range[0], range[1] - effect] : [0, 0],
    };
  });
  const everyone = rows.find((row) => row.tenth === 0);
  const tenths = rows.filter((row) => row.tenth > 0);
  const households = data.households[indexes[0]];
  const revenue = data.revenue[indexes[0]];
  const revenueRange = rangeOf(sensitivity, "revenue", year);
  const againstLaw = metadata.compared_with === "current_law";

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm font-semibold text-slate-900">Effect on household income</p>
        {years.length > 1 ? (
          <Select
            aria-label="Year shown"
            className="w-24"
            value={String(year)}
            onChange={(event) => { setChosenYear(Number(event.target.value)); }}
          >
            {years.map((value) => <option key={value} value={value}>{value}</option>)}
          </Select>
        ) : <span className="text-xs text-slate-500">{year}</span>}
      </div>

      <p className="text-xs text-slate-700">{startingPoint(metadata)}</p>

      {sameSize(tenths.map((row) => row.households)) ? null : (
        <p role="alert" className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">{UNEVEN_TENTHS}</p>
      )}

      <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-[repeat(auto-fit,minmax(9rem,1fr))]">
        {revenue !== null ? (
          <Figure
            label={metadata.weighted ? "Tax paid by households, before VAT" : "Tax paid by the households of the file, before VAT"}
            value={money(revenue)}
            range={rangeText(revenueRange, money)}
          />
        ) : null}
        {againstLaw && metadata.weighted ? (
          <Figure
            label="Change in the State budget, before VAT"
            value={signedMoney(data.budget[indexes[0]])}
            range={rangeText(rangeOf(sensitivity, "budget", year), signedMoney)}
          />
        ) : null}
        {everyone ? (
          <Figure label="All households, on average" value={signed(everyone.effect)} range={rangeText(everyone.range, signed)} />
        ) : null}
        {tenths.length > 1 ? (
          <>
            <Figure label="Tenth with the lowest incomes" value={signed(tenths[0].effect)} range={rangeText(tenths[0].range, signed)} />
            <Figure label="Tenth with the highest incomes" value={signed(tenths[tenths.length - 1].effect)} range={rangeText(tenths[tenths.length - 1].range, signed)} />
          </>
        ) : null}
      </div>

      <div className="rounded-lg border border-slate-200 bg-white p-3">
        <p className="text-xs text-slate-500">
          Income with this policy minus income under {COMPARISON_POINTS[metadata.compared_with]}, in euros per
          household and year, from the tenth of households with the lowest incomes (1) to the tenth with the
          highest (10)
        </p>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={tenths} margin={{ top: 12, bottom: 0 }}>
              <CartesianGrid {...GRID_PROPS} vertical={false} />
              <XAxis dataKey="tenth" tick={AXIS_TICK} tickLine={false} axisLine={false} />
              <YAxis domain={fromZero(tenths.map((row) => row.effect))} tick={AXIS_TICK} tickLine={false} axisLine={false} tickFormatter={signed} width={56} />
              <ReferenceLine y={0} stroke={AXIS_TICK.fill} />
              <Tooltip content={<TenthTooltip />} />
              <Bar dataKey="effect" maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false}>
                {tenths.map((row) => (
                  <Cell key={row.tenth} fill={row.effect < 0 ? RELATIVE_COLORS.negative : RELATIVE_COLORS.positive} />
                ))}
                {sensitivity ? <ErrorBar dataKey="whiskers" width={6} strokeWidth={1.5} stroke={brand.slate800} isAnimationActive={false} /> : null}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <p className="text-xs text-slate-500">
        {sensitivity
          ? "The range runs from the lowest to the highest result when one documented input changes at a time. It is not a confidence interval."
          : noRange ? `No uncertainty range: ${noRange}.` : "Loading the uncertainty range…"}
        {" "}Averages of {formatNumber(households)} households: they hide winners and losers within a tenth.
        {" "}VAT on the tax is not counted, nor the tax paid by firms and administrations.
        {metadata.population_name ? ` Population: ${metadata.population_name}.` : ""}
        {metadata.population_years.length > 0
          ? ` ${metadata.investment_decisions ? "Incomes, distances driven and needs for heating" : "Incomes and energy use"} are estimates for ${metadata.population_years.join(", ")}, whatever the year simulated: the range does not cover what changed since.`
          : ""}
      </p>

      {metadata.investment_decisions ? <RunEquipment runId={runId} year={year} /> : null}

      <details className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
        <summary className="cursor-pointer font-medium text-slate-700">Figures by tenth</summary>
        <table className="mt-2 w-full text-right tabular-nums">
          <thead className="text-slate-500">
            <tr>
              <th className="text-left font-medium">Tenth</th>
              <th className="font-medium">Households</th>
              <th className="font-medium">Income under {COMPARISON_POINTS[metadata.compared_with]}</th>
              <th className="font-medium">Effect</th>
              <th className="font-medium">Share of income</th>
              <th className="font-medium">Range</th>
            </tr>
          </thead>
          <tbody>
            {tenths.map((row) => (
              <tr key={row.tenth} className="border-t border-slate-100">
                <td className="text-left">{row.tenth}</td>
                <td>{formatNumber(row.households)}</td>
                <td>{formatCurrency(row.income)}</td>
                <td>{signed(row.effect)}</td>
                <td>{row.income > 0 ? `${formatNumber((row.effect / row.income) * 100, { decimals: 2 })}%` : "—"}</td>
                <td>{row.range ? `${signed(row.range[0])} to ${signed(row.range[1])}` : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>

      {sensitivity ? (
        <details className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
          <summary className="cursor-pointer font-medium text-slate-700">Where the range comes from</summary>
          <ul className="mt-2 space-y-1">
            {sensitivity.data.variant.map((variant, i) => (
              sensitivity.data.year[i] === year ? (
                <li key={variant} className="flex justify-between gap-4 border-t border-slate-100 pt-1">
                  <span className="text-slate-700">
                    {sensitivity.data.label[i]} <span className="text-slate-500">({sensitivity.data.source[i]})</span>
                  </span>
                  <span className="shrink-0 tabular-nums">{money(sensitivity.data.revenue[i])}</span>
                </li>
              ) : null
            ))}
          </ul>
          <p className="mt-2 text-slate-500">
            Tax paid by households with each input. S1, S2… are listed in the population step, under Sources and checks.
          </p>
        </details>
      ) : null}
    </div>
  );
}
