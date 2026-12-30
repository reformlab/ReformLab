// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What went wrong, in the words of the server when it answered: what, why, and how to fix it. */

import { toast } from "sonner";

import { ApiError, AuthError } from "@/api/client";

export interface ErrorState {
  what: string;
  why: string;
  fix: string;
}

export function describeError(error: unknown, what: string): ErrorState {
  if (error instanceof ApiError) return { what: error.what, why: error.why, fix: error.fix };
  return {
    what,
    why: error instanceof Error ? error.message : String(error),
    fix: "Check your connection, then try again",
  };
}

export const reasonOf = (error: unknown): string => describeError(error, "").why;

/** For what the user clicked. An expired session shows the login page instead. */
export function toastError(error: unknown, what: string): void {
  if (error instanceof AuthError) return;
  const problem = describeError(error, what);
  toast.error(`${problem.what}: ${problem.why}`, { description: problem.fix });
}
