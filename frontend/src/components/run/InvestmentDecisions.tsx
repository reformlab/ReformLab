// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Let households buy cars and heating systems, and show every value behind it with its source. */

import type { InvestmentDecisions as Description, InvestmentParameter } from "@/api/types";
import { Source } from "@/components/population/Source";
import { Badge } from "@/components/ui/badge";
import { say, t } from "@/language";
import { formatExact } from "@/utils/formatters";
import { whyNoInvestment } from "@/utils/investment";

interface InvestmentDecisionsProps {
  /** What the population says, or null while it is unknown. */
  description: Description | null;
  hasPopulation: boolean;
  startYear: number;
  enabled: boolean;
  onChange: (enabled: boolean) => void;
}

function valueText({ value }: InvestmentParameter, words: Description["words"]): string {
  if (typeof value === "number") return formatExact(value);
  if (Array.isArray(value)) return t.investment.byTenth(value.map(formatExact).join(" · "));
  const named = (key: string) => (key in words ? say(words[key]) : key); // A year stays as it is
  return Object.entries(value).map(([key, amount]) => `${named(key)}${t.colon}${formatExact(amount)}`).join(" · ");
}

export function Parameter({ parameter, words = {} }: { parameter: InvestmentParameter; words?: Description["words"] }) {
  const { label, unit, source, assumption, tested_range: tested } = parameter;
  return (
    <li className="space-y-0.5 border-t border-slate-100 py-2">
      <p className="font-medium text-slate-700">
        {say(label)} {assumption ? <Badge variant="warning" className="text-xs">{t.investment.assumption}</Badge> : null}
      </p>
      <p className="tabular-nums text-slate-900">{valueText(parameter, words)} <span className="text-slate-500">({say(unit)})</span></p>
      {tested ? <p className="tabular-nums text-slate-700">{t.investment.tested(formatExact(tested[0]), formatExact(tested[1]))}</p> : null}
      {assumption && !tested ? <p className="text-slate-700">{t.investment.notTested}</p> : null}
      {assumption ? <p className="text-slate-700">{say(assumption)}</p> : null}
      <p className="text-slate-500">{t.source}{t.colon}<Source text={say(source)} /></p>
    </li>
  );
}

export function InvestmentDecisions({ description, hasPopulation, startYear, enabled, onChange }: InvestmentDecisionsProps) {
  const why = !hasPopulation
    ? t.firstAPopulation
    : description ? whyNoInvestment(description, startYear) : null;
  const possible = description !== null && why === null;

  return (
    <section className="space-y-3">
      <h3 className="text-sm font-semibold text-slate-700">{t.investment.title}</h3>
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
          {t.investment.choice}
        </label>
      </div>
      {why ? <p role={enabled ? "alert" : undefined} className={`text-xs ${enabled ? "text-red-600" : "text-slate-500"}`}>{why}</p> : null}
      <p className="text-xs text-slate-500">
        {enabled && possible ? t.investment.on : t.investment.off}
      </p>
      {possible && description ? (
        <details className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
          <summary className="cursor-pointer font-medium text-slate-700">
            {t.investment.values(description.parameters.length)}
          </summary>
          <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-700">
            {description.assumptions.map((assumption) => <li key={assumption.en}>{say(assumption)}</li>)}
          </ul>
          {[...new Set(description.parameters.map((parameter) => say(parameter.role)))].map((role) => (
            <section key={role} className="mt-3">
              <h4 className="font-semibold text-slate-700">{role}</h4>
              <ul>
                {description.parameters
                  .filter((parameter) => say(parameter.role) === role)
                  .map((parameter) => <Parameter key={parameter.name} parameter={parameter} words={description.words} />)}
              </ul>
            </section>
          ))}
        </details>
      ) : null}
    </section>
  );
}
