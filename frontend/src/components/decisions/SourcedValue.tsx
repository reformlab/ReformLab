// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** A value that a user gives: its number or numbers, its range, and where it comes from. */

import type { ReactNode } from "react";

import { Input } from "@/components/ui/input";
import { NumberInput } from "@/components/ui/number-input";
import { say, t, type Written } from "@/language";
import { cn } from "@/lib/utils";
import type { End } from "@/utils/written-decision";

interface SourcedValueProps {
  label: string;
  /** The boxes of the value. */
  children: ReactNode;
  /** Its two ends, for a value that is the same for all. */
  range?: { of: (end: End) => number | null | undefined; signed?: boolean; onChange: (end: End, number: number | null | undefined) => void };
  /** Where it was read, or why it is supposed. */
  source: Written;
  /** A supposed value without its range changes the results, and nothing says by how much. */
  needsRange: boolean;
  onSource: (source: string) => void;
  onNoSource: () => void;
}

export function SourcedValue({ label, children, range, source, needsRange, onSource, onNoSource }: SourcedValueProps) {
  const empty = say(source) === "";
  const end = (which: End, title: string) => (
    <NumberInput label={t.editor.range(label, title)} optional signed={range?.signed} className="w-24" value={range?.of(which)}
      onChange={(number) => { range?.onChange(which, number); }} />
  );
  return (
    <div className="grid grid-cols-1 gap-x-3 gap-y-1 sm:grid-cols-[12rem_minmax(0,1fr)]">
      <p className="pt-1 font-medium text-slate-900">{label}</p>
      <div className="space-y-1">
        <div className="flex flex-wrap items-start gap-x-4 gap-y-1">
          {children}
          {range ? (
            <span className="flex flex-wrap items-center gap-1 text-slate-600">
              {t.editor.rangeFrom} {end("low", t.editor.lowest)} {t.editor.rangeTo} {end("high", t.editor.highest)}
            </span>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Input aria-label={t.editor.sourceOf(label)} placeholder={t.editor.source} aria-invalid={empty} value={say(source)}
            className={cn("h-7 min-w-40 flex-1 text-xs", empty && "border-red-400")} onChange={(event) => { onSource(event.target.value); }} />
          {empty ? (
            <button type="button" className="text-blue-700 underline" onClick={(event) => {
              event.currentTarget.parentElement?.querySelector("input")?.focus(); // this button goes away
              onNoSource();
            }}>{t.editor.noSource}</button>
          ) : null}
        </div>
        {needsRange ? <p className="text-amber-800">{t.editor.giveRange}</p> : null}
      </div>
    </div>
  );
}
