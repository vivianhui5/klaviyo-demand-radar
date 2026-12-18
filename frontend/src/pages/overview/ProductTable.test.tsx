import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import type { ProductRow } from "../../api/types";
import { ProductTable } from "./ProductTable";

const base: ProductRow = {
  sku: "SKU-1001",
  name: "Seraphine Wrap Dress in Bordeaux",
  category: "Dresses",
  price: 141,
  image_url: "/products/sku-1001.svg",
  status: "short",
  on_hand: 196,
  runway_days: 5.06,
  stockout_date: "2027-01-01",
  earliest_restock: "2027-02-09",
  gap_days: 39,
  units_short: 1112.4,
  reorder_units: 492,
  excess_units: 0,
  surge_ratio: 1.536,
  revenue_at_risk: 160179.97,
  excess_capital: 0,
  lost_units_30d: 0,
  next_action: "Recommend in-stock alternatives",
};

const healthy: ProductRow = {
  ...base,
  sku: "SKU-1020",
  name: "Pearl stud earrings",
  image_url: null,
  status: "healthy",
  runway_days: null,
  gap_days: 0,
  surge_ratio: 1,
  revenue_at_risk: 0,
  next_action: null,
};

function renderTable(products: ProductRow[]) {
  render(
    <MemoryRouter>
      <ProductTable products={products} />
    </MemoryRouter>,
  );
}

describe("ProductTable", () => {
  it("renders one row per product in API order", () => {
    renderTable([base, healthy]);
    const [, first, second, ...rest] = screen.getAllByRole("row");
    expect(rest).toHaveLength(0);
    expect(first && within(first).getByText("Seraphine Wrap Dress in Bordeaux")).toBeInTheDocument();
    expect(second && within(second).getByText("Pearl stud earrings")).toBeInTheDocument();
  });

  it("shows the product image, or the category icon when there is none", () => {
    const { container } = render(
      <MemoryRouter>
        <ProductTable products={[base, healthy]} />
      </MemoryRouter>,
    );
    const images = container.querySelectorAll(".thumb img");
    expect(images).toHaveLength(1);
    expect(images[0]).toHaveAttribute("src", "/products/sku-1001.svg");
  });

  it("shows status, runway, restock gap and money at stake", () => {
    renderTable([base]);
    expect(screen.getByText("Supply short")).toBeInTheDocument();
    expect(screen.getByText("5 days")).toBeInTheDocument();
    expect(screen.getByText("39-day gap")).toBeInTheDocument();
    expect(screen.getByText("$160,180 at risk")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Recommend in-stock alternatives" })).toHaveAttribute(
      "href",
      "/products/SKU-1001",
    );
  });

  it("handles products that never run out and need no action", () => {
    renderTable([healthy]);
    expect(screen.getByText("Never runs out")).toBeInTheDocument();
    expect(screen.getByText("No action")).toBeInTheDocument();
  });

  it("sorts by a column when its header is clicked, and reverses on a second click", () => {
    renderTable([{ ...healthy, on_hand: 40 }, base]);
    const names = () =>
      screen
        .getAllByRole("row")
        .slice(1)
        .map((row) => row.querySelector(".prod-name")?.textContent);
    const header = screen.getByRole("button", { name: "On hand" });

    fireEvent.click(header);
    expect(names()).toEqual(["Seraphine Wrap Dress in Bordeaux", "Pearl stud earrings"]);
    expect(screen.getByRole("columnheader", { name: "On hand" })).toHaveAttribute(
      "aria-sort",
      "descending",
    );

    fireEvent.click(header);
    expect(names()).toEqual(["Pearl stud earrings", "Seraphine Wrap Dress in Bordeaux"]);
  });
});
