// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Cars and heating systems of households in a run with investment decisions. */

import { Fragment, useEffect, useState } from "react";

import { getInvestment } from "@/api/indicators";
import type { Equipment, InvestmentResponse } from "@/api/types";
import { reasonOf } from "@/utils/errors";
import { formatNumber } from "@/utils/formatters";

const EQUIPMENT: Record<Equipment, string> = {
  electric_cars: "Electric cars, among cars owned",
  gas_homes: "Homes heated with gas",
  oil_homes: "Homes heated with oil or bottled gas",
};

const TENTHS = Array.from({ length: 10 }, (_, i) => i + 1);
const percent = (value: number) => `${formatNumber(value, { decimals: 2 })}%`;

export function RunEquipment({ runId, year }: { runId: string; year: number }) {
  const [equipment, setEquipment] = useState<InvestmentResponse | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    setEquipment(null);
    setProblem(null);
    getInvestment(runId)
      .then((response) => { if (current) setEquipment(response); })
      .catch((error: unknown) => { if (current) setProblem(reasonOf(error)); });
    return () => { current = false; };
  }, [runId]);

  if (problem) return <p className="text-xs text-slate-500">Cars and heating systems are not available: {problem}.</p>;
  if (!equipment) return <p role="status" className="text-xs text-slate-500">Loading cars and heating systems…</p>;

  const { data, metadata } = equipment;
  const rows = data.year.map((value, i) => ({ year: value, name: data.equipment[i], i }));
  const shown = rows.filter((row) => row.year === year);

  return (
    <div className="space-y-2 rounded-lg border border-slate-200 bg-white p-3 text-xs">
      <p className="text-sm font-semibold text-slate-900">Cars and heating systems on 1 January {year}</p>
      <table className="w-full text-right tabular-nums">
        <thead className="text-slate-500">
          <tr>
            <th className="text-left font-medium">Share</th>
            <th className="font-medium">Today&apos;s law</th>
            <th className="font-medium">This policy</th>
            <th className="font-medium">Range</th>
          </tr>
        </thead>
        <tbody>
          {shown.map(({ name, i }) => (
            <tr key={name} className="border-t border-slate-100">
              <td className="text-left">{EQUIPMENT[name]}</td>
              <td>{percent(data.current_law[i])}</td>
              <td>{percent(data.policies[i])}</td>
              <td>{percent(data.lowest[i])} to {percent(data.highest[i])}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-slate-500">
        Today&apos;s law is a carbon tax of €{metadata.current_law_rate} per tonne. What is bought in a year counts from the
        next 1 January. The range is the one of the policy, when one documented value changes at a time.
      </p>
      <details>
        <summary className="cursor-pointer font-medium text-slate-700">Every year</summary>
        <table className="mt-2 w-full text-right tabular-nums">
          <thead className="text-slate-500">
            <tr>
              <th className="text-left font-medium">Year</th>
              {Object.values(EQUIPMENT).map((label) => <th key={label} className="font-medium">{label}</th>)}
            </tr>
          </thead>
          <tbody>
            {[...new Set(data.year)].map((value) => (
              <tr key={value} className="border-t border-slate-100">
                <td className="text-left">{value}</td>
                {(Object.keys(EQUIPMENT) as Equipment[]).map((name) => {
                  const row = rows.find((other) => other.year === value && other.name === name);
                  return <td key={name}>{row ? percent(data.policies[row.i]) : "—"}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </details>
      <details>
        <summary className="cursor-pointer font-medium text-slate-700">By tenth of income</summary>
        <table className="mt-2 w-full text-right tabular-nums">
          <thead className="text-slate-500">
            <tr>
              <th rowSpan={2} className="text-left align-bottom font-medium">Tenth</th>
              {shown.map(({ name }) => <th key={name} colSpan={2} className="font-medium">{EQUIPMENT[name]}</th>)}
            </tr>
            <tr>
              {shown.map(({ name }) => (
                <Fragment key={name}><th className="font-medium">Today&apos;s law</th><th className="font-medium">This policy</th></Fragment>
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
      <details>
        <summary className="cursor-pointer font-medium text-slate-700">What this leaves out</summary>
        <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-700">
          {metadata.assumptions.map((assumption) => <li key={assumption}>{assumption}</li>)}
        </ul>
      </details>
    </div>
  );
}
