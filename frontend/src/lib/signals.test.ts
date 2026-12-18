import { describe, expect, it } from "vitest";
import type { ForecastSignal } from "../api/types";
import { leadRange, listLabels, normalize, sameSelection, strength, verdict } from "./signals";

const signal = (key: string, label: string, lead_days: number | null): ForecastSignal => ({
  key,
  label,
  lead_days,
  shoppers: 10,
  products: 2,
  correlation: 0.5,
  recommended: true,
  active: false,
  note: "",
});

describe("selections", () => {
  it("ignores order and duplicates", () => {
    expect(normalize(["views", "carts", "views"])).toEqual(["carts", "views"]);
    expect(sameSelection(["views", "carts"], ["carts", "views"])).toBe(true);
    expect(sameSelection(["views"], ["views", "carts"])).toBe(false);
  });
});

describe("recommendation text", () => {
  it("joins names in plain English", () => {
    expect(listLabels([signal("views", "Viewed Product", 9)])).toBe("Viewed Product");
    expect(
      listLabels([signal("a", "A", 1), signal("b", "B", 2), signal("c", "C", 3)]),
    ).toBe("A, B and C");
  });

  it("gives the span of leads", () => {
    expect(leadRange([signal("a", "A", 3), signal("b", "B", 9), signal("c", "C", null)])).toBe(
      "3 to 9 days",
    );
    expect(leadRange([signal("a", "A", 1)])).toBe("1 day");
    expect(leadRange([signal("a", "A", null)])).toBeNull();
  });
});

describe("verdict", () => {
  it("compares error in percentage points", () => {
    expect(verdict(0.15, 0.18)).toEqual({ text: "3.0 points less error than the signals in use", better: true });
    expect(verdict(0.2, 0.18).better).toBe(false);
    expect(verdict(0.18, 0.18).better).toBeNull();
  });
});

describe("strength", () => {
  it("puts correlation into words", () => {
    expect(strength(0.62)).toBe("Strong");
    expect(strength(0.3)).toBe("Moderate");
    expect(strength(0.1)).toBe("Weak");
    expect(strength(null)).toBe("None");
  });
});
