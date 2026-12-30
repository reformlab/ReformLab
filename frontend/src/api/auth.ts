// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Authentication API functions. */

import { request } from "./client";
import type { LoginResponse } from "./types";

/** Login with the shared password. A refusal is about the password, not about the session. */
export async function login(password: string): Promise<LoginResponse> {
  const response = await request("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password }),
  });
  return (await response.json()) as LoginResponse;
}
