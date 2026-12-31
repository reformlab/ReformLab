// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** A short list to choose from. The choices with a `group` come after the others, under its title. */

import { Select } from "@/components/ui/select";
import { cn } from "@/lib/utils";

export interface Choice {
  key: string;
  name: string;
  group?: string;
}

export function Choices({ label, value, choices, narrow, className, onChange }: {
  label: string;
  value: string;
  choices: Choice[];
  /** Only its arrow is shown. */
  narrow?: boolean;
  className?: string;
  onChange: (key: string) => void;
}) {
  const option = ({ key, name }: Choice) => <option key={key} value={key}>{name}</option>;
  const groups = [...new Set(choices.flatMap(({ group }) => group ?? []))];
  return (
    <Select className={cn("h-7 min-w-0 max-w-full px-1 text-xs", narrow ? "w-6" : "w-auto", className)} aria-label={label} value={value} onChange={(event) => { onChange(event.target.value); }}>
      {choices.filter(({ group }) => group === undefined).map(option)}
      {groups.map((group) => <optgroup key={group} label={group}>{choices.filter((choice) => choice.group === group).map(option)}</optgroup>)}
    </Select>
  );
}
