// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Shared structured error display for {what, why, fix} tuples. */

import { AlertCircle } from "lucide-react";
import type { Problem } from "@/api/types";
import { say } from "@/language";
import { cn } from "@/lib/utils";

export function ErrorAlert({ what, why, fix, className }: Problem & { className?: string }) {
  return (
    <div
      role="alert"
      className={cn(
        "flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3",
        className,
      )}
    >
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
      <div className="space-y-0.5 text-xs">
        <p className="font-semibold text-red-800">{say(what)}</p>
        <p className="text-red-700">{say(why)}</p>
        <p className="text-red-600">{say(fix)}</p>
      </div>
    </div>
  );
}
