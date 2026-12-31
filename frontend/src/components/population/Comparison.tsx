// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** How good a population is: each figure of its tables next to what its households give, and what goes with what. */

import type { Closeness, ComparedTable, LinkedPair } from "@/api/types";
import { say, t } from "@/language";
import { formatExact, formatNumber } from "@/utils/formatters";

/** A table in % can add up to 99.9: it is not said. */
const ROUNDED = 0.1;
const isFar = (gap: number | null, within: number): boolean => gap !== null && Math.abs(gap) > within;

function Table({ table: { table, about, gives, used, lines, absent }, within }: { table: ComparedTable; within: number }) {
  const compared = lines.filter(({ gap }) => gap !== null);
  const far = compared.filter(({ gap }) => isFar(gap, within)).length;
  const decimals = { decimals: 1 };
  const isBroughtTo100 = lines.some(({ published, in_percent }) => in_percent !== null && Math.abs(in_percent - published) > ROUNDED);
  const sum = formatExact(Number(lines.reduce((all, { published }) => all + published, 0).toPrecision(12)));
  return (
    <details className="border-t border-slate-100 py-2">
      <summary className="cursor-pointer text-slate-700">
        <span className="font-medium text-slate-900">{say(about)}</span>
        {" "}<span className="font-mono">{table}</span>{t.colon}
        <span className={far > 0 ? "font-medium text-amber-800" : ""}>{t.compared.close(compared.length - far, compared.length)}</span>
        {used ? null : ` ${t.compared.aside}`}
      </summary>
      {absent.length > 0 ? <p className="text-amber-800">{t.compared.absent(absent.map(say).join(", "))}</p> : null}
      {isBroughtTo100 ? <p className="text-slate-600">{gives === "count" ? t.compared.broughtTo100(sum) : t.compared.groupsTo100}</p> : null}
      <div className="overflow-x-auto">
        <table className="mt-1 w-full max-w-3xl">
          <caption className="pb-1 text-left text-slate-600">{t.compared.gives[gives]}</caption>
          <thead>
            <tr className="text-left text-slate-600">
              <th className="pb-1 pr-4 font-medium">{t.compared.households}</th>
              <th className="pb-1 pr-4 text-right font-medium">{t.compared.published}</th>
              {isBroughtTo100 ? <th className="pb-1 pr-4 text-right font-medium">{t.compared.inPercent}</th> : null}
              <th className="pb-1 pr-4 text-right font-medium">{t.recipe.obtained}</th>
              <th className="pb-1 text-right font-medium">{gives === "mean" ? t.compared.gapPercent : t.compared.gapPoints}</th>
            </tr>
          </thead>
          <tbody>
            {lines.map(({ case: households, published, in_percent, obtained, gap }) => (
              <tr key={households.en} className="border-t border-slate-100">
                <td className="py-0.5 pr-4">{say(households)}</td>
                <td className="py-0.5 pr-4 text-right tabular-nums">{formatExact(published)}</td>
                {isBroughtTo100 ? <td className="py-0.5 pr-4 text-right tabular-nums">{in_percent === null ? "" : formatNumber(in_percent, decimals)}</td> : null}
                <td className="py-0.5 pr-4 text-right tabular-nums">{obtained === null ? t.compared.nobody : formatNumber(obtained, decimals)}</td>
                <td className={`py-0.5 text-right tabular-nums ${isFar(gap, within) ? "font-semibold text-amber-800" : ""}`}>
                  {gap === null ? "" : formatNumber(gap, decimals)}{isFar(gap, within) ? ` (${t.compared.far})` : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

/** First the whole in one line, then each table. */
export function Comparison({ tables, closeness }: { tables: ComparedTable[]; closeness: Closeness[] }) {
  return (
    <>
      <ul className="space-y-1 text-sm text-slate-800">
        {closeness.map(({ used, close, compared, within }) => (
          <li key={String(used)}>{(used ? t.compared.ofUsed : t.compared.ofAside)(close, compared, formatExact(within))}</li>
        ))}
      </ul>
      <div className="mt-2">
        {tables.map((table) => <Table key={`${table.table} ${String(table.used)}`} table={table} within={closeness[0]?.within ?? 0} />)}
      </div>
    </>
  );
}

/** What goes with what, by what is known of it. `name` says a column in words. */
export function Pairs({ pairs, name }: { pairs: LinkedPair[]; name: (column: string) => string }) {
  return (
    <dl className="space-y-1">
      {(["seen", "estimated", "assumed", "apart"] as const).map((known) => {
        const some = pairs.filter((pair) => pair.known === known);
        return some.length === 0 ? null : (
          <div key={known}>
            <dt className="inline font-medium text-slate-900">{t.compared.known[known]}</dt>{t.colon}
            <dd className="inline text-slate-700">
              {some.map(({ columns: [one, other], strength }) => `${t.compared.pair(name(one), name(other))}${strength === null ? "" : ` (${formatExact(strength)})`}`).join(", ")}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
