// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { useState } from "react";

import { t } from "@/language";

/** A list longer than this is folded, after its first values. */
const [LONGEST, FIRST] = [3, 2];

/** What a run computed. `values` are the pieces of `text`: a long list is cut between two of them, never inside a number. */
export function Computed({ text, values }: { text: string; values: string[] }) {
  const [open, setOpen] = useState(false);
  if (values.length <= LONGEST) return <>{text}</>;
  return (
    <>
      {open ? text : values.slice(0, FIRST).join(" · ")}{" "}
      <button type="button" className="whitespace-nowrap font-medium text-blue-700 hover:underline" aria-expanded={open} onClick={() => { setOpen(!open); }}>
        {open ? t.runs.fewer : t.runs.more(values.length - FIRST)}
      </button>
    </>
  );
}
