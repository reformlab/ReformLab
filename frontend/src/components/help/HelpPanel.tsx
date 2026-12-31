// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Help on the step open, beside it. What the screen already says is not repeated there. */

import { useAppState } from "@/contexts/AppContext";
import { t } from "@/language";
import { isMaker } from "@/types/workspace";
import { isTaxReform } from "@/utils/policies";

export function HelpPanel() {
  const { stage, detail, scenario } = useAppState();
  const { summary, tips, words } = t.help[stage === null ? "welcome" : stage !== "population" || !detail ? stage : isMaker(detail) ? "makePopulation" : "onePopulation"];
  const about = stage === "run" && !isTaxReform(scenario.policies) ? [t.help.purchases, ...tips] : tips;
  return (
    <div className="space-y-3 text-xs text-slate-700">
      <p>{summary}</p>
      <ul className="list-disc space-y-1 pl-4">{about.map((tip) => <li key={tip}>{tip}</li>)}</ul>
      {words.length > 0 ? (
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
