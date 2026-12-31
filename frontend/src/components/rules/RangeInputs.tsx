// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The lowest and the highest that a number can be: the results show what they change. */

import { NumberInput } from "@/components/ui/number-input";
import { t } from "@/language";
import { type End, rangeEnd, type Ranged, withRangeEnd } from "@/utils/written-decision";

export function RangeInputs<Some extends Ranged>({ of, name, label, signed, onChange }: {
  /** What has the number: a decision, or the rules of a policy. */
  of: Some;
  name: string;
  label: string;
  signed?: boolean;
  onChange: (next: Some) => void;
}) {
  const end = (which: End, title: string) => (
    <NumberInput label={t.editor.range(label, title)} optional signed={signed} className="w-16" value={rangeEnd(of, name, which)}
      onChange={(number) => { onChange(withRangeEnd(of, name, which, number)); }} />
  );
  return (
    <span className="flex flex-wrap items-center gap-1 text-slate-600">
      {t.editor.rangeFrom} {end("low", t.editor.lowest)} {t.editor.rangeTo} {end("high", t.editor.highest)}
    </span>
  );
}
