import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { Action } from "../../api/types";
import { ActionCard } from "./ActionCard";

const action: Action = {
  key: "redirect_to_substitutes:SKU-1001",
  kind: "redirect_to_substitutes",
  mode: "calm",
  sku: "SKU-1001",
  title: "Recommend in-stock alternatives",
  rationale: "Sells out before the restock lands.",
  expected_units: 295,
  expected_revenue: 76429,
  params: {},
  brief: {
    headline: "Email 61 shoppers who looked at the dress and show them alternatives",
    why: "196 left at about 27.5 a day.",
    steps: ["Make a list of the 61 shoppers"],
    creates: ["List"],
  },
};

function renderCard(onRun = vi.fn()) {
  render(
    <MemoryRouter>
      <ActionCard action={action} liveEnabled busy={false} onRun={onRun} onSkip={vi.fn()} />
    </MemoryRouter>,
  );
  return onRun;
}

describe("ActionCard", () => {
  it("starts as one row with the headline, expected sales and run buttons", () => {
    renderCard();
    expect(screen.getByText(action.brief?.headline ?? "")).toBeInTheDocument();
    // The row shows the amount; the closed details repeat it next to the units.
    expect(screen.getAllByText("≈ $76,429")[0]).toBeVisible();
    expect(screen.getByRole("button", { name: `Run in Klaviyo: ${action.brief?.headline}` })).toBeVisible();
    expect(screen.getByText("196 left at about 27.5 a day.")).not.toBeVisible();
  });

  it("opens to show the details and closes again", () => {
    renderCard();
    const toggle = screen.getByRole("button", { name: /^Show details/ });
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("196 left at about 27.5 a day.")).toBeVisible();
    expect(screen.getByText("Make a list of the 61 shoppers")).toBeVisible();

    fireEvent.click(screen.getByRole("button", { name: /^Hide details/ }));
    expect(screen.getByText("196 left at about 27.5 a day.")).not.toBeVisible();
  });

  it("runs without opening", () => {
    const onRun = renderCard();
    fireEvent.click(screen.getByRole("button", { name: `Preview: ${action.brief?.headline}` }));
    expect(onRun).toHaveBeenCalledWith([action], true);
  });

  it("leaves out Skip where suggestions can't be set aside, and shows a failed run", () => {
    render(
      <MemoryRouter>
        <ActionCard
          action={{ ...action, last_status: "failed" }}
          liveEnabled={false}
          busy={false}
          onRun={vi.fn()}
          compact
        />
      </MemoryRouter>,
    );
    expect(screen.queryByRole("button", { name: /^Skip/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Run in Klaviyo/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Preview/ })).toBeInTheDocument();
    expect(screen.getByText("Failed")).toBeInTheDocument();
  });
});
