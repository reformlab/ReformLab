// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** One thing to choose above a chart, with its name before it. Several of them stand side by side, or in two columns on a phone. */

import { useId } from "react";

import { Select } from "@/components/ui/select";

interface ChooseProps {
  label: string;
  value: string;
  options: { key: string; name: string }[];
  onChange: (value: string) => void;
}

export const CHOICES = "grid grid-cols-[auto_minmax(0,1fr)] items-center gap-2 sm:flex sm:gap-3";

export function Choose({ label, value, options, onChange }: ChooseProps) {
  const id = useId();
  return (
    <div className="contents sm:flex sm:min-w-0 sm:max-w-72 sm:flex-1 sm:items-center sm:gap-2">
      <label htmlFor={id} className="shrink-0 text-xs text-slate-500">{label}</label>
      <Select id={id} className="min-w-0 px-1" value={value} onChange={(event) => { onChange(event.target.value); }}>
        {options.map(({ key, name }) => <option key={key} value={key}>{name}</option>)}
      </Select>
    </div>
  );
}
