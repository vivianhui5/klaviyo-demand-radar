import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { TourProvider } from "./Tour";

vi.mock("../../api/hooks", () => ({ useOverview: () => ({ data: undefined }) }));

// jsdom has no ResizeObserver; the tour only uses it to measure its card.
vi.stubGlobal(
  "ResizeObserver",
  class {
    observe() {}
    disconnect() {}
  },
);

function Where() {
  return <div data-testid="where">{useLocation().pathname}</div>;
}

function renderAt(url: string) {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <TourProvider>
        <Routes>
          <Route path="*" element={<Where />} />
        </Routes>
      </TourProvider>
    </MemoryRouter>,
  );
}

describe("TourProvider", () => {
  it("opens at the step in ?tour, shows that step's page and moves with the keyboard", async () => {
    renderAt("/forecasting?tour=2");
    expect(await screen.findByRole("heading", { name: "First, connect Klaviyo" })).toBeInTheDocument();
    expect(screen.getByTestId("where")).toHaveTextContent("/connect");
    expect(screen.getByText("Connect").closest("li")).toHaveAttribute("aria-current", "step");

    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(screen.getByRole("heading", { name: "Only the access it needs" })).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "ArrowLeft" });
    expect(screen.getByRole("heading", { name: "First, connect Klaviyo" })).toBeInTheDocument();

    // Esc hides the tour so the page can be used; the keys stop driving it until it's resumed.
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    fireEvent.keyDown(window, { key: "ArrowRight" });
    fireEvent.click(screen.getByRole("button", { name: "Resume tour" }));
    expect(screen.getByRole("heading", { name: "First, connect Klaviyo" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Hide the tour to look around" }));
    fireEvent.click(screen.getByRole("button", { name: "Close tour" }));
    expect(screen.queryByRole("region", { name: "Tour paused" })).not.toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("stays closed without ?tour", () => {
    renderAt("/");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
