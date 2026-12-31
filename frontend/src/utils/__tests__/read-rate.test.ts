// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { expect, it } from "vitest";

import { readRate } from "@/utils/read-rate";

it.each([
  ["44,6", 44.6],
  ["44.6", 44.6],
  [" 1 000 ", 1000],
  ["1\u202f000,5", 1000.5],
  ["1000", 1000],
  ["0", 0],
  ["", "Value required"],
  ["1,000", "Unclear: write 1000 for a thousand, 1.0 for one"],
  ["-50", "Must be 0 or more"],
  ["10 €", "Must be a number"],
  ["1 00", "Must be a number"],
  ["1e3", "Must be a number"],
])("reads %j as %j", (typed, expected) => {
  expect(readRate(typed)).toBe(expected);
});
