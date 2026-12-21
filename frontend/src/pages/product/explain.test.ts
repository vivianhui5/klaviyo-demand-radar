import { describe, expect, it } from "vitest";
import type { SignalModel } from "../../api/types";
import { strength } from "../../lib/signals";
import { correlationOf, strongest, sumFirst, sumLast, trendSentence } from "./explain";

const signal = (name: string, r2: number): SignalModel => ({
  signal: name,
  lead_days: 5,
  conversion: 0.1,
  strength: r2,
});

describe("correlationOf", () => {
  it("turns the API's squared correlation back into a correlation", () => {
    expect(correlationOf(signal("carts", 0.25))).toBeCloseTo(0.5);
    expect(correlationOf(signal("carts", 0))).toBe(0);
    expect(correlationOf(signal("carts", 1.2))).toBe(1);
  });

  it("labels a signal the same way the Forecasting page does", () => {
    // r² 0.3 is r ≈ 0.55: strong on the Forecasting page, so strong here too.
    expect(strength(correlationOf(signal("carts", 0.3)))).toBe("Strong");
    expect(strength(correlationOf(signal("views", 0.16)))).toBe("Moderate");
    expect(strength(correlationOf(signal("views", 0.04)))).toBe("Weak");
  });
});

describe("trendSentence", () => {
  it("calls small differences in line", () => {
    expect(trendSentence(1.05)).toBe("Demand over the next two weeks is in line with the sales trend.");
  });

  it("says how far above or below the trend demand runs", () => {
    expect(trendSentence(1.4)).toBe("Demand over the next two weeks is running 40% above the sales trend.");
    expect(trendSentence(0.7)).toBe("Demand over the next two weeks is running 30% below the sales trend.");
  });
});

describe("strongest", () => {
  it("picks the signal with the highest strength", () => {
    expect(strongest([signal("views", 0.1), signal("carts", 0.4), signal("checkouts", 0.2)])?.signal).toBe(
      "carts",
    );
    expect(strongest([])).toBeUndefined();
  });
});

describe("sums", () => {
  it("adds up the first or last days", () => {
    expect(sumLast([1, 2, 3, 4], 2)).toBe(7);
    expect(sumFirst([1, 2, 3, 4], 2)).toBe(3);
    expect(sumLast(undefined, 14)).toBe(0);
  });
});
