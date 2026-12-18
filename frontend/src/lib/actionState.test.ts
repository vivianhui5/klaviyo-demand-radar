import { describe, expect, it } from "vitest";
import type { Action } from "../api/types";
import { GOALS, actionState, byState, groupByProduct } from "./actionState";

const base = {
  key: "k",
  kind: "boost_viewers",
  mode: "boost",
  sku: "SKU-1",
  title: "t",
  rationale: "r",
  expected_units: 1,
  expected_revenue: 10,
  params: {},
} as Action;

describe("actionState", () => {
  it("reads the last run and skip", () => {
    expect(actionState(base)).toBe("to_review");
    expect(actionState({ ...base, last_status: "dry_run" })).toBe("to_review");
    expect(actionState({ ...base, last_status: "succeeded" })).toBe("done");
    expect(actionState({ ...base, last_status: "skipped" })).toBe("done");
    expect(actionState({ ...base, last_status: "failed" })).toBe("to_review");
  });

  it("puts a skipped suggestion under skipped whatever its last run", () => {
    expect(actionState({ ...base, last_status: "dry_run", skipped_at: "2026-12-18" })).toBe(
      "skipped",
    );
  });

  it("keeps a previewed suggestion open, since a preview changes nothing in Klaviyo", () => {
    const groups = byState([
      base,
      { ...base, key: "b", last_status: "dry_run" },
      { ...base, key: "c", last_status: "succeeded" },
    ]);
    expect(groups.to_review.map((a) => a.key)).toEqual(["k", "b"]);
    expect(groups.done.map((a) => a.key)).toEqual(["c"]);
    expect(groups.skipped).toHaveLength(0);
  });
});

describe("GOALS", () => {
  it("gives each Klaviyo planning mode one tab and leaves purchase orders out", () => {
    expect(GOALS.map((g) => g.mode)).toEqual(["calm", "boost", "recover"]);
    expect(GOALS.map((g) => g.label)).toEqual(["Slow down", "Sell more", "Win back"]);
  });
});

describe("groupByProduct", () => {
  it("stacks actions by product, biggest product and biggest action first", () => {
    const groups = groupByProduct([
      { ...base, key: "a1", sku: "A", expected_revenue: 10 },
      { ...base, key: "b1", sku: "B", expected_revenue: 30 },
      { ...base, key: "a2", sku: "A", expected_revenue: 25 },
    ]);
    expect(groups.map((g) => [g.sku, g.expectedRevenue])).toEqual([
      ["A", 35],
      ["B", 30],
    ]);
    expect(groups[0]?.actions.map((a) => a.key)).toEqual(["a2", "a1"]);
  });
});
