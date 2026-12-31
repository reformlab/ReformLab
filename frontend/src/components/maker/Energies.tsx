// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the households burn: who burns each energy, and how much. */

import { Trash2 } from "lucide-react";

import type { TableColumn } from "@/api/types";
import { Conditions } from "@/components/decisions/Conditions";
import { NumberField } from "@/components/maker/NumberField";
import { Select } from "@/components/ui/select";
import { say, t } from "@/language";
import type { Condition } from "@/utils/written-decision";
import {
  amountName, amountsOf, columnsOf, conditionColumns, howGiven, type Inputs, isNumber, nameOf, numberNamed, withAmount, withNumber, withoutAmount,
} from "@/utils/written-population";

interface EnergiesProps {
  inputs: Inputs;
  columns: TableColumn[];
  onChange: (inputs: Inputs) => void;
  /** Give a table with its mean. */
  onTable: () => void;
}

/** "gas" alone is written as the list of one value, which the boxes to tick show. */
const asLists = (when: Condition = {}): Condition =>
  Object.fromEntries(Object.entries(when).map(([column, wanted]) => [column, typeof wanted === "object" ? wanted : [wanted]]));

export function Energies({ inputs, columns, onChange, onTable }: EnergiesProps) {
  const { description } = inputs;
  const given = columnsOf(description);
  const conditions = conditionColumns(inputs, columns);
  const others = columns.filter(({ name, energy }) => energy && !given.includes(name));
  return (
    <div className="space-y-3 text-xs text-slate-700">
      {amountsOf(description).map((step) => {
        const column = amountName(step);
        const name = nameOf(description, column, columns);
        const how = howGiven(step);
        const number = numberNamed(description, how === "total" ? step.total : step.by);
        const [per = ""] = step.multiply ?? [];
        const give = (by: "total" | "each", multiply: string) => { onChange(withAmount(inputs, column, { by, ...(multiply ? { multiply } : {}) }, columns)); };
        return (
          <fieldset key={column} className="min-w-0 space-y-2 rounded border border-slate-200 px-3 pb-3 pt-1">
            <legend className="flex items-center gap-1 px-1 text-sm font-medium text-slate-900">
              {name}
              <button type="button" aria-label={t.maker.energy.remove(name)} onClick={() => { onChange(withoutAmount(inputs, column)); }}><Trash2 className="h-3.5 w-3.5 text-red-600" /></button>
            </legend>
            <div className="grid grid-cols-[minmax(0,1fr)] gap-x-3 gap-y-1 sm:grid-cols-[12rem_minmax(0,1fr)]">
              <p className="pt-1 font-medium text-slate-900">{t.maker.energy.who}</p>
              <Conditions condition={asLists(step.when)} columns={conditions.filter((one) => one.name !== column)} own={[]} label={name} empty={t.maker.energy.everybody}
                onChange={(when) => { onChange(withAmount(inputs, column, { when }, columns)); }} />
            </div>
            {how === null ? <p>{t.maker.energy.asInFile} <code className="break-all">{JSON.stringify(step)}</code></p> : (
              <div className="grid grid-cols-[minmax(0,1fr)] gap-x-3 gap-y-1 sm:grid-cols-[12rem_minmax(0,1fr)]">
                <p className="pt-1 font-medium text-slate-900">{t.maker.energy.howMuch}</p>
                <div className="flex flex-wrap items-center gap-2">
                  <Select aria-label={`${t.maker.energy.howMuch}${t.colon}${name}`} className="h-7 w-auto max-w-full text-xs" value={how}
                    onChange={(event) => { if (event.target.value === "means") onTable(); else give(event.target.value as "total" | "each", per); }}>
                    <option value="means">{t.maker.energy.means}</option>
                    <option value="total">{t.maker.energy.total}</option>
                    <option value="each">{t.maker.energy.each}</option>
                  </Select>
                  {how === "means" ? <span className="font-mono">{step.means?.join(", ")}</span> : (
                    <Select aria-label={`${t.maker.energy.inProportion}${t.colon}${name}`} className="h-7 w-auto max-w-full text-xs" value={per} onChange={(event) => { give(how, event.target.value); }}>
                      <option value="">{how === "total" ? t.maker.energy.sameForAll : t.maker.energy.eachHousehold}</option>
                      {given.filter((other) => other !== column && isNumber(inputs, other)).map((other) => (
                        <option key={other} value={other}>{(how === "total" ? t.maker.energy.asTheir : t.maker.energy.eachOf)(nameOf(description, other, columns))}</option>
                      ))}
                    </Select>
                  )}
                </div>
              </div>
            )}
            {how !== null && how !== "means" && number ? <NumberField number={number} onChange={(change) => { onChange(withNumber(inputs, number.name, change)); }} /> : null}
          </fieldset>
        );
      })}
      {others.length > 0 ? (
        <Select aria-label={t.maker.energy.add} className="h-8 w-auto max-w-full text-xs" value="" onChange={(event) => { onChange(withAmount(inputs, event.target.value, { by: "total" }, columns)); }}>
          <option value="">{t.maker.energy.add}…</option>
          {others.map(({ name, label }) => <option key={name} value={name}>{say(label)}</option>)}
        </Select>
      ) : null}
    </div>
  );
}
