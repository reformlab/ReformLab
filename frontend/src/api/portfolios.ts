// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The policy sets saved on the server. */

import { apiFetch } from "./client";
import type {
  PolicyOverlap,
  PortfolioContent,
  PortfolioDetailResponse,
  PortfolioListItem,
  PortfolioPolicyRequest,
} from "./types";

const pathOf = (name: string) => `/api/portfolios/${encodeURIComponent(name)}`;

export async function listPortfolios(): Promise<PortfolioListItem[]> {
  return apiFetch<PortfolioListItem[]>("/api/portfolios");
}

export async function getPortfolio(name: string): Promise<PortfolioDetailResponse> {
  return apiFetch<PortfolioDetailResponse>(pathOf(name));
}

/** Save under a new name: the server refuses a name already taken. */
export async function createPortfolio(name: string, content: PortfolioContent): Promise<void> {
  await apiFetch("/api/portfolios", { method: "POST", body: JSON.stringify({ name, ...content }) });
}

export async function updatePortfolio(name: string, content: PortfolioContent): Promise<void> {
  await apiFetch(pathOf(name), { method: "PUT", body: JSON.stringify(content) });
}

export async function deletePortfolio(name: string): Promise<void> {
  await apiFetch<void>(pathOf(name), { method: "DELETE" });
}

/** Say which of these policies add up on the same thing. Saves nothing. */
export async function findOverlaps(policies: PortfolioPolicyRequest[]): Promise<PolicyOverlap[]> {
  const { overlaps } = await apiFetch<{ overlaps: PolicyOverlap[] }>("/api/portfolios/validate", {
    method: "POST",
    body: JSON.stringify({ policies }),
  });
  return overlaps;
}
