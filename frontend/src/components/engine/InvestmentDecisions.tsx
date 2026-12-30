// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Let households buy cars and heating systems, and show every value behind it with its source. */

import type { InvestmentDecisions as Description, InvestmentParameter } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { formatNumber } from "@/utils/formatters";
import { whyNoInvestment } from "@/utils/investment";

interface InvestmentDecisionsProps {
  /** What the population says, or null while it is unknown. */
  description: Description | null;
  hasPopulation: boolean;
  startYear: number;
  enabled: boolean;
  onChange: (enabled: boolean) => void;
}

/** With the decimals of the source, no more. */
const number = (value: number) => formatNumber(value, { decimals: String(value).split(".")[1]?.length ?? 0 });

function valueText({ value }: InvestmentParameter): string {
  if (typeof value === "number") return number(value);
  if (Array.isArray(value)) return `by tenth: ${value.map(number).join(" · ")}`;
  return Object.entries(value).map(([year, share]) => `${year}: ${number(share)}`).join(" · ");
}

/** A source in words, with its addresses as links. */
function Source({ text }: { text: string }) {
  return (
    <span className="break-words">
      {text.split(/(https?:\/\/[^\s,]+)/).map((part, i) => (
        i % 2 === 1
          ? <a key={part} href={part} target="_blank" rel="noreferrer" className="text-blue-700 underline">{new URL(part).hostname}</a>
          : part
      ))}
    </span>
  );
}

function Parameter({ parameter }: { parameter: InvestmentParameter }) {
  const { label, unit, source, assumption, tested_range: tested } = parameter;
  return (
    <li className="space-y-0.5 border-t border-slate-100 py-2">
      <p className="font-medium text-slate-700">
        {label} {assumption ? <Badge variant="warning" className="text-xs">assumption</Badge> : null}
      </p>
      <p className="tabular-nums text-slate-900">{valueText(parameter)} <span className="text-slate-500">({unit})</span></p>
      {tested ? <p className="tabular-nums text-slate-700">Range tested: from {number(tested[0])} to {number(tested[1])}</p> : null}
      {assumption && !tested ? <p className="text-slate-700">No range tested for this value.</p> : null}
      {assumption ? <p className="text-slate-700">{assumption}</p> : null}
      <p className="text-slate-500">Source: <Source text={source} /></p>
    </li>
  );
}

export function InvestmentDecisions({ description, hasPopulation, startYear, enabled, onChange }: InvestmentDecisionsProps) {
  const why = !hasPopulation
    ? "Choose a population first."
    : description ? whyNoInvestment(description, startYear) : null;
  const possible = description !== null && why === null;

  return (
    <section className="space-y-3">
      <h3 className="text-sm font-semibold text-slate-700">Investment decisions</h3>
      <div className="flex items-center gap-3">
        <input
          type="checkbox"
          id="investment-decisions"
          className="rounded border-slate-300"
          checked={enabled}
          disabled={!possible && !enabled}
          onChange={(e) => { onChange(e.target.checked); }}
        />
        <label htmlFor="investment-decisions" className="text-sm text-slate-700">
          Let households buy cars and heating systems over the years
        </label>
      </div>
      {why ? <p role={enabled ? "alert" : undefined} className={`text-xs ${enabled ? "text-red-600" : "text-slate-500"}`}>{why}</p> : null}
      <p className="text-xs text-slate-500">
        {enabled && possible
          ? "The energy taxed falls as electric cars and other heating systems spread. A carbon tax above or below today's changes what households choose at each purchase."
          : "Without them, households keep the car and the heating system of the population, whatever the year."}
      </p>
      {possible && description ? (
        <details className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
          <summary className="cursor-pointer font-medium text-slate-700">
            Values used and their sources ({description.parameters.length})
          </summary>
          <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-700">
            {description.assumptions.map((assumption) => <li key={assumption}>{assumption}</li>)}
          </ul>
          {[...new Set(description.parameters.map((parameter) => parameter.role))].map((role) => (
            <section key={role} className="mt-3">
              <h4 className="font-semibold text-slate-700">{role}</h4>
              <ul>
                {description.parameters
                  .filter((parameter) => parameter.role === role)
                  .map((parameter) => <Parameter key={parameter.name} parameter={parameter} />)}
              </ul>
            </section>
          ))}
        </details>
      ) : null}
    </section>
  );
}
