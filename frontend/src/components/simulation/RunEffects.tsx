// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What a run changes for households, with the range given by the documented inputs. */

import { useEffect, useState } from "react";
import { getEffects, getSensitivity } from "@/api/indicators";
import type { EffectsResponse, Policy, SensitivityResponse } from "@/api/types";
import {
  endsOf,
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
import { RunViews } from "@/components/simulation/RunViews";
import { Source } from "@/components/population/Source";
import { Select } from "@/components/ui/select";
import { say, t } from "@/language";
import { reasonOf } from "@/utils/errors";
import { formatCount, formatNumber, formatPercent, formatTotal } from "@/utils/formatters";

/** One of the figures at the top. */
interface KeyFigure {
  label: string;
  column: RangeColumn;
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

/** `source` says what was simulated, on whom and when: it goes below the images of the charts. */
export function RunEffects({ runId, policies, source }: { runId: string; policies: Policy[]; source: string }) {
  const [effects, setEffects] = useState<EffectsResponse | null>(null);
  const [sensitivity, setSensitivity] = useState<SensitivityResponse | null>(null);
  const [problem, setProblem] = useState<unknown>(null);
  const [noRange, setNoRange] = useState<unknown>(null);
  const [chosenYear, setChosenYear] = useState<number | null>(null);

  useEffect(() => {
    let current = true;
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

  if (problem) {
    return <p className="text-xs text-slate-500">{t.effects.notAvailable(reasonOf(problem))}</p>;
  }
  if (!effects) {
    return <p role="status" className="text-xs text-slate-500">{t.effects.loading}</p>;
  }

  const { data, metadata } = effects;
  const words = wordsOf(metadata);
  const reform = metadata.compared_with === "tax_law";
  const years = [...new Set(data.year)];
  const year = chosenYear !== null && years.includes(chosenYear) ? chosenYear : years[0];
  const first = data.year.indexOf(year);
  const ofYear = data.year.flatMap((value, i) => (value === year ? [{
    group: data.decile[i], households: data.households[i], effect: data.mean_effect[i], range: rangeOf(sensitivity, `mean_effect_d${data.decile[i]}`, year),
  }] : []));
  const everyone = ofYear.find((row) => row.group === 0);
  const tenths = ofYear.filter((row) => row.group !== 0);
  // A small population does not have all ten
  const [lowest, highest] = [tenths[0]?.group, tenths[tenths.length - 1]?.group];
  const sorted = t.sorted[metadata.tenths_by];
  const households = data.households[first];
  const revenue = data.revenue[first];
  const budget = metadata.compared_with !== "no_carbon_tax" && metadata.weighted ? data.budget[first] : null;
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
    ...(budget === null ? [] : [{
      label: words.budget, column: "budget" as const, value: budget, format: signedTotal,
    }]),
    ...average,
    ...(tenths.length > 1 ? [[sorted.lowest, tenths[0]] as const, [sorted.highest, tenths[tenths.length - 1]] as const] : []).map(
      ([which, row]) => ({
        label: words.oneTenth(row.group, which),
        column: `mean_effect_d${row.group}` as const, value: row.effect, format: signed,
      }),
    ),
  ];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h2 className="text-sm font-semibold text-slate-900">{words.title}</h2>
        {years.length > 1 ? (
          <Select
            aria-label={words.year}
            className="w-24"
            value={String(year)}
            onChange={(event) => { setChosenYear(Number(event.target.value)); }}
          >
            {years.map((value) => <option key={value} value={value}>{value}</option>)}
          </Select>
        ) : <span className="text-xs text-slate-500">{year}</span>}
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

      <div className="grid grid-cols-2 gap-2 xl:grid-cols-[repeat(auto-fit,minmax(9rem,1fr))]">
        {figures.map(({ label, column: name, value, format }) => (
          <Figure key={name} label={label} value={format(value)} range={rangeText(rangeOf(sensitivity, name, year), format)} />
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
      ) : reform ? <p className="text-xs font-medium text-amber-800">{words.notVerified}</p> : null}
      {reform ? <p className="text-xs text-slate-700">{t.taxReform.limits}</p> : null}

      <div className="rounded-lg border border-slate-200 bg-white p-3">
        <RunViews runs={[{ id: runId, label: "", metadata }]} years={years} year={year} source={source} rangeOf={(_, column, one) => rangeOf(sensitivity, column, one)} />
      </div>

      <p className="text-xs text-slate-500">
        {[
          sensitivity ? words.whatRange : noRange ? words.noRange(reasonOf(noRange)) : words.loadingRange,
          words.averages(formatNumber(households)),
          sorted.note,
          words.leftOut,
          ...(metadata.population_name ? [words.population(say(metadata.population_name))] : []),
          ...(metadata.population_years.length > 0
            ? [words.estimates(metadata.population_years.join(", "), metadata.investment_decisions)]
            : []),
        ].join(" ")}
      </p>

      {metadata.investment_decisions ? <RunEquipment runId={runId} year={year} /> : null}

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
                const range = rangeOf(sensitivity, name, year);
                const inputs = endsOf(sensitivity, name, year);
                return range && inputs ? (
                  <tr key={name} className="border-t border-slate-100 align-top text-slate-700">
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
                  <span className="shrink-0 tabular-nums">{formatTotal(reform ? -sensitivity.data.budget[i] : sensitivity.data.revenue[i])}</span>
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
