// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * An energy voucher, on answers of the real server for vouchers twice as high as today: `voucher-answers`, recorded by
 * tests/acceptance/test_screen_answers.py.
 */

import { screen } from "@testing-library/react";
import { beforeEach, expect, it } from "vitest";

import serverAnswers from "../fixtures/server-answers.json";
import voucherAnswers from "../fixtures/voucher-answers.json";
import { answer, openApp } from "../open-app";

beforeEach(() => { answer(serverAnswers); });

it("the results say who is entitled, what it costs, what the State really sent and what is known to be wrong", async () => {
  answer(voucherAnswers);
  await openApp("#results/run-1");

  expect(await screen.findByText(/^from 4\.3 million\s+to 5\.5 million$/)).toBeInTheDocument();
  const said = screen.getByRole("main");
  expect(said).toHaveTextContent("On average in 2026, tenths 1 to 4 gain income.");
  expect(said).toHaveTextContent("Compared with today's law, counted as the energy voucher of 2025 in every year simulated.");
  expect(said).toHaveTextContent("Cost of the vouchers€1.5 bn");
  expect(said).toHaveTextContent("Change in the State budget-€765 M");
  expect(said).toHaveTextContent("Households entitled to the voucher5.1 million");
  expect(said).toHaveTextContent("Not verified: ReformLab has no official costing to compare this result with.");
  expect(said).toHaveTextContent("The State sent 4.2 million vouchers in 2025, for 632 million EUR");
  expect(said).toHaveTextContent("Households of tenth 2 entitled to the energy voucher in 2021: 73.4 here, 59.9 published");
  // The words of a carbon tax: this run has none
  expect(said.textContent?.match(/VAT|€0 per tonne|Tax paid/gi)).toBeNull();
});
