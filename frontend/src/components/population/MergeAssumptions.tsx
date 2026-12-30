// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import type { PopulationLibraryItem } from "@/api/types";

/** What a population merged on screen assumes, with the rows its merges left out. */
export function MergeAssumptions({ population }: { population: PopulationLibraryItem }) {
  if (!population.merge_assumptions?.length) return null;
  return (
    <div className="border border-amber-200 bg-amber-50/50 p-2 text-xs text-amber-800">
      <p className="font-medium">How this population was made</p>
      <ul className="mt-0.5 space-y-0.5">
        {population.merge_assumptions.map((sentence, index) => <li key={index}>{sentence}</li>)}
      </ul>
    </div>
  );
}
