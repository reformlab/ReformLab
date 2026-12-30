// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Populations, policies and data sources, as the screens show them. */

export interface Population {
  id: string;
  name: string;
  households: number;
  source: string;
  year: number;
}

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

export interface DataSource {
  id: string;
  provider: string;
  name: string;
  description: string;
  variable_count: number;
  record_count: number | null;
  source_url: string;
}

export interface MergeMethod {
  id: string;
  name: string;
  what_it_does: string;
  assumption: string;
  when_appropriate: string;
  tradeoff: string;
  parameters: Array<{ name: string; type: string; description: string; required: boolean }>;
}
