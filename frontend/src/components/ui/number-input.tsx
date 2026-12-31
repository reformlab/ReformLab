// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** A number that a person types, "44,6" and "1 000" included. It gives null when it cannot be read, and says why. */

import { useId, useState } from "react";

import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { formatTyped } from "@/utils/formatters";
import { readRate } from "@/utils/read-rate";

interface NumberInputProps {
  /** Needed when a label points to it. Else `label` names it. */
  id?: string;
  label?: string;
  /** Null when it cannot be read. Undefined when there is none, which only an `optional` one can be. */
  value: number | null | undefined;
  optional?: boolean;
  /** A sign that can be typed with the number: the other one is refused. */
  unit?: "€" | "%";
  /** Below zero too. */
  signed?: boolean;
  /** What is wrong with a number that can be read. */
  problem?: string | null;
  describedBy?: string;
  className?: string;
  onChange: (value: number | null | undefined) => void;
}

export function NumberInput({ id, label, value, unit, signed, optional, problem = null, describedBy, className, onChange }: NumberInputProps) {
  const own = useId();
  // What is being typed, such as "11,": shown as long as it does not contradict the value
  const [typed, setTyped] = useState<string | null>(null);
  const read = (text: string) => readRate(text, unit, signed);
  const numberOf = (text: string) => {
    const found = read(text);
    return typeof found === "number" ? found : optional && text.trim() === "" ? undefined : null;
  };

  const text = typed !== null && numberOf(typed) === value ? typed : value == null ? "" : formatTyped(value);
  const why = value === null ? String(read(text)) : problem;
  return (
    <>
      <Input
        id={id}
        aria-label={label}
        inputMode="decimal"
        className={cn("h-7 w-24 text-right text-xs tabular-nums", why && "border-red-400", className)}
        value={text}
        aria-invalid={why !== null}
        aria-describedby={[describedBy, why ? `${own}-problem` : null].filter(Boolean).join(" ") || undefined}
        onChange={(event) => { setTyped(event.target.value); onChange(numberOf(event.target.value)); }}
      />
      {why ? <p id={`${own}-problem`} role="alert" className="order-last basis-full text-red-600">{why}</p> : null}
    </>
  );
}
