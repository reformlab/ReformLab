// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { render, screen, fireEvent } from "@testing-library/react";

import { DataFusionWorkbench } from "@/components/screens/DataFusionWorkbench";
import { mockDataSources, mockMergeMethods } from "@/__tests__/mock-library";

function renderWorkbench() {
  return render(
    <DataFusionWorkbench
      sources={mockDataSources}
      methods={mockMergeMethods}
      initialResult={null}
      onPopulationGenerated={() => {}}
    />,
  );
}

describe("DataFusionWorkbench", () => {
  it("renders the workbench heading", () => {
    renderWorkbench();
    expect(screen.getByText("Data Fusion Workbench")).toBeInTheDocument();
  });

  it("shows the step navigation", () => {
    renderWorkbench();
    expect(screen.getByRole("navigation", { name: /workbench steps/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /1\. sources/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /2\. variables/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /3\. method/i })).toBeInTheDocument();
  });

  it("starts on the sources step", () => {
    renderWorkbench();
    expect(screen.getByRole("region", { name: /data source browser/i })).toBeInTheDocument();
  });

  it("shows source selection count", () => {
    renderWorkbench();
    expect(screen.getByText(/0 selected/i)).toBeInTheDocument();
  });

  it("prevents advancing to step 2 with fewer than 2 sources", () => {
    renderWorkbench();
    const nextButton = screen.getByRole("button", { name: /next/i });
    // Clicking next with 0 sources should show an error toast, not advance
    fireEvent.click(nextButton);
    // We remain on sources step
    expect(screen.getByRole("region", { name: /data source browser/i })).toBeInTheDocument();
  });

  it("advances to overlap step when 2 sources are selected", () => {
    renderWorkbench();

    // Click on first two dataset cards (from INSEE)
    const buttons = screen.getAllByRole("button", { pressed: false });
    fireEvent.click(buttons[0]);
    fireEvent.click(buttons[1]);

    // Click Next
    const nextButton = screen.getByRole("button", { name: /next/i });
    fireEvent.click(nextButton);

    // Should now be on overlap step
    expect(screen.getByRole("region", { name: /variable overlap/i })).toBeInTheDocument();
  });

  it("navigates back from overlap to sources", () => {
    renderWorkbench();

    // Select 2 sources and advance
    const buttons = screen.getAllByRole("button", { pressed: false });
    fireEvent.click(buttons[0]);
    fireEvent.click(buttons[1]);
    fireEvent.click(screen.getByRole("button", { name: /next/i }));

    // Now go back
    fireEvent.click(screen.getByRole("button", { name: /back/i }));
    expect(screen.getByRole("region", { name: /data source browser/i })).toBeInTheDocument();
  });
});
