// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { EXAMPLE_NAME, EXAMPLE_NOTE } from "@/data/example";

/** What the example is, next to the scenario or the run of that name. */
export function ExampleNote({ name }: { name: string }) {
  return name === EXAMPLE_NAME ? (
    <p role="note" className="rounded-lg border border-sky-200 bg-sky-50 p-3 text-xs text-sky-900">{EXAMPLE_NOTE}</p>
  ) : null;
}
