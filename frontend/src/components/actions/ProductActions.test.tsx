import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { Action } from "../../api/types";
import { groupByProduct } from "../../lib/actionState";
import { ProductActions } from "./ProductActions";

const base: Action = {
  key: "redirect_to_substitutes:SKU-1001",
  kind: "redirect_to_substitutes",
  mode: "calm",
  sku: "SKU-1001",
  title: "Recommend in-stock alternatives",
  rationale: "Sells out before the restock lands.",
  expected_units: 295,
  expected_revenue: 76429,
  params: {},
};
const vip: Action = {
  ...base,
  key: "vip_early_access:SKU-1001",
  kind: "vip_early_access",
  title: "Give VIPs early access",
  expected_revenue: 50764,
};

describe("ProductActions", () => {
  it("names the product once, totals its actions and previews them together", () => {
    const onRun = vi.fn();
    const [group] = groupByProduct([vip, base]);
    if (!group) throw new Error("expected one group");
    render(
      <MemoryRouter>
        <ProductActions group={group} liveEnabled busy={false} onRun={onRun} onSkip={vi.fn()} />
      </MemoryRouter>,
    );
    const card = screen.getByRole("region", { name: "SKU-1001" });
    expect(within(card).getAllByRole("link", { name: "SKU-1001" })).toHaveLength(1);
    expect(within(card).getByText("2 actions")).toBeInTheDocument();
    expect(within(card).getByText("≈ $127,193")).toBeInTheDocument();
    const rows = within(card).getAllByRole("article");
    expect(rows.map((r) => r.getAttribute("aria-label"))).toEqual([
      "Recommend in-stock alternatives",
      "Give VIPs early access",
    ]);

    fireEvent.click(within(card).getByRole("button", { name: /Preview all 2 actions/ }));
    expect(onRun).toHaveBeenCalledWith([base, vip], true);
  });
});
