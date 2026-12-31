// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** A value behind what households decide, with its source and its range. */

import type { Decision, InvestmentParameter } from "@/api/types";
import { Source } from "@/components/population/Source";
import { Badge } from "@/components/ui/badge";
import { say, t } from "@/language";
import { formatExact } from "@/utils/formatters";
import { wordOf, wordsBy } from "@/utils/decisions";

function valueText({ value, by }: InvestmentParameter, decision?: Decision): string {
  const text = (number: number | null) => formatExact(number ?? 0);
  if (Array.isArray(value)) return t.investment.byTenth(value.map(text).join(" · "));
  if (value === null || typeof value === "number") return text(value);
  return Object.entries(value).map(([key, amount]) => `${wordOf(key, wordsBy(by, decision))}${t.colon}${text(amount)}`).join(" · ");
}

/** `decision` says the groups in words. */
export function Parameter({ parameter, decision }: { parameter: InvestmentParameter; decision?: Decision }) {
  const { label, unit, source, assumption, tested_range: tested } = parameter;
  return (
    <li className="space-y-0.5 border-t border-slate-100 py-2">
      <p className="font-medium text-slate-700">
        {say(label)} {assumption ? <Badge variant="warning" className="text-xs">{t.investment.assumption}</Badge> : null}
      </p>
      <p className="tabular-nums text-slate-900">{valueText(parameter, decision)} <span className="text-slate-500">({say(unit)})</span></p>
      {tested ? <p className="tabular-nums text-slate-700">{t.investment.tested(formatExact(tested[0]), formatExact(tested[1]))}</p> : null}
      {assumption && !tested ? <p className="text-slate-700">{t.investment.notTested}</p> : null}
      {assumption ? <p className="text-slate-700">{say(assumption)}</p> : null}
      <p className="text-slate-500">{t.source}{t.colon}<Source text={say(source)} /></p>
    </li>
  );
}
