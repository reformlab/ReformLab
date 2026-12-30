// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** One policy of the scenario: what it does in words, and its rate. */

import { Trash2 } from "lucide-react";

import type { Policy } from "@/api/types";
import { RateEditor } from "@/components/simulation/RateEditor";
import { Button } from "@/components/ui/button";
import { policyText } from "@/utils/policies";

interface PolicyCardProps {
  policy: Policy;
  years: number[];
  onChange: (policy: Policy) => void;
  onRemove: () => void;
}

export function PolicyCard({ policy, years, onChange, onRemove }: PolicyCardProps) {
  return (
    <article aria-label={policy.name} className="space-y-3 rounded-lg border border-slate-200 bg-white p-3">
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">{policy.name}</h3>
        <Button variant="ghost" size="sm" aria-label={`Remove ${policy.name}`} title="Remove" onClick={onRemove}>
          <Trash2 className="h-3.5 w-3.5 text-red-600" />
        </Button>
      </div>
      <ul className="space-y-1 text-xs text-slate-700">
        {policyText(policy).map((line) => <li key={line}>{line}</li>)}
      </ul>
      <RateEditor
        rates={policy.rate_schedule}
        years={years}
        onChange={(rate_schedule) => { onChange({ ...policy, rate_schedule }); }}
      />
    </article>
  );
}
