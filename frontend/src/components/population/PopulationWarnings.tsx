// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the server found worth knowing before a population is used. */
export function PopulationWarnings({ warnings }: { warnings: string[] }) {
  if (warnings.length === 0) return null;
  return (
    <div className="border border-amber-200 bg-amber-50 p-2 text-xs text-amber-900">
      <p className="font-medium">Before you use it</p>
      <ul className="mt-0.5 list-disc space-y-0.5 pl-4">
        {warnings.map((warning) => <li key={warning}>{warning}</li>)}
      </ul>
    </div>
  );
}
