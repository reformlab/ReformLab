// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What each family receives and pays, before and after the change of the law, and what these figures are worth. */

import { Fragment } from "react";
import { Download } from "lucide-react";

import type { FamiliesForm } from "@/api/families";
import { Button } from "@/components/ui/button";
import { say, t } from "@/language";
import { cn } from "@/lib/utils";
import { amountOf, type Answered, DISPOSABLE, familyText, fileOf, isChanged, linesShown, nameOf } from "@/utils/families";
import { formatCurrency } from "@/utils/formatters";
import { listText } from "@/utils/policies";
import { saveCsv } from "@/utils/save-file";

const CELL = "whitespace-nowrap pl-3";

/** To the cent, as official amounts are: the lines then add up to the disposable income. */
const cents = (value: number): string => formatCurrency(value, { decimals: 2 });

export function FamiliesTable({ form, found }: { form: FamiliesForm; found: Answered }) {
  const { asked: { families }, answer: { described, not_compared } } = found;
  const changed = isChanged(described);
  const shown = linesShown(form, described);
  const gaps = shown.flatMap((name) => { const { gap } = form.lines[name]; return gap ? [{ name, gap }] : []; });
  /** The disposable income is as sure as the least sure of its lines, a zero included. */
  const isMarked = (name: string, { lines }: { lines: string[] }): boolean => (name === DISPOSABLE ? lines.length > 0 : lines.includes(name));

  return (
    <section aria-label={t.families.title} className="space-y-3 text-xs text-slate-700">
      <div className="overflow-x-auto">
        <table className="w-full text-right tabular-nums">
          <thead className="align-bottom text-slate-600">
            <tr>
              <th className="pr-3 text-left font-medium">{t.families.perMonth}</th>
              {families.map((family, rank) => (
                <th key={rank} scope="colgroup" colSpan={changed ? 3 : 1} className="min-w-32 pb-1 pl-3 font-normal">
                  <span className="block font-medium text-slate-900">{t.families.family(rank + 1)}</span>
                  {familyText(family)}
                </th>
              ))}
            </tr>
            {changed ? (
              <tr>
                <td />
                {families.map((_, rank) => (
                  <Fragment key={rank}>
                    {[t.families.inForce, t.families.changed, t.families.difference].map((name) => <th key={name} className="pl-3 font-normal">{name}</th>)}
                  </Fragment>
                ))}
              </tr>
            ) : null}
          </thead>
          <tbody>
            {[...shown, DISPOSABLE].map((name) => (
              <tr key={name} className={cn("border-t border-slate-100", name === DISPOSABLE && "border-slate-300 font-semibold text-slate-900")}>
                <th scope="row" className={cn("pr-3 text-left", name === DISPOSABLE ? "font-semibold" : "font-normal")}>{nameOf(form, name)}</th>
                {families.map((_, rank) => {
                  const before = amountOf(described, name, rank);
                  const after = changed ? amountOf(described, name, rank, true) : before;
                  return (
                    <Fragment key={rank}>
                      <td className={CELL}>
                        {cents(before)}
                        <span className="inline-block w-2 text-left text-amber-800">{isMarked(name, not_compared[rank]) ? "*" : null}</span>
                      </td>
                      {changed ? (
                        <>
                          <td className={CELL}>{cents(after)}</td>
                          <td className={cn(CELL, "text-slate-900")}>{after - before >= 0.005 ? "+" : ""}{cents(after - before)}</td>
                        </>
                      ) : null}
                    </Fragment>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <ul className="space-y-1">
        {not_compared.map(({ because }, rank) => (
          <li key={rank} className={because.length > 0 ? "text-amber-800" : "text-emerald-800"}>
            {because.length > 0 ? t.families.notComparedFor(rank + 1, listText(because.map(say))) : t.families.verified(rank + 1)}
          </li>
        ))}
        {changed ? <li className="text-amber-800">{t.families.changeNotVerified}</li> : null}
      </ul>
      {gaps.length > 0 ? (
        <div>
          <p className="font-medium">{t.families.gaps}</p>
          <ul className="list-disc space-y-1 pl-4">
            {gaps.map(({ name, gap }) => <li key={name}>{nameOf(form, name)}{t.colon}{say(gap)}.</li>)}
          </ul>
        </div>
      ) : null}
      <Button variant="outline" size="sm" onClick={() => { saveCsv(fileOf(form, found), "reformlab-families"); }}>
        <Download className="h-3.5 w-3.5" aria-hidden />{t.families.file}
      </Button>
    </section>
  );
}
