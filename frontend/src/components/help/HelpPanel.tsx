// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Help on the step open, beside it. */

import { helpFor } from "@/components/help/help-content";
import { useAppState } from "@/contexts/AppContext";

export function HelpPanel() {
  const { stage, detail } = useAppState();
  const { summary, tips, words } = helpFor(stage, detail);
  return (
    <div className="space-y-3 text-xs text-slate-700">
      <p>{summary}</p>
      <ul className="list-disc space-y-1 pl-4">{tips.map((tip) => <li key={tip}>{tip}</li>)}</ul>
      {words ? (
        <dl className="space-y-1.5 border-t border-slate-200 pt-3">
          {words.map(({ word, meaning }) => (
            <div key={word}>
              <dt className="font-medium text-slate-900">{word}</dt>
              <dd>{meaning}</dd>
            </div>
          ))}
        </dl>
      ) : null}
    </div>
  );
}
