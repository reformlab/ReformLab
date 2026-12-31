// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** One of the figures at the top of a result. */

import { Fragment } from "react";

interface FigureProps {
  label: string;
  value: string;
  /** Can be written on two lines, each kept whole. */
  about: string | null;
  /** What to know before reading the figure. */
  warning?: string | null;
}

export function Figure({ label, value, about, warning }: FigureProps) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 max-sm:last:odd:col-span-2">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="text-lg font-semibold text-slate-900">{value}</p>
      {about ? (
        <p className="text-xs text-slate-500">
          {about.split("\n").map((line, i) => <Fragment key={i}>{i > 0 ? " " : null}<span className="inline-block">{line}</span></Fragment>)}
        </p>
      ) : null}
      {warning ? <p className="text-xs text-amber-800">{warning}</p> : null}
    </div>
  );
}

export const FIGURES = "grid grid-cols-2 gap-2 sm:grid-cols-[repeat(auto-fit,minmax(9rem,1fr))]";
