// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Cars and heating systems of households in a run with investment decisions. */

import { Fragment, useEffect, useState } from "react";

import { getInvestment } from "@/api/indicators";
import type { InvestmentResponse } from "@/api/types";
import { Parameter } from "@/components/decisions/Parameter";
import { say, t } from "@/language";
import { reasonOf } from "@/utils/errors";
import { formatNumber, formatPercent, formatRate } from "@/utils/formatters";

const TENTHS = Array.from({ length: 10 }, (_, i) => i + 1);
/** The server gives these shares in %. */
const percent = (value: number) => formatPercent(value / 100, { decimals: 2 });
/** A difference between two shares: 0.317 → "+0.32". */
const points = (value: number) => {
  const shown = Number(value.toFixed(2)) || 0; // never -0
  return `${shown > 0 ? "+" : ""}${formatNumber(shown, { decimals: 2 })}`;
};

/** `tax`: whether a carbon tax is among the policies. With an aid alone, what matters is what is chosen: this comes folded. */
export function RunEquipment({ runId, year, tax }: { runId: string; year: number; tax: boolean }) {
  const [equipment, setEquipment] = useState<InvestmentResponse | null>(null);
  const [problem, setProblem] = useState<unknown>(null);

  useEffect(() => {
    let current = true;
    setEquipment(null);
    setProblem(null);
    getInvestment(runId)
      .then((response) => { if (current) setEquipment(response); })
      .catch((error: unknown) => { if (current) setProblem(error); });
    return () => { current = false; };
  }, [runId]);

  if (problem) return <p className="text-xs text-slate-500">{t.equipment.notAvailable(reasonOf(problem))}</p>;
  if (!equipment) return <p role="status" className="text-xs text-slate-500">{t.equipment.loading}</p>;

  const { data, metadata } = equipment;
  const rows = data.year.map((value, i) => ({ year: value, name: data.equipment[i], i }));
  const shown = rows.filter((row) => row.year === year);
  const names = Object.keys(metadata.names);
  const nameOf = (name: string) => say(metadata.names[name]);

  return (
    <>
      <details open={tax} className="space-y-2 rounded-lg border border-slate-200 bg-white p-3 text-xs">
        <summary className="cursor-pointer font-semibold text-slate-900">{t.equipment.title(year)}</summary>
        <table className="w-full text-right tabular-nums">
          <thead className="text-slate-500">
            <tr>
              <th className="text-left font-medium">{t.equipment.share}</th>
              <th className="font-medium">{t.equipment.today}</th>
              <th className="font-medium">{t.equipment.policy}</th>
              <th className="font-medium">{t.effects.range}</th>
              <th className="font-medium">{t.equipment.effect}</th>
              <th className="font-medium">{t.effects.range}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map(({ name, i }) => (
              <tr key={name} className="border-t border-slate-100">
                <td className="text-left">{nameOf(name)}</td>
                <td>{percent(data.current_law[i])}</td>
                <td>{percent(data.policies[i])}</td>
                <td>{t.to(percent(data.lowest[i]), percent(data.highest[i]))}</td>
                <td>{points(data.effect[i])}</td>
                <td>{t.to(points(data.effect_lowest[i]), points(data.effect_highest[i]))}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {metadata.checks.map((check) => <p key={check.en} className="text-amber-700">{say(check)}</p>)}
        <p className="text-slate-500">{[...(tax ? [t.equipment.law(formatRate(metadata.current_law_rate))] : []), t.equipment.text].join(" ")}</p>
        {metadata.barriers.length ? (
          <section>
            <h4 className="font-semibold text-slate-700">{say(metadata.barriers[0].role)}</h4>
            <ul>{metadata.barriers.map((barrier) => <Parameter key={barrier.name} parameter={barrier} />)}</ul>
          </section>
        ) : null}
        <details>
          <summary className="cursor-pointer font-medium text-slate-700">{t.equipment.everyYear}</summary>
          <table className="mt-2 w-full text-right tabular-nums">
            <thead className="text-slate-500">
              <tr>
                <th className="text-left font-medium">{t.equipment.year}</th>
                {names.map((name) => <th key={name} className="font-medium">{nameOf(name)}</th>)}
              </tr>
            </thead>
            <tbody>
              {[...new Set(data.year)].map((value) => (
                <tr key={value} className="border-t border-slate-100">
                  <td className="text-left">{value}</td>
                  {names.map((name) => {
                    const row = rows.find((other) => other.year === value && other.name === name);
                    return <td key={name}>{row ? percent(data.policies[row.i]) : "—"}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </details>
        <details>
          <summary className="cursor-pointer font-medium text-slate-700">{t.equipment.byTenth}</summary>
          {metadata.by_group.map((warning) => <p key={warning.en} className="mt-2 text-amber-700">{say(warning)}</p>)}
          <table className="mt-2 w-full text-right tabular-nums">
            <thead className="text-slate-500">
              <tr>
                <th rowSpan={2} className="text-left align-bottom font-medium">{t.effects.tenth}</th>
                {shown.map(({ name }) => <th key={name} colSpan={2} className="pl-3 font-medium">{nameOf(name)}</th>)}
              </tr>
              <tr>
                {shown.map(({ name }) => (
                  <Fragment key={name}><th className="pl-3 font-medium">{t.equipment.today}</th><th className="pl-3 font-medium">{t.equipment.policy}</th></Fragment>
                ))}
              </tr>
            </thead>
            <tbody>
              {TENTHS.map((tenth) => (
                <tr key={tenth} className="border-t border-slate-100">
                  <td className="text-left">{tenth}</td>
                  {shown.map(({ name, i }) => (
                    <Fragment key={name}>
                      <td>{percent(data[`current_law_d${tenth}`][i])}</td>
                      <td>{percent(data[`policies_d${tenth}`][i])}</td>
                    </Fragment>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </details>
      <details className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
        <summary className="cursor-pointer font-medium text-slate-700">{t.equipment.leftOut}</summary>
        <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-700">
          {metadata.assumptions.map((assumption) => <li key={assumption.en}>{say(assumption)}</li>)}
        </ul>
      </details>
    </>
  );
}
