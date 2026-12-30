// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Authentication API functions. */

import type { LoginResponse } from "./types";

/** Login with shared password. Does not use apiFetch to avoid auth loop. */
export async function login(password: string): Promise<LoginResponse> {
  let response: Response;
  try {
    response = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password }),
    });
  } catch {
    throw new Error("Server is not reachable — it may still be starting up.");
  }

  if (!response.ok) {
    if (response.status === 429) {
      throw new Error("Too many login attempts. Try again in 15 minutes.");
    }
    throw new Error("Invalid password");
  }

  return (await response.json()) as LoginResponse;
}
