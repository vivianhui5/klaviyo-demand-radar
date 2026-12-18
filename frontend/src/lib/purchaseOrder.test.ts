import { describe, expect, it } from "vitest";
import type { PurchaseOrder } from "../api/types";
import { supplierEmail } from "./purchaseOrder";

const line: PurchaseOrder["lines"][number] = {
  sku: "SKU-1016",
  name: "Ines Knit Midi Dress in Oat",
  category: "Dresses",
  quantity: 40,
  unit_cost: 95,
  total: 3800,
  expedite: true,
  arrives: "2027-01-09",
};
const order: PurchaseOrder = { supplier: "Studio Ferrante", total: 3800, lines: [line] };

describe("supplierEmail", () => {
  it("lists every line, asks to rush flagged items and signs with the store", () => {
    const { subject, body } = supplierEmail(order, "Monday's Best");
    expect(subject).toBe("Purchase order from Monday's Best: 40 units");
    expect(body).toContain("Hello Studio Ferrante team,");
    expect(body).toContain("- Ines Knit Midi Dress in Oat (SKU-1016): 40 units at $95.00, $3,800 (rush)");
    expect(body).toContain("Could you rush the item");
    expect(body.trim().endsWith("Monday's Best")).toBe(true);
  });

  it("asks for an ideal date when nothing is rushed", () => {
    const calm = { ...order, lines: [{ ...line, expedite: false }] };
    expect(supplierEmail(calm, "Shop").body).toContain("would be ideal");
  });
});
