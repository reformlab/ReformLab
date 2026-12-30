// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The policies shipped with the server. */

import { apiFetch } from "./client";
import type { Template } from "./types";

export async function listTemplates(): Promise<Template[]> {
  return (await apiFetch<{ templates: Template[] }>("/api/templates")).templates;
}
