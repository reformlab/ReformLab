// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What a run changes for households, with the range given by the documented inputs. */

import { Fragment, useEffect, useState } from "react";
import { getEffects, getSensitivity } from "@/api/indicators";
import type { EffectsResponse, Policy, SensitivityResponse } from "@/api/types";
import {
  aidOf,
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
import { FIRST_CHOICE } from "@/components/simulation/views";
import { Source } from "@/components/population/Source";
import { Select } from "@/components/ui/select";
import { say, t } from "@/language";
import { reasonOf } from "@/utils/errors";
import { formatCount, formatExact, formatNumber, formatPercent, formatTotal } from "@/utils/formatters";
import { kindsOf } from "@/utils/policies";

/** One of the figures at the top. */
interface KeyFigure {
  label: string;
  /** What gives its range, or null when it has none. */
  column: RangeColumn | null;
  value: number;
  format: (value: number) => string;
}

/** `about` can be written on two lines, each kept whole. `warning` is what to know before reading the figure. */
function Figure({ label, value, about, warning }: { label: string; value: string; about: string | null; warning?: string | null }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 max-sm:last:odd:col-span-2">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="text-lg font-semibold text-slate-900">{value}</p>
      {about ? (
        <p className="text-xs text-slate-500">
          {about.split("\n").map((line, i) => <Fragment key={i}>{i > 0 ? " " : null}<span className="inline-block">{line}</span></Fragment>)}
        </p>
      ) : null}
      {warning ? <p className="text-xs text-amber-800">{warning}</p> : null}
    </div>
  );
}

interface RunEffectsProps {
  runId: string;
  policies: Policy[];
  /** What was simulated, on whom and when: it goes below the images of the charts. */
  source: string;
  /** Whether the population says what it is not good for. */
  limited: boolean;
}

export function RunEffects({ runId, policies, source, limited }: RunEffectsProps) {
  const [effects, setEffects] = useState<EffectsResponse | null>(null);
  const [sensitivity, setSensitivity] = useState<SensitivityResponse | null>(null);
  const [problem, setProblem] = useState<unknown>(null);
  const [noRange, setNoRange] = useState<unknown>(null);
  const [chosenYear, setChosenYear] = useState<number | null>(null);
  const looking = useState(FIRST_CHOICE);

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
  const { tax, voucher } = kindsOf(metadata.policy_types);
  const takeUp = metadata.energy_voucher?.take_up;
  const years = [...new Set(data.year)];
  const year = chosenYear !== null && years.includes(chosenYear) ? chosenYear : years[0];
  const first = data.year.indexOf(year);
  const ofYear = data.year.flatMap((value, i) => (value === year ? [{
    group: data.decile[i], households: data.households[i], effect: data.mean_effect[i], range: rangeOf(sensitivity, `mean_effect_d${data.decile[i]}`, year),
  }] : []));
  const everyone = ofYear.find((row) => row.group === 0);
  const tenths = ofYear.filter((row) => row.group !== 0);
  const sorted = t.sorted[metadata.tenths_by];
  const households = data.households[first];
  const [revenue, spending, entitled] = [data.revenue[first], data.spending[first], data.entitled?.[first] ?? null];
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
    ...(voucher && spending !== null ? [{ label: t.voucher.cost, column: "spending" as const, value: spending, format: formatTotal }] : []),
    ...(budget === null ? [] : [{
      label: words.budget, column: "budget" as const, value: budget, format: signedTotal,
    }]),
    ...(entitled === null ? [] : [{
      label: t.voucher.entitled, column: "entitled_households" as const, value: entitled, format: formatCount,
    }]),
    ...average,
  ];
  /** The first and the last tenth are read in the chart: the table of what gives a range has them too. */
  const ranged: KeyFigure[] = [
    ...figures,
    ...(!reform && tenths.length > 1 ? [[sorted.lowest, tenths[0]] as const, [sorted.highest, tenths[tenths.length - 1]] as const] : []).map(
      ([which, row]) => ({
        label: words.oneTenth(row.group, which),
        column: `mean_effect_d${row.group}` as const, value: row.effect, format: signed,
      }),
    ),
  ];

  const official = metadata.official_cost;
  const costs = rangeOf(sensitivity, "cost", year);
  const outside = official !== null && costs !== null && (official.amount < costs[0] || official.amount > costs[1]);

  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <h2 className="text-base text-slate-900">{tenths.length > 1 ? whoPays(year, tenths, budget, words) : words.title}</h2>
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

      {sameSize(tenths.map((row) => row.households)) ? null : (
        <p role="alert" className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">{words.uneven}</p>
      )}

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-[repeat(auto-fit,minmax(9rem,1fr))]">
        {figures.map(({ label, column: name, value, format }, i) => (
          <Figure
            key={label}
            label={label}
            value={format(value)}
            about={i === 0 && !sensitivity && !noRange ? words.loadingRange : rangeText(rangeAt(name), format)}
          />
        ))}
        {reform ? ([
          [t.taxReform.winners, data.winners[first], data.mean_gain[first], 1],
          [t.taxReform.losers, data.losers[first], data.mean_loss[first], -1],
        ] as const).map(([label, count, mean, sign]) => (
          <Figure
            key={label}
            label={label}
            value={formatCount(count)}
            about={mean === null ? null : t.taxReform.onAverage(signed(sign * mean))}
            warning={sign < 0 && count > 0 && official?.losers ? say(official.losers) : null}
          />
        )) : null}
      </div>

      {aidOf(data, first).map(({ payer, cost, lowest, highest, windfall, withdrawn }) => (
        <p key={payer} className="text-xs text-slate-700">
          {words.aid(payer, year, signedTotal(cost), t.range(signedTotal(lowest), signedTotal(highest)))}
          {windfall ? ` ${words.windfall(formatTotal(windfall))}` : null}
          {withdrawn ? ` ${words.withdrawn(formatTotal(withdrawn))}` : null}
          {windfall || withdrawn ? ` ${words.changedMind}` : null}
        </p>
      ))}

      {official ? (
        <p className="text-xs text-slate-700">
          {words.official(formatTotal(official.amount, 2), formatPercent(Math.abs(official.gap)), official.gap > 0, outside)}{" "}
          <Source text={official.source} />
        </p>
      ) : reform || voucher ? <p className="text-xs font-medium text-amber-800">{words.notVerified}</p> : null}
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

      <div className="rounded-lg border border-slate-200 bg-white p-3">
        <RunViews looking={looking} runs={[{ id: runId, label: "", metadata }]} years={years} year={year} source={source} rangeOf={(_, column, one) => rangeOf(sensitivity, column, one)} />
      </div>

      <p className="text-xs text-slate-700">
        {[
          startingPoint(metadata, policies),
          ...(noRange ? [words.noRange(reasonOf(noRange))] : []),
          ...(reform && limited ? [t.taxReform.limits] : []),
        ].join(" ")}
      </p>

      {metadata.investment_decisions ? <RunEquipment runId={runId} year={year} /> : null}

      <details className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
        <summary className="cursor-pointer font-medium text-slate-700">{words.howToRead}</summary>
        <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-700">
          {[
            ...(sensitivity ? [words.whatRange] : []),
            words.averages(formatNumber(households)),
            sorted.note,
            words.leftOut,
            ...(metadata.population_name ? [words.population(say(metadata.population_name))] : []),
            ...(metadata.population_years.length > 0
              ? [words.estimates(metadata.population_years.join(", "), metadata.investment_decisions)]
              : []),
          ].map((sentence) => <li key={sentence}>{sentence}</li>)}
        </ul>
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
              {ranged.map(({ label, column: name, format }) => {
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
                  <span className="shrink-0 tabular-nums">{tax || reform
                    ? formatTotal(reform ? -sensitivity.data.budget[i] : sensitivity.data.revenue[i])
                    : formatCount(sensitivity.data.entitled_households[i] ?? 0)}</span>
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
