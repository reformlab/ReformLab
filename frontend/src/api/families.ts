// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Families that the user describes: what they receive and pay, before and after a change of the law. Nothing is saved. */

import type { Text } from "@/language";
import { apiFetch } from "./client";
import type { Parameter } from "./types";

/** Null for a number that was typed and cannot be read: nothing is computed then. */
type Typed = number | null;

/** `wage` and `pension` are gross, in EUR per month. */
export interface Adult {
  age: Typed;
  wage: Typed;
  pension: Typed;
  disabled: boolean;
}

export interface Family {
  adults: Adult[];
  /** Their ages. */
  children: number[] | null;
  home: "tenant" | "owner" | "lodged";
  /** Zero, unless it is a tenant. */
  rent: Typed;
  zone: number;
}

export const VARIED = ["wage", "rent", "children"] as const;
export type Varied = (typeof VARIED)[number];

export interface FamiliesRequest {
  families: Family[];
  /** New values of the law, by name. */
  changes: Record<string, number | null>;
  /** What the curve goes through, if there is one. */
  vary: Varied | null;
}

export interface FamiliesForm {
  /** The month whose scale is used, such as "2026-11". */
  month: string;
  /** Gross, in EUR per month. */
  minimum_wage: number;
  /** Benefits and taxes, in the order in which they are shown. `gap`: where the figure is known to leave the law. */
  lines: Record<string, { label: Text; gap: Text | null }>;
  parameters: Parameter[];
  /** What to know to read the figures. */
  limits: Text[];
}

/** By column. After a change of the law, each benefit has a second column, whose name ends with `_after`. */
export type Amounts = Record<string, (number | null)[]>;

export interface FamiliesAnswer {
  month: string;
  described: Amounts;
  curve: Amounts | null;
  /** For each family, the lines never compared with a published figure, and what makes it so. */
  not_compared: { lines: string[]; because: Text[] }[];
  /** What looks like a typing mistake, and the range of an amount that two readings of the law make different. */
  remarks: Text[];
  computed_by: string;
}

export const getFamiliesForm = (): Promise<FamiliesForm> => apiFetch<FamiliesForm>("/api/families");

export const computeFamilies = (asked: FamiliesRequest): Promise<FamiliesAnswer> =>
  apiFetch<FamiliesAnswer>("/api/families", { method: "POST", body: JSON.stringify(asked) });
