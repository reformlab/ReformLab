// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { render, screen, fireEvent } from "@testing-library/react";

import { MergeMethodSelector } from "@/components/simulation/MergeMethodSelector";
import { mockMergeMethods } from "@/__tests__/mock-library";

describe("MergeMethodSelector", () => {
  const noop = () => {};

  it("renders the merge methods (AC-3)", () => {
    render(
      <MergeMethodSelector
        methods={mockMergeMethods}
        selectedMethodId="uniform"
        onSelectMethod={noop}
      />,
    );

    expect(screen.getByText("Uniform Distribution")).toBeInTheDocument();
    expect(screen.getByText("Conditional Sampling")).toBeInTheDocument();
  });

  it("shows plain-language description for selected method (AC-3)", () => {
    render(
      <MergeMethodSelector
        methods={mockMergeMethods}
        selectedMethodId="uniform"
        onSelectMethod={noop}
      />,
    );

    // Selected method shows assumption, when_appropriate, tradeoff
    expect(screen.getByText(/Assumption/)).toBeInTheDocument();
    expect(screen.getByText(/When appropriate/)).toBeInTheDocument();
    expect(screen.getByText(/Trade-off/)).toBeInTheDocument();
  });

  it("calls onSelectMethod with the method id when clicked (AC-3)", () => {
    const onSelect = vi.fn();
    render(
      <MergeMethodSelector
        methods={mockMergeMethods}
        selectedMethodId="uniform"
        onSelectMethod={onSelect}
      />,
    );

    const ipfButton = screen.getByRole("button", { name: /conditional sampling/i });
    fireEvent.click(ipfButton);
    expect(onSelect).toHaveBeenCalledWith("conditional");
  });

  it("marks the selected method button as pressed (AC-3)", () => {
    render(
      <MergeMethodSelector
        methods={mockMergeMethods}
        selectedMethodId="conditional"
        onSelectMethod={noop}
      />,
    );

    const conditional = screen.getByRole("button", { name: /conditional sampling/i });
    expect(conditional).toHaveAttribute("aria-pressed", "true");
  });
});
