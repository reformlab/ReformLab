// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * One decision, option by option: how many choose it today, what it costs, and the same with the policies. An aid is
 * changed here in step 1, and only read in step 3. The figures come from the server.
 */

import type { ReactNode } from "react";

import { getGroupColumns } from "@/api/runs";
import type { Decision, DecisionOption, InvestmentParameter, Offer, OptionCost } from "@/api/types";
import { useOffers } from "@/components/decisions/useOffers";
import { ValueInput } from "@/components/decisions/ValueInput";
import { useAppState } from "@/contexts/AppContext";
import { useAboutPopulation } from "@/hooks/useAboutPopulation";
import { say, t } from "@/language";
import { cn } from "@/lib/utils";
import { columnsOf } from "@/utils/columns";
import { type AidChanges, amountBehind, amountIn, amountText, changeable, hasOtherGroups, optionText, PAYERS, withAmount } from "@/utils/decisions";
import { formatCount, formatCurrency, formatPercent } from "@/utils/formatters";

interface DecisionTableProps {
  decision: Decision;
  changes: AidChanges;
  /** Without it, the values are only read. */
  onChange?: (changes: AidChanges) => void;
}

/** A line of the table: a cost of an option, on average for those who can take it. For an aid, the value to change. */
interface CostLine {
  name: string;
  costOf: (cost: OptionCost) => number | null | undefined;
  /** What gives this cost. */
  parameter?: InvestmentParameter;
  aid?: boolean;
}

export function DecisionTable({ decision, changes, onChange }: DecisionTableProps) {
  const { populations } = useAppState();
  const { offers, populationId } = useOffers(decision);
  const population = populations.find(({ id }) => id === populationId);
  const about = useAboutPopulation(onChange ? populationId : "", getGroupColumns);

  function rowsOf({ values, aid }: DecisionOption, offer: Offer | undefined): CostLine[] {
    const today = offer?.today;
    const payers = PAYERS.filter((payer) => payer in aid || payer in (today?.aid ?? {}));
    return [
      ...(today?.price ? [{ name: t.decisions.price, costOf: (cost: OptionCost) => cost.price, parameter: amountBehind(values.price, decision) }] : []),
      ...payers.map((payer): CostLine => ({ name: t.decisions.aidOf[payer], costOf: (cost) => cost.aid[payer], parameter: amountBehind(aid[payer], decision), aid: true })),
      // Below zero, it is what is spared: a reader does not have to guess it
      ...(today?.bill ? [today.bill < 0
        ? { name: t.decisions.spared, costOf: (cost: OptionCost) => (cost.bill == null ? null : -cost.bill) }
        : { name: t.decisions.bill, costOf: (cost: OptionCost) => cost.bill }] : []),
    ];
  }

  // The aid is what a policy most often changes: the rest is apart, so that it does not hide it
  const inTable = new Set(decision.options.flatMap(({ aid }) => Object.values(aid)).filter((name) => amountBehind(name, decision)));
  const prices = new Set(decision.options.map(({ values }) => values.price));
  const others = changeable(decision).filter(({ name }) => !inTable.has(name) && (onChange || name in changes));

  const input = (parameter: InvestmentParameter, label: string, more: { price?: InvestmentParameter; signed?: boolean }) => (
    <>
      <ValueInput label={label} parameter={parameter} amount={amountIn(parameter, changes)} decision={decision} columns={columnsOf(about)}
        onChange={(amount) => { onChange?.(withAmount(changes, parameter, amount)); }} {...more} />
      {about && hasOtherGroups(amountIn(parameter, changes), decision, about) ? <p role="alert" className="text-amber-800">{t.decisions.otherGroups}</p> : null}
      {parameter.name in changes ? (
        <button type="button" className="mt-0.5 text-left text-blue-700 underline" aria-label={t.decisions.asToday(label)}
          onClick={() => { onChange?.(withAmount(changes, parameter, amountIn(parameter, {}))); }}>
          {t.policies.putBack(amountText(parameter, amountIn(parameter, {}), decision))}
        </button>
      ) : null}
    </>
  );

  return (
    <div className="space-y-2 text-xs">
      <table className="w-full table-fixed">
        <thead className="text-slate-600">
          <tr>
            <th className="w-[36%] text-left font-medium"><span className="sr-only">{t.decisions.option}</span></th>
            <th className="w-[20%] pr-2 text-right font-medium">{t.decisions.today}</th>
            <th className="px-1 text-left font-medium">{t.decisions.withPolicy}</th>
          </tr>
        </thead>
        {decision.options.map((option, i) => {
          // The server gives the options in the same order
          const offer = offers.length === decision.options.length ? offers[i] : undefined;
          const name = optionText(option);
          return (
            <tbody key={i} aria-label={name} className="border-t border-slate-200 align-top">
              <tr>
                <th scope="rowgroup" colSpan={3} className="pt-1.5 text-left font-normal text-slate-600">
                  <span className="font-medium text-slate-900">{name}</span>
                  {offer ? `${t.colon}${t.decisions.choose(formatPercent(offer.share, { decimals: offer.share < 0.1 ? 2 : 0 }))}` : null}
                </th>
              </tr>
              {rowsOf(option, offer).map(({ name: cost, costOf, parameter, aid }) => {
                const [today, then] = [offer?.today, offer?.with_policies].map((side) => (side ? formatCurrency(costOf(side)) : "—"));
                return (
                  <Row key={cost} label={cost} today={today} changed={parameter && parameter.name in changes}
                    then={aid && parameter && onChange ? input(parameter, `${name}, ${cost}`, { price: amountBehind(option.values.price, decision) }) : <span className="tabular-nums">{then}</span>} />
                );
              })}
            </tbody>
          );
        })}
      </table>

      {others.length > 0 ? (
        <details open={inTable.size === 0 || others.some(({ name }) => name in changes)}>
          <summary className="cursor-pointer font-medium text-slate-700">{t.decisions.otherValues(others.length)}</summary>
          <table className="mt-1 w-full table-fixed">
            <tbody className="align-top">
              {others.map((parameter) => (
                <Row key={parameter.name} label={say(parameter.label)} changed={parameter.name in changes}
                  today={amountText(parameter, amountIn(parameter, {}), decision)}
                  then={onChange ? input(parameter, say(parameter.label), { signed: !prices.has(parameter.name) }) : amountText(parameter, amountIn(parameter, changes), decision)} />
              ))}
            </tbody>
          </table>
        </details>
      ) : null}

      <p className="text-slate-600">
        {[
          ...(offers.length > 0 && population ? [t.decisions.whose(formatCount(offers[0].deciders), say(population.name))] : []),
          t.decisions.averages,
        ].join(" ")}
      </p>
    </div>
  );
}

function Row({ label, today, then, changed }: { label: ReactNode; today: string; then: ReactNode; changed?: boolean }) {
  return (
    <tr className={cn(changed && "bg-blue-50")}>
      <th scope="row" className="w-[36%] py-1 pr-1 text-left font-normal text-slate-700">{label}</th>
      <td className="w-[20%] px-1 py-1 text-right tabular-nums text-slate-900">{today}</td>
      <td className="px-1 py-1 text-slate-900">{then}</td>
    </tr>
  );
}
