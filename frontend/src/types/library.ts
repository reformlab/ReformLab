// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Policies, as the screens show them. */

export interface Template {
  id: string;
  name: string;
  type: string;
  parameterCount: number;
  description: string;
  parameterGroups: string[];
  runtime_availability: "live_ready" | "live_unavailable";
  availability_reason: string | null;
  category_id?: string;
}

export interface Parameter {
  id: string;
  label: string;
  value: number;
  baseline: number;
  unit: string;
  group: string;
  type: "slider" | "number";
  min?: number;
  max?: number;
}
