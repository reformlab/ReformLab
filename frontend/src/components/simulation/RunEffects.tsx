// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What a run changes for households, with the range given by the documented inputs. */

import { useEffect, useState } from "react";
import { getEffects, getSensitivity } from "@/api/indicators";
import type { EffectsResponse, Policy, SensitivityResponse } from "@/api/types";
import {
  endsOf,
  paymentsText,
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
import { Figure, FIGURES } from "@/components/simulation/Figure";
import { RunChoices } from "@/components/simulation/RunChoices";
import { RunEquipment } from "@/components/simulation/RunEquipment";
import { RunViews } from "@/components/simulation/RunViews";
import { FIRST_CHOICE } from "@/components/simulation/views";
import { Source } from "@/components/population/Source";
import { Select } from "@/components/ui/select";
import { say, t, textsOf } from "@/language";
import { uncapital } from "@/utils/decisions";
import { reasonOf } from "@/utils/errors";
import { formatCount, formatExact, formatNumber, formatPercent, formatTotal } from "@/utils/formatters";
import { kindsOf, onlyAids } from "@/utils/policies";

/** One of the figures at the top. */
interface KeyFigure {
  label: string;
  column: RangeColumn;
  value: number;
  format: (value: number) => string;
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
  const aids = onlyAids([metadata]);
  const { tax, onlyTax, voucher } = kindsOf(metadata.policy_types);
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
  const [revenue, entitled] = [data.revenue[first], data.entitled?.[first] ?? null];
  const budget = metadata.compared_with !== "none" && metadata.weighted ? data.budget[first] : null;
  /** Those who claim an aid are not said when they are all of those who can. */
  const counted = metadata.counts
    .map(({ column, name }) => ({ column, name, value: (data as Record<string, (number | null)[]>)[column][first] ?? 0 }))
    .filter(({ value }, i, all) => i === 0 || value !== all[i - 1].value);
  const average: KeyFigure[] = everyone
    ? [{ label: words.everyone, column: "mean_effect_d0", value: everyone.effect, format: signed }]
    : [];
  const figures: KeyFigure[] = aids ? (
    budget === null ? [] : metadata.aid_paid_by.buyers ? [{ label: words.budget, column: "budget", value: budget, format: signedTotal }]
      : metadata.aid_paid_by.state ? [{ label: t.choices.cost.state(year), column: "cost", value: -budget, format: formatTotal }] : []
  ) : reform ? [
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
    ...counted.map(({ column, name, value }) => ({
      label: `${textsOf(metadata.unit).rules.households} ${uncapital(say(name))}`,
      column: column as RangeColumn, value, format: formatCount,
    })),
    ...(entitled === null ? [] : [{
      label: t.voucher.entitled, column: "entitled_households" as const, value: entitled, format: formatCount,
    }]),
    ...average,
  ];
  /** The first and the last tenth are read in the chart: the table of what gives a range has them too. */
  const ranged: KeyFigure[] = [
    ...figures,
    ...(!reform && !aids && tenths.length > 1 ? [[sorted.lowest, tenths[0]] as const, [sorted.highest, tenths[tenths.length - 1]] as const] : []).map(
      ([which, row]) => ({
        label: words.oneTenth(row.group, which),
        column: `mean_effect_d${row.group}` as const, value: row.effect, format: signed,
      }),
    ),
  ];

  const official = metadata.official_cost;
  const costs = rangeOf(sensitivity, "cost", year);
  const outside = official !== null && costs !== null && (official.amount < costs[0] || official.amount > costs[1]);

  const choices = metadata.investment_decisions
    ? <RunChoices runs={[{ id: runId, label: "", metadata }]} years={years} year={year} source={source} />
    : null;

  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <h2 className="text-base text-slate-900">{aids ? t.choices.ofAids(year, "buyers" in metadata.aid_paid_by) : tenths.length > 1 ? whoPays(year, tenths, budget, words) : words.title}</h2>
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

      {aids || sameSize(tenths.map((row) => row.households)) ? null : (
        <p role="alert" className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">{words.uneven}</p>
      )}

      {aids && !metadata.aid_paid_by.buyers ? null : <div className={FIGURES}>
        {figures.map(({ label, column: name, value, format }, i) => (
          <Figure
            key={label}
            label={label}
            value={format(value)}
            about={i === 0 && !sensitivity && !noRange ? words.loadingRange : rangeText(rangeOf(sensitivity, name, year), format)}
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
      </div>}

      {official ? (
        <p className="text-xs text-slate-700">
          {words.official(formatTotal(official.amount, 2), formatPercent(Math.abs(official.gap)), official.gap > 0, outside)}{" "}
          <Source text={official.source} />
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

      {aids ? choices : null}
      <div className="rounded-lg border border-slate-200 bg-white p-3">
        <RunViews looking={looking} runs={[{ id: runId, label: "", metadata }]} years={years} year={year} source={source} rangeOf={(_, column, one) => rangeOf(sensitivity, column, one)} />
      </div>

      <p className="text-xs text-slate-700">
        {[
          startingPoint(metadata, policies),
          ...(Object.keys(metadata.aid_paid_by).length > 0 ? [t.choices.notIncome] : []),
          ...(noRange ? [words.noRange(reasonOf(noRange))] : []),
          ...(reform && limited ? [t.taxReform.limits] : []),
        ].join(" ")}
      </p>

      {aids ? null : choices}
      {metadata.investment_decisions ? <RunEquipment runId={runId} year={year} tax={tax} /> : null}

      <details className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
        <summary className="cursor-pointer font-medium text-slate-700">{words.howToRead}</summary>
        <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-700">
          {[
            ...(sensitivity ? [words.whatRange] : []),
            ...(aids ? [] : [words.averages(formatNumber(households))]),
            sorted.note,
            ...(aids ? [] : [words.leftOut]),
            ...(metadata.population_name ? [words.population(say(metadata.population_name))] : []),
            ...(metadata.population_years.length > 0
              ? [words.estimates(metadata.population_years.join(", "), metadata.investment_decisions)]
              : []),
          ].map((sentence) => <li key={sentence}>{sentence}</li>)}
        </ul>
      </details>

      {sensitivity && ranged.length > 0 ? (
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
                const range = rangeOf(sensitivity, name, year);
                const inputs = endsOf(sensitivity, name, year);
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
              sensitivity.data.year[i] === year && (!aids || variant === "central" || formatTotal(sensitivity.data.budget[i]) !== formatTotal(budget ?? 0)) ? (
                <li key={variant} className="flex justify-between gap-4 border-t border-slate-100 pt-1">
                  <span className="text-slate-700">
                    {say(sensitivity.data.label[i])} <span className="text-slate-500">(<Source text={say(sensitivity.data.source[i])} />)</span>
                  </span>
                  <span className="shrink-0 tabular-nums">{
                    tax ? formatTotal(sensitivity.data.revenue[i] ?? 0)
                      : reform || aids ? formatTotal(-sensitivity.data.budget[i])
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
