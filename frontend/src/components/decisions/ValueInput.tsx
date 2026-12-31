// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** One value of a decision, in euros, in % of a price or in its own unit, the same for all households or not. */

import type { Amount, Decision, InvestmentParameter } from "@/api/types";
import { AmountByGroup } from "@/components/decisions/AmountByGroup";
import { Select } from "@/components/ui/select";
import { t } from "@/language";
import { classesOf, type Column } from "@/utils/columns";
import { mapped, signOf, unitText } from "@/utils/decisions";

interface ValueInputProps {
  label: string;
  parameter: InvestmentParameter;
  amount: Required<Amount>;
  /** For the classes that it makes of households. */
  decision: Pick<Decision, "classes" | "words">;
  /** Those of the population. */
  columns: Column[];
  /** The price that it can be a share of. */
  price?: InvestmentParameter;
  /** Whether it can be below zero, such as what is earned each year. */
  signed?: boolean;
  onChange: (amount: Required<Amount>) => void;
}

export function ValueInput({ label, parameter, amount, decision, columns, price, signed, onChange }: ValueInputProps) {
  const { value, by, percent_of } = amount;
  const sign = signOf(parameter, percent_of);
  return (
    <AmountByGroup label={label} value={value} by={by} columns={[...classesOf(decision), ...columns]} sign={sign ?? undefined} signed={signed}
      onChange={(next, column) => { onChange({ ...amount, value: next, by: column }); }}
      unit={price ? (
        <Select
          className="h-7 w-auto max-w-full px-1 text-xs"
          aria-label={t.decisions.unitOf(label)}
          value={percent_of ?? ""}
          // 1,000 euros are not 1,000 % of the price: the number has to be typed again
          onChange={(event) => { onChange({ ...amount, value: mapped(value, () => null), percent_of: event.target.value || null }); }}
        >
          <option value="">€</option>
          <option value={price.name}>{t.decisions.ofPrice}</option>
        </Select>
      ) : <span className="text-slate-600">{sign ?? unitText(parameter)}</span>}
    />
  );
}
