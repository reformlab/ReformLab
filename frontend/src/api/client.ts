// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Typed fetch wrapper with error handling and auth token injection. */

import type { ErrorResponse } from "./types";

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

/** Error thrown when the API returns a structured error response. */
export class ApiError extends Error {
  readonly what: string;
  readonly why: string;
  readonly fix: string;
  readonly statusCode: number;

  constructor(response: ErrorResponse) {
    super(`${response.what} — ${response.why}`);
    this.name = "ApiError";
    this.what = response.what;
    this.why = response.why;
    this.fix = response.fix;
    this.statusCode = response.status_code;
  }
}

/** Error thrown on 401 — triggers password prompt. */
export class AuthError extends Error {
  constructor() {
    super("Authentication required");
    this.name = "AuthError";
  }
}

/** Send a request with the token of the session, and turn a refusal into an error. */
async function send(path: string, options: RequestInit): Promise<Response> {
  const token = getAuthToken();
  const headers = new Headers(options.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  // The browser writes the type of a form itself, with the separator of its parts
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(path, { ...options, headers });
  if (response.status === 401) {
    setAuthToken(null);
    _onAuthInvalid?.();
    throw new AuthError();
  }
  if (response.ok) return response;

  const body = (await response.json().catch(() => null)) as (Partial<ErrorResponse> & { detail?: unknown }) | null;
  // Our own handlers answer what, why and fix; FastAPI puts them under "detail"
  const problem = body?.what ? body : body?.detail as Partial<ErrorResponse> | undefined;
  if (problem && typeof problem === "object" && "what" in problem) {
    throw new ApiError({ ...problem, status_code: response.status } as ErrorResponse);
  }
  throw new Error(`The server answered ${response.status} ${response.statusText}`);
}

/** Paths are relative, such as "/api/results": Vite and the server handle the rest. */
export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await send(path, options);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export async function apiFetchBlob(path: string): Promise<{ blob: Blob; filename: string }> {
  const response = await send(path, {});
  const filename = /filename="?([^"]+)"?/.exec(response.headers.get("Content-Disposition") ?? "")?.[1];
  return { blob: await response.blob(), filename: filename ?? "reformlab-export" };
}
