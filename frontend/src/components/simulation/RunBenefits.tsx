// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What a reform changes in each family benefit, and what a population is known to get wrong on a policy. */

import type { EffectsResponse, RecipeCheck } from "@/api/types";
import { signedTotal } from "@/components/simulation/effects";
import { say, t } from "@/language";
import { formatExact, formatPercent, formatTotal } from "@/utils/formatters";

/** The figures that this population does not find again, next to those published. */
export function KnownErrors({ title, checks }: { title: string; checks: RecipeCheck[] }) {
  if (checks.length === 0) return null;
  return (
    <div className="text-xs text-amber-800">
      <p>{title}</p>
      <ul className="list-disc pl-4">
        {checks.map(({ name, obtained, published, ours, unit }) => {
          const other = (ours ? t.voucher.calculated : t.voucher.published)(formatExact(published));
          return <li key={say(name)}>{t.voucher.knownError(say(name), formatExact(obtained), other, say(unit))}</li>;
        })}
      </ul>
    </div>
  );
}

/** "+€1.8 M (+14.2%)". */
function changeText(by_law: number, with_policy: number): string {
  const change = with_policy - by_law;
  if (by_law === 0 || change === 0) return signedTotal(change);
  return `${signedTotal(change)} (${change > 0 ? "+" : ""}${formatPercent(change / by_law, { decimals: 1 })})`;
}

/** Each benefit in a year, with the law and with the reform: the first figures can be compared with published ones. */
export function RunBenefits({ about }: { about: NonNullable<EffectsResponse["metadata"]["family_benefits"]> }) {
  return (
    <>
      <table className="w-full rounded-lg border border-slate-200 bg-white text-left text-xs">
        <caption className="pb-1 text-left text-slate-700">{t.benefits.each}</caption>
        <thead className="text-slate-500">
          <tr>
            {[t.benefits.benefit, t.benefits.byLaw, t.benefits.withReform, t.benefits.change].map((name, i) => (
              <th key={name} className={`px-3 py-1 font-medium ${i > 0 ? "text-right" : ""}`}>{name}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {about.benefits.map(({ name, by_law, with_policy }) => (
            <tr key={say(name)} className="border-t border-slate-100 text-slate-700">
              <th className="px-3 py-1 font-normal">{say(name)}</th>
              {[formatTotal(by_law), formatTotal(with_policy), changeText(by_law, with_policy)].map((text, i) => (
                <td key={i} className="px-3 py-1 text-right tabular-nums">{text}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-xs text-amber-800">{about.gap ? say(about.gap) : t.benefits.notVerified}</p>
      <KnownErrors title={t.benefits.knownErrors} checks={about.failed_checks} />
      <p className="text-xs text-slate-700">{say(about.known_errors)}</p>
    </>
  );
}
