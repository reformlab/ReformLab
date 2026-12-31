// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** TypeScript interfaces matching the backend Pydantic response models. A `Text` comes in both languages. */

import type { Text, Written } from "@/language";

// ============================================================================
// Request types
// ============================================================================

/** A run of these policies. `portfolio_name` is what the results call them. */
export interface RunRequest {
  portfolio_name: Written;
  policies: PortfolioPolicyRequest[];
  start_year: number;
  end_year: number;
  population_id: string;
  compare_with: ComparisonPoint;
  /** What households decide: the id of a decision that the server knows, or one that the user wrote. */
  decisions: (string | WrittenDecision)[];
  keep: Keep;
  /** Columns of the population, three at most, that group the results besides the tenth. */
  group_by: string[];
}

/** What a run saves: every household, or only its results by group. */
export type Keep = "households" | "groups";

/** What the effects of a run are compared with: the carbon tax in force, or none. */
export type ComparisonPoint = "current_law" | "none";

export type MemoryCheckRequest = Pick<RunRequest, "start_year" | "end_year" | "population_id">;

// ============================================================================
// Response types
// ============================================================================

export interface LoginResponse {
  token: string;
}

export interface RunResponse {
  run_id: string;
}

/** The words for the values of a column, when the population gives them. */
export type Labels = Record<string, Text>;

/** A column that can group results. Without `meaning`, only its name is known. */
export interface GroupColumn {
  name: string;
  meaning: Text | null;
  labels: Labels;
}

/** The columns of a population that can group the results of a run. */
export interface GroupColumnsResponse {
  rows: number;
  /** `null` among the values stands for households without one. */
  columns: (GroupColumn & { values: (string | number | boolean | null)[] })[];
}

export interface MemoryCheckResponse {
  should_warn: boolean;
  message: Written;
}

/** What the effects of a run start from: the choice of the user, or the income tax before a reform. */
export type StartingPoint = ComparisonPoint | "tax_law";

/** What sorts households into tenths: income by consumption unit, by part of the income tax, or income alone. */
export type TenthsBy = "standard_of_living" | "income_per_part" | "income";

/** What the policies of a type pay to households, such as `paid_energy_voucher`. */
export type PaidColumn = `paid_${string}`;
/** The policies that pay households, one for each type. */
export type Payments = { column: PaidColumn; name: Written }[];

/** What the server says of a run next to its figures. */
export interface AboutRun {
  population_name: Written | null;
  population_years: number[];
  weighted: boolean;
  unit: Unit;
  policy_types: string[];
  /** "carbon tax", one for each type, then what they replace in the law. */
  policy_names: Written[];
  law_names: Written[];
  compared_with: StartingPoint;
  /** EUR per tonne of CO2; null when the run is not compared with the carbon tax in force. */
  current_law_rate: number | null;
  /** Whether households decide something during the run, such as buying a car. */
  investment_decisions: boolean;
  /** Who pays an aid for it, each with its name. Empty when nobody does. */
  aid_paid_by: Partial<Record<Payer, Written>>;
  tenths_by: TenthsBy;
  keep: Keep;
  group_columns: GroupColumn[];
}

/** One entry per year and tenth of households; tenth 0 stands for all households. */
export interface EffectsResponse {
  data: {
    year: number[];
    decile: number[];
    households: number[];
    mean_income: number[];
    mean_effect: number[];
    /** How many gain, how many lose, and how much on average: null when there is nobody. */
    winners: number[];
    losers: number[];
    mean_gain: (number | null)[];
    mean_loss: (number | null)[];
    /** The tax of the policies. Null without a tax among them. */
    revenue: (number | null)[];
    /** What the policies pay to households, in all: null when none pays. Each has its own column, that `payments` names. */
    spending: (number | null)[];
    /** How many households are entitled to an energy voucher, when the run has one. */
    entitled?: number[];
    /** What the State gains compared with the starting point. */
    budget: number[];
  } & Record<PaidColumn, number[]>;
  metadata: AboutRun & {
    payments: Payments;
    /** Who gets the vouchers here and in real life, and what this population is known to get wrong. */
    energy_voucher: {
      take_up: { text: Text; source: string };
      failed_checks: RecipeCheck[];
      /** What a move of a ceiling is worth on this population. Null when the policies move none. */
      precision: Text | null;
    } | null;
    /**
     * What the State expected the policy to cost, in EUR, and how far from it this run is. Null when no figure is known.
     * `losers` is what to know before reading how many lose, when this number misleads.
     */
    official_cost: { amount: number; gap: number; source: string; losers: Written | null } | null;
  };
}

/** Shares in %, one entry per year and equipment, whose names are in `metadata`. `lowest` and `highest` are for the
 * policies, `effect_*` for the difference with the law, in points. */
export interface InvestmentResponse {
  data: {
    equipment: string[];
    year: number[];
    policies: number[];
    current_law: number[];
    lowest: number[];
    highest: number[];
    effect: number[];
    effect_lowest: number[];
    effect_highest: number[];
  } & Record<`policies_d${number}` | `current_law_d${number}`, number[]>;
  metadata: {
    current_law_rate: number;
    names: Record<string, Text>;
    barriers: InvestmentParameter[]; // What some households leave out when they choose
    checks: Text[]; // What to know before reading the results: what was predicted, and what was observed
    by_group: Text[]; // The same for the results by tenth
    assumptions: Text[];
  };
}

/** Who pays an aid. The part of energy suppliers is not money of the State. */
export type Payer = "state" | "energy_suppliers";

/** One number for all, ten for the tenths, or one for each year or group. Null for one that was typed and cannot be read. */
export type Numbers = number | null | (number | null)[] | Record<string, number | null>;

/** The same with what it is a share of, in %, and the column of its groups. A policy leaves out what does not change. */
export interface Amount {
  value: Numbers;
  by?: string;
  percent_of?: string | null;
}

/** A value behind what households decide. */
export interface InvestmentParameter extends Amount {
  name: string;
  role: Text; // What the value is for
  label: Text;
  unit: Text;
  source: Text;
  /** By a policy. */
  can_change?: boolean;
  assumption: Text | null;
  tested_range: [number, number] | null;
}

/** One of the choices. `values` and `aid` name the values behind its share today and what it costs. */
export interface DecisionOption {
  id: string;
  /** The market, such as "New car", when there are several. */
  way: Text | null;
  name: Written;
  values: Partial<Record<"share" | "price" | "bill", string>>;
  aid: Partial<Record<Payer, string>>;
}

/** A decision as a file holds it: `reader.py` on the server describes the format. */
export type WrittenDecision = { id: string; name: Written } & Record<string, unknown>;

/** What households can decide, with every value behind it and who can take it. */
export interface Decision {
  id: string;
  name: Written;
  /** The one that describes it. Null for an example, or for the decision of a user. */
  population: string | null;
  who: Text;
  first_year: number | null;
  options: DecisionOption[];
  parameters: InvestmentParameter[];
  /** The groups that it makes of households, by column, and how it says them, with its options and its columns. */
  classes: Record<string, string[]>;
  words: Record<string, Text>;
  /** The words for each column of the populations, and for its values. */
  columns: Record<string, Record<string, Text>>;
  assumptions: Text[];
  /** Those that can take it, and why each other one cannot. */
  populations: string[];
  problems: Record<string, Text>;
  written: WrittenDecision;
}

/** In EUR, on average for those who can take the option. Null for what the decision does not say. */
export interface OptionCost {
  price: number | null;
  aid: Partial<Record<Payer, number>>;
  bill: number | null;
}

/** What an option is for those who choose in the first year. `share` of them, 1 for all, take it today. */
export interface Offer {
  decision: string;
  way: string;
  option: string;
  deciders: number;
  share: number;
  today: OptionCost | null;
  with_policies: OptionCost | null;
}

/** [result, lowest, highest]. */
type Ranged<T = number> = [T, T, T];

/** What the policies change in the aid of one payer for one decision, in one year. */
export interface AidOfYear {
  year: number;
  decision: string;
  paid_by: Payer;
  cost: Ranged;
  /** At most, how much more goes to those who would choose the same anyway, and how much less. */
  windfall: Ranged;
  withdrawn: Ranged;
  /** When a policy changes the aid: how many more take the options that have it, in the year and since the first one. */
  more?: Ranged;
  more_so_far?: Ranged;
  /** For all the years so far, in EUR. Null when more is paid and nothing more is taken. */
  cost_per_more?: Ranged<number | null>;
}

/** Shares before the policies and after, 1 for all, one entry per year, option and group. The tenth 0 stands for all. */
export interface ChoicesResponse {
  data: Record<string, (string | number | boolean | null)[]>;
  metadata: {
    group_by: string;
    decisions: Record<string, {
      name: Written;
      ways: Record<string, Written>;
      options: Record<string, Written>;
      check: Text | null;
      by_group: Text | null;
    }>;
    aid: AidOfYear[];
    payers: Record<Payer, Text>;
    barriers: InvestmentParameter[];
    assumptions: Text[];
  };
}

/** One entry per year and variant, with the columns `mean_effect_d0` to `mean_effect_d10`. */
export interface SensitivityResponse {
  data: {
    year: number[];
    variant: string[];
    label: Text[];
    source: Text[];
    revenue: (number | null)[];
    budget: number[];
    /** What the policies pay to households, as in the effects. */
    spending: (number | null)[];
    entitled_households: (number | null)[];
  } & Record<`mean_effect_d${number}` | PaidColumn, number[]>;
  metadata: { population_id: string | null };
}

/** A policy shipped with the server, with its parameters. */
export interface Template {
  id: string;
  name: Written;
  type: string;
  /** "carbon tax", and what it replaces in the law. Null for a policy that comes with its own comparison. */
  type_name: Written;
  law_name: Written | null;
  description: Written;
  default_policy: { rate_schedule: Record<string, number> } & Record<string, unknown>;
  /** What a user changes one number at a time. Empty for a carbon tax, which has another form. */
  parameters: Parameter[];
  start_year: number;
  end_year: number;
  /** What an aid is for: added by the screen, with a line of the list for each decision. */
  decision?: Decision;
}

/** An amount or a rate of the law. A policy keeps a new value in `parameters.changes`, under `name`. */
export interface Parameter {
  name: string;
  /** Heading of the parameters in a row that have the same. */
  group: Text;
  label: Text;
  unit: Text;
  /** Whether a person reads 0.11 as 11 %. */
  percent: boolean;
  in_force: number;
  lowest: number;
  highest: number;
  /** Where the value in force comes from. */
  source: string;
}

/** What went wrong, why, and how to fix it. */
export interface Problem {
  what: Written;
  why: Written;
  fix: Written;
  /** The place of the mistake in what the user wrote, such as "options.1.price". */
  where?: string;
}

// ============================================================================
// Portfolio types
// ============================================================================

export interface PortfolioPolicyRequest {
  name: Written;
  policy_type: string;
  rate_schedule: Record<string, number>;
  exemptions: Record<string, unknown>[];
  thresholds: Record<string, unknown>[];
  covered_categories: string[];
  extra_params: Record<string, unknown>;
}

/** What a saved set holds, besides its name. */
export interface PortfolioContent {
  description: string;
  policies: PortfolioPolicyRequest[];
}

/** Policies that apply to the same thing in the same years, in words: their amounts add up. */
export interface PolicyOverlap {
  policy_indices: number[];
  description: Text;
}

/** A policy, as a saved set gives it and as the scenario keeps it. */
export interface Policy {
  /** In both languages when it comes from the server or the example. */
  name: Written;
  policy_type: string;
  /** EUR per tonne of CO2, by year. */
  rate_schedule: Record<string, number>;
  parameters: Record<string, unknown>;
}

export interface PortfolioListItem {
  name: string;
  description: Written;
  policy_count: number;
}

export interface PortfolioDetailResponse extends PortfolioListItem {
  policies: Policy[];
}

// ============================================================================
// Result types
// ============================================================================

export interface ResultListItem {
  run_id: string;
  timestamp: string;
  /** Why the run cannot be read, and what to do: it then has its name and its date, and nothing else. */
  problem: Written | null;
  start_year: number | null;
  end_year: number | null;
  row_count: number;
  status: string;
  data_available: boolean;
  keep: Keep;
  portfolio_name: Written | null; // what the screen called the policies
  /** As they were computed, whatever the name says. */
  policies: Policy[];
  /** "carbon tax", one for each type. */
  policy_names: Written[];
  population_id: string | null;
  population_name: Written | null;
  /** Whether households bought cars and heating systems, and the starting point; null when it was not recorded. */
  investment_decisions: boolean | null;
  compare_with: StartingPoint | null;
}

export interface ResultDetailResponse extends ResultListItem {
  manifest_id: string;
  adapter_version: string;
  started_at: string;
  finished_at: string;
  columns: string[] | null;
  column_count: number | null;
}

// ============================================================================
// Population explorer types
// ============================================================================

export interface ColumnInfo {
  name: string;
  type: string;
  /** What the simulation reads in it, with its unit; null for any other column. */
  description: Text | null;
}

export interface PopulationPreviewResponse {
  id: string;
  name: Written;
  rows: Record<string, unknown>[];
  columns: ColumnInfo[];
  total_rows: number;
}

export interface ColumnProfileNumeric {
  type: "numeric";
  count: number;
  nulls: number;
  null_pct: number;
  min: number;
  max: number;
  mean: number;
  median: number;
  std: number;
  percentiles: Record<string, number>;
  histogram_buckets: Array<{ bin_start: number; bin_end: number; count: number }>;
}

export interface ColumnProfileCategorical {
  type: "categorical";
  count: number;
  nulls: number;
  null_pct: number;
  cardinality: number;
  value_counts: Array<{ value: string; count: number }>;
}

export type ColumnProfile = ColumnProfileNumeric | ColumnProfileCategorical;

export interface PopulationProfileResponse {
  id: string;
  /** `profile` counts the rows; `households` the households they stand for, except for the weight itself. */
  columns: Array<{ name: string; profile: ColumnProfile; households: ColumnProfile | null }>;
}

export type CountOf = "rows" | "households";

export interface PopulationCrosstabResponse {
  col_a: string;
  col_b: string;
  data: Array<Record<string, unknown>>;
  truncated: boolean;
}

/** What one line of a population stands for. */
export type Unit = "household" | "tax_household";

/** A population of the library. One that cannot be used gives its `problem`, and no rows. */
export interface PopulationLibraryItem {
  id: string;
  name: Written;
  origin: "bundled" | "uploaded";
  description: Text | null;
  years: number[];
  rows: number | null;
  /** How many households or tax households the rows stand for: the sum of their weights. */
  households: number | null;
  unit: Unit;
  warnings: Written[];
  checks_passed: number;
  checks_total: number;
  /** It was made on this server: its tables and its description can be asked again. */
  can_be_changed: boolean;
  problem: Problem | null;
}

export interface RecipeSource {
  id: string;
  title: Written;
  url: string;
  file: string | null;
  sha256: string | null;
  published: Written | null;
  downloaded: Written | null;
  licence: Written | null;
}

/** One figure among several, with the words that say which one. */
export interface RecipeFigure {
  label: Text;
  /** A text is a fingerprint: it is shown as it is. */
  value: number | string;
}

export interface RecipeStep {
  method: Text;
  description: Text;
  seed: number | null;
  counts: RecipeFigure[];
}

export interface RecipeAssumption {
  name: string;
  label: Text;
  value: number | number[] | Text | RecipeFigure[];
  unit: Text | null;
  range: Text;
  source: Text | null;
  /** Why it had to be supposed, when no source gives it. */
  assumption: Text | null;
}

export interface RecipeCheck {
  name: Text;
  obtained: number;
  published: number;
  /** Nobody published the figure to compare with: we calculated it. */
  ours?: boolean;
  unit: Text;
  source: Text;
  /** Largest gap accepted, as a share of the published figure. */
  tolerance: number | null;
  passed: boolean;
  explanation: Text | null;
}

/** A population and how it was made. A table that a user uploaded only has warnings. */
export interface PopulationDetail extends PopulationLibraryItem {
  sources: RecipeSource[];
  steps: RecipeStep[];
  assumptions: RecipeAssumption[];
  checks: RecipeCheck[];
  /** By column, the words for its values. */
  values: Record<string, Labels>;
  /** Of a population made on this server. */
  tables: ComparedTable[];
  closeness: Closeness[];
  pairs: LinkedPair[];
  names: Record<string, Text>;
}

/** A table of a source next to the households, line by line. */
export interface ComparedTable {
  table: string;
  about: Text;
  /** Its figures are a % of all the households, a % of each group, or a mean. */
  gives: "count" | "share" | "mean";
  /** False when it was only kept to check. */
  used: boolean;
  /** `published` as the table writes it, and `in_percent` when its figures are brought to 100. Null for a mean. */
  lines: { case: Text; published: number; in_percent: number | null; obtained: number | null; gap: number | null }[];
  /** What it says and no household has, often another word for a case of the other tables. */
  absent: Text[];
}

/** How many figures the households give, within so many points or %. */
export interface Closeness {
  used: boolean;
  close: number;
  compared: number;
  within: number;
}

/** Two characteristics, and how it is known that they go together. */
export interface LinkedPair {
  columns: [string, string];
  known: "seen" | "estimated" | "assumed" | "apart";
  strength: number | null;
}

/** What makes a population: the description, and each table by its name. */
export interface PopulationInputs {
  description: Record<string, unknown>;
  tables: Record<string, string>;
}

/** A column that the simulation reads in a table. */
export interface TableColumn {
  name: string;
  label: Text;
  unit: Text | null;
  rule: Text;
  required: boolean;
  energy: boolean;
}
