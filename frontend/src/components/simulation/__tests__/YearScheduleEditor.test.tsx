// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { useState } from "react";
import { render, screen, fireEvent } from "@testing-library/react";

import { YearScheduleEditor as Editor } from "@/components/simulation/YearScheduleEditor";
import { readRate } from "@/utils/read-rate";

/** The editor with a parent that keeps the schedule, as step 1 does. */
function YearScheduleEditor({ schedule, onChange, unit }: Parameters<typeof Editor>[0]) {
  const [kept, setKept] = useState(schedule);
  return <Editor schedule={kept} unit={unit} onChange={(next) => { setKept(next); onChange(next); }} />;
}

describe("YearScheduleEditor", () => {
  it("renders existing schedule rows (AC-4)", () => {
    render(
      <YearScheduleEditor
        schedule={{ 2025: 50, 2026: 60 }}
        onChange={() => {}}
      />,
    );

    expect(screen.getByDisplayValue("2025")).toBeInTheDocument();
    expect(screen.getByDisplayValue("50")).toBeInTheDocument();
    expect(screen.getByDisplayValue("2026")).toBeInTheDocument();
    expect(screen.getByDisplayValue("60")).toBeInTheDocument();
  });

  it("shows Add Year button (AC-4)", () => {
    render(<YearScheduleEditor schedule={{}} onChange={() => {}} />);
    expect(screen.getByText(/Add Year/i)).toBeInTheDocument();
  });

  it("adds a new year row when Add Year clicked (AC-4)", () => {
    render(<YearScheduleEditor schedule={{ 2025: 50 }} onChange={() => {}} />);

    const before = screen.getAllByRole("textbox").length;
    fireEvent.click(screen.getByText(/Add Year/i));
    const after = screen.getAllByRole("textbox").length;
    expect(after).toBeGreaterThan(before);
  });

  it("removes a year row when remove button clicked (AC-4)", () => {
    render(
      <YearScheduleEditor
        schedule={{ 2025: 50, 2026: 60 }}
        onChange={() => {}}
      />,
    );

    const removeButtons = screen.getAllByTitle("Remove row");
    expect(removeButtons.length).toBe(2);
    fireEvent.click(removeButtons[0]);
    expect(screen.getAllByTitle("Remove row").length).toBe(1);
  });

  it("shows inline error for duplicate year (AC-4)", () => {
    render(
      <YearScheduleEditor
        schedule={{ 2025: 50, 2026: 60 }}
        onChange={() => {}}
      />,
    );

    // Change second row year to match first
    const yearInputs = screen.getAllByPlaceholderText("2026");
    fireEvent.change(yearInputs[1], { target: { value: "2025" } });
    expect(screen.getAllByText(/Duplicate year/i).length).toBeGreaterThan(0);
  });

  it("shows inline error for non-numeric value (AC-4)", () => {
    render(
      <YearScheduleEditor
        schedule={{ 2025: 50 }}
        onChange={() => {}}
      />,
    );

    const valueInput = screen.getByDisplayValue("50");
    fireEvent.change(valueInput, { target: { value: "abc" } });
    expect(screen.getByText(/Must be a number/i)).toBeInTheDocument();
  });

  it("calls onChange with updated schedule when valid values entered (AC-4)", () => {
    const onChange = vi.fn();
    render(
      <YearScheduleEditor
        schedule={{ 2025: 50 }}
        onChange={onChange}
      />,
    );

    const valueInput = screen.getByDisplayValue("50");
    fireEvent.change(valueInput, { target: { value: "75" } });
    expect(onChange).toHaveBeenCalledWith({ 2025: 75 });
  });

  it("shows unit in column header when provided (AC-4)", () => {
    render(
      <YearScheduleEditor
        schedule={{ 2025: 50 }}
        onChange={() => {}}
        unit="EUR/tCO2"
      />,
    );

    expect(screen.getByText(/EUR\/tCO2/)).toBeInTheDocument();
  });

  it("shows the new rates when it receives another schedule", () => {
    const { rerender } = render(<Editor schedule={{ 2026: 500, 2027: 500 }} onChange={() => {}} />);
    rerender(<Editor schedule={{ 2026: 10 }} onChange={() => {}} />);
    expect(screen.getAllByRole("textbox").map((input) => (input as HTMLInputElement).value)).toEqual(["2026", "10"]);
  });

  it("shows no rate when the policy has none", () => {
    render(<YearScheduleEditor schedule={{}} onChange={() => {}} />);
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("leaves out only the rows that cannot be read, and keeps the later changes", () => {
    const onChange = vi.fn();
    render(<YearScheduleEditor schedule={{ 2028: 55, 2029: 60, 2030: 65 }} onChange={onChange} />);
    fireEvent.change(screen.getByLabelText("Value for year 2029"), { target: { value: "" } });
    expect(onChange).toHaveBeenLastCalledWith({ 2028: 55, 2030: 65 });
    fireEvent.change(screen.getByLabelText("Value for year 2030"), { target: { value: "900" } });
    expect(onChange).toHaveBeenLastCalledWith({ 2028: 55, 2030: 900 });
    expect(screen.getByText("Value required")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Value for year 2029"), { target: { value: "70" } });
    expect(onChange).toHaveBeenLastCalledWith({ 2028: 55, 2029: 70, 2030: 900 });
  });

  it("keeps neither of two rows with the same year", () => {
    const onChange = vi.fn();
    render(<YearScheduleEditor schedule={{ 2026: 50, 2027: 60 }} onChange={onChange} />);
    fireEvent.change(screen.getByLabelText("Year 2"), { target: { value: "2026" } });
    expect(onChange).toHaveBeenLastCalledWith({});
  });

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
});
