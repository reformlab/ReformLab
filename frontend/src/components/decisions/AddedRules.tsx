// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What a policy adds to one option of a decision, an aid of the State or a tax: how much, and for whom. */

import { Conditions } from "@/components/decisions/Conditions";
import { NumberEditor, type Terms } from "@/components/rules/NumberEditor";
import { t } from "@/language";
import type { Column } from "@/utils/columns";
import type { AddedRule } from "@/utils/decisions";

export function AddedRules({ label, rule: { amount, who }, terms, columns, onChange }: {
  label: string;
  rule: AddedRule;
  terms: Terms;
  /** Those that a condition can read. */
  columns: Column[];
  onChange: (rule: AddedRule | null) => void;
}) {
  return (
    <div className="space-y-1">
      <NumberEditor label={label} number={amount} terms={terms} unit="€" onChange={(next) => { onChange({ amount: next, who }); }} />
      <Conditions condition={who} columns={columns} terms={terms} own={[]} label={label} empty={t.decisions.forAllBuyers} onChange={(next) => { onChange({ amount, who: next }); }} />
      <button type="button" className="text-left text-blue-700 underline" aria-label={t.rules.remove(label)} onClick={() => { onChange(null); }}>{t.policies.remove}</button>
    </div>
  );
}
