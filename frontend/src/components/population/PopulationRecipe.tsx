// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** How a population was made: its checks against published figures, assumptions, steps and sources. */

import type { ReactNode } from "react";

import type { PopulationDetail, RecipeAssumption, RecipeCheck, RecipeSource } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { formatExact, formatNumber, formatPercent } from "@/utils/formatters";
import { valueText } from "@/utils/population";
import { PopulationWarnings } from "./PopulationWarnings";
import { Source } from "./Source";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h3 className="text-sm font-semibold text-slate-800">{title}</h3>
      {children}
    </section>
  );
}

function Check({ check }: { check: RecipeCheck }) {
  const { name, obtained, published, unit, source, tolerance, passed, explanation } = check;
  const gap = published === 0 ? null : obtained / published - 1;
  // One decimal more than the published figure: rounded alike, 1.88 against 2.1 would hide the gap
  const decimals = Math.min((String(published).split(".")[1]?.length ?? 0) + 1, 4);
  return (
    <>
      <tr className="border-t border-slate-100 align-top">
        <td className="py-2 pr-4 text-slate-800">{name}</td>
        <td className="whitespace-nowrap py-2 pr-4 text-right tabular-nums">{formatNumber(obtained, { decimals })}</td>
        <td className="whitespace-nowrap py-2 pr-4 text-right tabular-nums">{formatExact(published)}</td>
        <td className="whitespace-nowrap py-2 pr-4">{unit}</td>
        <td className="whitespace-nowrap py-2 pr-4 text-right tabular-nums">
          {gap === null ? "" : `${gap > 0 ? "+" : ""}${formatPercent(gap, { decimals: 1 })}`}
        </td>
        <td className="whitespace-nowrap py-2 pr-4 text-right tabular-nums">
          {tolerance === null ? "" : `±${formatPercent(tolerance)}`}
        </td>
        <td className="py-2 pr-4"><Badge variant={passed ? "success" : "destructive"}>{passed ? "Passes" : "Fails"}</Badge></td>
        <td className="py-2"><Source text={source} /></td>
      </tr>
      {explanation ? <tr><td colSpan={8} className="max-w-xl pb-2 text-slate-600">{explanation}</td></tr> : null}
    </>
  );
}

function Assumption({ assumption: { label, value, unit, range, source, assumption } }: { assumption: RecipeAssumption }) {
  return (
    <li className="space-y-0.5 border-t border-slate-100 py-2">
      <p className="font-medium text-slate-800">{label}</p>
      <p className="tabular-nums text-slate-900">
        {valueText(value)} {unit ? <span className="text-slate-600">({unit})</span> : null}
      </p>
      <p className="text-slate-700">{range ? `Other plausible values: ${valueText(range)}` : "No range is given for this value."}</p>
      {assumption ? <p className="text-slate-700">{assumption}</p> : null}
      <p className="text-slate-600">
        {source ? <>Source: <Source text={source} /></> : "No public source gives this value."}
      </p>
    </li>
  );
}

function SourceItem({ source: { id, title, url, file, sha256, published, downloaded, licence } }: { source: RecipeSource }) {
  const facts = [
    published && `Published: ${published}`,
    downloaded && `read: ${downloaded}`,
    licence && `licence: ${licence}`,
  ].filter(Boolean).join(", ");
  return (
    <li className="space-y-0.5 border-t border-slate-100 py-2">
      <p>
        <span className="font-medium text-slate-800">{id}</span>{" "}
        <a href={url} target="_blank" rel="noreferrer" className="text-blue-700 underline">{title}</a>
      </p>
      {facts ? <p className="text-slate-600"><Source text={facts} /></p> : null}
      {file ? (
        <p className="break-all text-slate-600">
          <a href={file} target="_blank" rel="noreferrer" className="text-blue-700 underline">Exact file used</a>
          {sha256 ? `, fingerprint (SHA-256) ${sha256}` : null}
        </p>
      ) : null}
    </li>
  );
}

export function PopulationRecipe({ population }: { population: PopulationDetail }) {
  const { origin, description, warnings, checks, assumptions, steps, sources } = population;
  if (origin === "uploaded") {
    return (
      <div className="space-y-4 p-6 text-xs">
        <p className="text-sm text-slate-700">
          This is a file that you sent. ReformLab checked its format. It does not know where its figures come from.
        </p>
        <PopulationWarnings warnings={warnings} />
      </div>
    );
  }
  const failed = checks.filter((check) => !check.passed).length;
  return (
    <div className="space-y-6 p-6 text-xs">
      <p className="max-w-3xl text-sm text-slate-700">{description}</p>
      <PopulationWarnings warnings={warnings} />

      <Section title="Checks against published figures">
        {checks.length === 0 ? <p>This population has not been compared with a published figure.</p> : (
          <>
            <p className="text-slate-700">
              {checks.length - failed} of {checks.length} pass.
              {failed > 0 ? " Do not rely on this population for the figures that fail." : null}
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-slate-700">
                <thead>
                  <tr className="text-left text-slate-600">
                    <th className="pb-1 pr-4 font-medium">Figure</th>
                    <th className="pb-1 pr-4 text-right font-medium">This population</th>
                    <th className="pb-1 pr-4 text-right font-medium">Published</th>
                    <th className="pb-1 pr-4 font-medium">Unit</th>
                    <th className="pb-1 pr-4 text-right font-medium">Gap</th>
                    <th className="pb-1 pr-4 text-right font-medium">Accepted</th>
                    <th className="pb-1 pr-4 font-medium">Result</th>
                    <th className="pb-1 font-medium">Source</th>
                  </tr>
                </thead>
                <tbody>{checks.map((check) => <Check key={check.name} check={check} />)}</tbody>
              </table>
            </div>
          </>
        )}
      </Section>

      <Section title="Assumptions">
        {assumptions.length === 0 ? <p>No assumption is recorded for this population.</p> : (
          <ul>{assumptions.map((assumption) => <Assumption key={assumption.name} assumption={assumption} />)}</ul>
        )}
      </Section>

      <Section title="How it was made">
        {steps.length === 0 ? <p>The steps are not recorded for this population.</p> : (
          <ol className="list-decimal space-y-2 pl-4">
            {steps.map((step, i) => (
              <li key={i}>
                <p className="text-slate-700"><span className="font-medium text-slate-800">{step.method}.</span> {step.description}</p>
                {step.counts && Object.keys(step.counts).length > 0 ? <p className="tabular-nums text-slate-600">{valueText(step.counts)}</p> : null}
                {step.seed === null ? null : <p className="text-slate-600">Random draw started from {step.seed}, so it always gives the same result.</p>}
              </li>
            ))}
          </ol>
        )}
      </Section>

      <Section title="Sources">
        {sources.length === 0 ? <p>No source is recorded for this population.</p> : (
          <ul>{sources.map((source) => <SourceItem key={source.id} source={source} />)}</ul>
        )}
      </Section>
    </div>
  );
}
