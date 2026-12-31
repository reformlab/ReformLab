// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { RateEditor } from "@/components/simulation/RateEditor";

type Rates = Record<number, number>;

/** The editor in a parent that keeps the rates, as step 1 does. */
function edit(start: Rates, years = [2026, 2027]) {
  const onChange = vi.fn();
  let replace: (rates: Rates) => void = () => undefined;
  function Parent() {
    const [rates, setRates] = useState(start);
    replace = setRates;
    return <RateEditor label="Rate" rates={rates} years={years} onChange={(next) => { setRates(next); onChange(next); }} />;
  }
  const { rerender } = render(<Parent />);
  return { onChange, open: (rates: Rates) => { replace(rates); rerender(<Parent />); } };
}
const field = (name: string | number) => screen.getByLabelText<HTMLInputElement>(String(name));
const type = (name: string | number, value: string) => fireEvent.change(field(name), { target: { value } });
const EVERY = "The same every year";

describe("RateEditor", () => {
  it("shows the years simulated only, and a problem for each one without a rate", () => {
    edit({ 2025: 10, 2026: 44.6 });
    expect(screen.getAllByRole("textbox").map((input) => (input as HTMLInputElement).value)).toEqual(["", "44.6", ""]);
    expect(field(2027)).toBeInvalid();
    expect(field(2027)).toHaveAccessibleDescription("Value required");
  });

  it("leaves out only the year that cannot be read, and keeps what is typed as it is", () => {
    const { onChange } = edit({ 2026: 55, 2027: 60 });
    type(2026, "4x");
    expect(onChange).toHaveBeenLastCalledWith({ 2027: 60 });
    expect(field(2026)).toHaveValue("4x");
    type(2027, "900");
    expect(onChange).toHaveBeenLastCalledWith({ 2027: 900 });
    expect(screen.getByText("Must be a number")).toBeInTheDocument();
    type(2026, "44,");
    type(2026, "44,6");
    expect(onChange).toHaveBeenLastCalledWith({ 2026: 44.6, 2027: 900 });
    expect(field(2026)).toHaveValue("44,6");
  });

  it("gives every year the same rate at once, the years not simulated included", () => {
    const { onChange } = edit({ 2026: 44.6, 2027: 50, 2031: 70 });
    expect(field(EVERY)).toHaveValue("");
    type(EVERY, "100");
    expect(onChange).toHaveBeenLastCalledWith({ 2026: 100, 2027: 100, 2031: 100 });
    expect(field(2027)).toHaveValue("100");
    type(2027, "120");
    expect(field(EVERY)).toHaveValue("");
  });

  it("gives no rate, so that nothing runs, while the same rate every year cannot be read", () => {
    const { onChange } = edit({ 2026: 44.6, 2027: 44.6, 2031: 70 });
    type(EVERY, "1");
    type(EVERY, "1,000");
    expect(screen.getByRole("alert")).toHaveTextContent("Unclear: write 1000 or 1");
    expect(onChange).toHaveBeenLastCalledWith({ 2031: 1 });
    expect(screen.queryByText("Value required")).not.toBeInTheDocument();
    type(EVERY, "1000");
    expect(onChange).toHaveBeenLastCalledWith({ 2026: 1000, 2027: 1000, 2031: 1000 });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("reads a rate with its unit, and does not choose between a thousand and one", () => {
    const { onChange } = edit({ 2026: 44.6, 2027: 44.6 });
    type(2026, "1 044,6 €");
    expect(onChange).toHaveBeenLastCalledWith({ 2026: 1044.6, 2027: 44.6 });
    expect(field(2026)).toHaveValue("1 044,6 €");
    type(2026, "1.208");
    expect(onChange).toHaveBeenLastCalledWith({ 2027: 44.6 });
    expect(field(2026)).toHaveAccessibleDescription("Unclear: write 1208 or 1.2080");
  });

  it("keeps the rates of each year when the common one is cleared to write them", () => {
    const { onChange } = edit({ 2026: 44.6, 2027: 44.6 });
    type(EVERY, "");
    expect(onChange).not.toHaveBeenCalled();
    expect([field(EVERY).value, field(2026).value]).toEqual(["", "44.6"]);
  });

  it("shows the rates of another policy as soon as it receives them", () => {
    const { open } = edit({ 2026: 500, 2027: 500 });
    type(2026, "600");
    open({ 2026: 10, 2027: 20 });
    expect([field(2026).value, field(2027).value, field(EVERY).value]).toEqual(["10", "20", ""]);
  });
});
