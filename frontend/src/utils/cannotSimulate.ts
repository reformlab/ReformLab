// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Why a carbon tax cannot be simulated on a population: the columns it lacks. */
export function cannotSimulate(missingColumns: string[]): string {
  return `A carbon tax cannot be simulated on it: it has no ${missingColumns.join(", ")}.`;
}
