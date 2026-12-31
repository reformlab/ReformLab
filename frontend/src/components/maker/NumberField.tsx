// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** A number of a population to make, with its range and its source. */

import { SourcedValue } from "@/components/decisions/SourcedValue";
import { NumberInput } from "@/components/ui/number-input";
import { both, say, t } from "@/language";
import { formatExact } from "@/utils/formatters";
import type { End } from "@/utils/written-decision";
import type { WrittenNumber } from "@/utils/written-population";

/** From here on, the zeros are counted with difficulty. */
const LARGE = 100_000;

interface NumberFieldProps {
  number: WrittenNumber;
  /** Below zero too. */
  signed?: boolean;
  onChange: (change: Partial<WrittenNumber>) => void;
}

export function NumberField({ number, signed, onChange }: NumberFieldProps) {
  const { value, range, source, assumption } = number;
  const [low, high] = Array.isArray(range) ? range : [undefined, undefined];
  const label = say(number.label);
  const rangeEnd = (end: End, limit: number | null | undefined) => { onChange({ range: end === "low" ? [limit, high] : [low, limit] }); };
  return (
    <SourcedValue
      label={label}
      range={{ of: (end) => (end === "low" ? low : high), signed, onChange: rangeEnd }}
      source={assumption ?? source ?? ""}
      needsRange={assumption !== undefined && low === undefined && high === undefined}
      onSource={(words) => { onChange(assumption !== undefined && words !== "" ? { assumption: words } : { source: words, assumption: undefined }); }}
      onNoSource={() => { onChange({ source: undefined, assumption: both(() => t.editor.noSource) }); }}
    >
      <span className="flex flex-wrap items-center gap-1">
        {/* The source of the old number does not hold for the new one */}
        <NumberInput label={label} value={value} signed={signed} className="w-28"
          onChange={(next = null) => { onChange({ value: next, ...(assumption === undefined && next !== value ? { source: "" } : {}) }); }} />
        <span className="text-slate-600">{value !== null && value >= LARGE ? t.maker.inFull(formatExact(value), say(number.unit)) : say(number.unit)}</span>
      </span>
      {Array.isArray(range) ? null : <span className="pt-1 text-slate-600">{t.maker.rangeInWords(say(range))}</span>}
    </SourcedValue>
  );
}
