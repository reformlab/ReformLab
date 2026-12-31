// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Typed fetch wrapper with error handling and auth token injection. */

import { both, say, t } from "@/language";
import type { Problem } from "./types";

const AUTH_TOKEN_KEY = "reformlab-auth-token";

/** Callback invoked on any 401 — set by AppContext to trigger re-auth UI. */
let _onAuthInvalid: (() => void) | null = null;

/** Register a global callback for auth invalidation (called once from AppContext). */
export function setOnAuthInvalid(cb: (() => void) | null): void {
  _onAuthInvalid = cb;
}

/** Retrieve the stored auth token from sessionStorage. */
export function getAuthToken(): string | null {
  return sessionStorage.getItem(AUTH_TOKEN_KEY);
}

/** Store (or clear) the auth token in sessionStorage. */
export function setAuthToken(token: string | null): void {
  if (token) {
    sessionStorage.setItem(AUTH_TOKEN_KEY, token);
  } else {
    sessionStorage.removeItem(AUTH_TOKEN_KEY);
  }
}

/** A refusal in the words of the server. Without `what`, it could not say anything. */
export class ApiError extends Error {
  constructor(readonly problem: Omit<Problem, "what"> & Partial<Problem>) {
    super(say(problem.why));
    this.name = "ApiError";
  }
}

/** Error thrown on 401 — triggers password prompt. */
export class AuthError extends Error {
  constructor() {
    super("Authentication required");
    this.name = "AuthError";
  }
}

/** What to say when the server says nothing. */
const silent = (why: () => string) => new ApiError({ why: both(why), fix: both(() => t.errors.tryAgain) });

/** Send a request, and turn a refusal into an error. */
export async function request(path: string, options: RequestInit): Promise<Response> {
  const response = await fetch(path, options).catch(() => { throw silent(() => t.errors.noAnswer); });
  if (response.ok) return response;
  const problem = (await response.json().catch(() => null)) as Partial<Problem> | null;
  if (problem?.what) throw new ApiError(problem as Problem);
  // Without a reason, unlike a wrong password: the session has expired
  if (response.status === 401) throw new AuthError();
  throw silent(() => t.errors.answered(response.status));
}

/** The same with the token of the session. */
async function send(path: string, options: RequestInit): Promise<Response> {
  const token = getAuthToken();
  const headers = new Headers(options.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  // The browser writes the type of a form itself, with the separator of its parts
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  try {
    return await request(path, { ...options, headers });
  } catch (error) {
    if (error instanceof AuthError) {
      setAuthToken(null);
      _onAuthInvalid?.();
    }
    throw error;
  }
}

/** Paths are relative, such as "/api/results": Vite and the server handle the rest. */
export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await send(path, options);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export async function apiFetchBlob(path: string, options: RequestInit = {}): Promise<{ blob: Blob; filename: string }> {
  const response = await send(path, options);
  const filename = /filename="?([^"]+)"?/.exec(response.headers.get("Content-Disposition") ?? "")?.[1];
  return { blob: await response.blob(), filename: filename ?? "reformlab-export" };
}
