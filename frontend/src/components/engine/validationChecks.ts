// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Cross-stage validation check registry for the Scenario preflight gate.
 *
 * Each ValidationCheck has an id, label, severity, and fn.
 * without modifying this file or ValidationGate.
 */

import { checkMemory } from "@/api/runs";
import type { WorkspaceScenario } from "@/types/workspace";
import type {
  GroupColumnsResponse,
  InvestmentDecisions,
  PopulationLibraryItem,
  PortfolioListItem,
} from "@/api/types";
import { whyNoInvestment } from "@/utils/investment";
import { missingColumns } from "@/utils/results-kept";
import { scenarioPolicy } from "@/utils/scenarioPolicy";

// ============================================================================
// Types
// ============================================================================

export interface ValidationCheckResult {
  passed: boolean;
  message: string;  // shown when not passed; empty string when passed
  severity: "error" | "warning";
}

export interface ValidationContext {
  scenario: WorkspaceScenario | null;
  populations: PopulationLibraryItem[];
  portfolios: PortfolioListItem[];
  /** What the population says of its cars and heating systems, once known. */
  investment: InvestmentDecisions | null;
  /** The columns of the population that can group the results, once known. */
  groupColumns?: GroupColumnsResponse | null;
}

/** `Answer` is a promise for a check that asks the server: it only runs on a click. */
export interface ValidationCheck<Answer = ValidationCheckResult> {
  id: string;
  label: string;
  severity: "error" | "warning";
  fn: (ctx: ValidationContext) => Answer;
}

// ============================================================================
// Built-in checks
// ============================================================================

const portfolioSelectedCheck: ValidationCheck = {
  id: "portfolio-selected",
  label: "Policy selected",
  severity: "error",
  fn: (ctx) => {
    const passed = scenarioPolicy(ctx.scenario).name !== null;
    return {
      passed,
      message: passed ? "" : "No policy selected. Go to step 1 to choose one.",
      severity: "error",
    };
  },
};

const populationSelectedCheck: ValidationCheck = {
  id: "population-selected",
  label: "Population selected",
  severity: "error",
  fn: (ctx) => {
    const passed = (ctx.scenario?.populationIds ?? []).some((id) => id.trim().length > 0);
    return {
      passed,
      message: passed ? "" : "No population selected. Go to Stage 2 to select a population.",
      severity: "error",
    };
  },
};

const timeHorizonValidCheck: ValidationCheck = {
  id: "time-horizon-valid",
  label: "Time horizon valid",
  severity: "error",
  fn: (ctx) => {
    const cfg = ctx.scenario?.engineConfig;
    if (!cfg) {
      return { passed: false, message: "No scenario configuration.", severity: "error" };
    }
    const { startYear, endYear } = cfg;
    if (startYear >= endYear) {
      return { passed: false, message: "End year must be greater than start year.", severity: "error" };
    }
    if (endYear - startYear > 50) {
      return { passed: false, message: "Time horizon exceeds 50 years — reduce the range.", severity: "error" };
    }
    return { passed: true, message: "", severity: "error" };
  },
};

const investmentDecisionsCheck: ValidationCheck = {
  id: "investment-decisions",
  label: "Investment decisions possible",
  severity: "error",
  fn: ({ scenario, investment }) => {
    const config = scenario?.engineConfig;
    // Not known yet: the server refuses the run with a reason if it cannot simulate it
    const why = config?.investmentDecisions && investment ? whyNoInvestment(investment, config.startYear) : null;
    return { passed: why === null, message: why ?? "", severity: "error" };
  },
};

const groupColumnsCheck: ValidationCheck = {
  id: "group-columns",
  label: "Groups possible",
  severity: "error",
  fn: ({ scenario, groupColumns }) => {
    const { keep, groupBy = [] } = scenario?.engineConfig ?? {};
    const missing = keep === "groups" && groupColumns ? missingColumns(groupBy, groupColumns) : [];
    return {
      passed: missing.length === 0,
      message: missing.length > 0 ? `This population has no column ${missing.join(", ")} to group the results by` : "",
      severity: "error",
    };
  },
};

const memoryPreflightCheck: ValidationCheck<Promise<ValidationCheckResult>> = {
  id: "memory-preflight",
  label: "Memory preflight",
  severity: "error",
  fn: async (ctx) => {
    if (!ctx.scenario) return { passed: true, message: "", severity: "error" };
    const { engineConfig, populationIds, policyType } = ctx.scenario;
    try {
      const resp = await checkMemory({
        template_name: policyType ?? "",
        start_year: engineConfig.startYear,
        end_year: engineConfig.endYear,
        population_id: populationIds[0] ?? null,
      });
      return {
        passed: !resp.should_warn,
        message: resp.should_warn ? resp.message : "",
        severity: "error",
      };
    } catch {
      // API unavailable → do not block execution
      return { passed: true, message: "", severity: "error" };
    }
  },
};

// ============================================================================
// Registry 
// ============================================================================

export const VALIDATION_CHECKS: ValidationCheck[] = [
  portfolioSelectedCheck,
  populationSelectedCheck,
  timeHorizonValidCheck,
  investmentDecisionsCheck,
  groupColumnsCheck,
];

// Export individual checks for unit testing
export {
  portfolioSelectedCheck,
  populationSelectedCheck,
  timeHorizonValidCheck,
  investmentDecisionsCheck,
  groupColumnsCheck,
  memoryPreflightCheck,
};
