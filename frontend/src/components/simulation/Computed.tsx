// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { useState } from "react";

import { t } from "@/language";

/** A list longer than this is folded. */
const LONGEST = 3;

/**
 * What a run computed. `values` are the pieces of `text`: only the `first` ones of a long list are shown, the others
 * are one click away. It is cut between two of them, never inside a number.
 */
export function Computed({ text, values, first = 2 }: { text: string; values: string[]; first?: number }) {
  const [open, setOpen] = useState(false);
  if (values.length <= LONGEST) return <>{text}</>;
  return (
    <>
      {open ? text : values.slice(0, first).join(" · ")}{" "}
      <button type="button" className="whitespace-nowrap font-medium text-blue-700 hover:underline" aria-expanded={open} onClick={() => { setOpen(!open); }}>
        {open ? t.runs.fewer : t.runs.more(values.length - first)}
      </button>
    </>
  );
}
