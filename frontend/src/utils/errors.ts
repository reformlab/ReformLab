// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What went wrong, in the words of the server when it answered: what, why, and how to fix it. */

import { toast } from "sonner";

import { ApiError, AuthError } from "@/api/client";
import type { Problem } from "@/api/types";
import { both, say, t, type Written } from "@/language";

/** `what` is only shown when the server did not say it. */
export function describeError(error: unknown, what: Written): Problem {
  if (error instanceof ApiError) return { ...error.problem, what: error.problem.what ?? what };
  const message = error instanceof Error ? error.message : String(error);
  return { what, why: both(() => t.errors.unexpected(message)), fix: both(() => t.errors.tryAgain) };
}

export const reasonOf = (error: unknown): string => say(describeError(error, "").why);

/** For what the user clicked. An expired session shows the login page instead. */
export function toastError(error: unknown, what: string): void {
  if (error instanceof AuthError) return;
  const problem = describeError(error, what);
  toast.error(`${say(problem.what)}${t.colon}${say(problem.why)}`, { description: say(problem.fix) });
}
