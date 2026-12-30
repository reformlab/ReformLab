// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Categories API. */

import { apiFetch } from "./client";
import type { Category } from "./types";

/** List all policy categories with metadata. */
export async function listCategories(): Promise<Category[]> {
  const response = await apiFetch<Category[]>("/api/categories");
  return response;
}
