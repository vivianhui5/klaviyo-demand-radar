import { describe, expect, it } from "vitest";
import type { Action } from "../api/types";
import { actionState, byState } from "./actionState";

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
    expect(actionState({ ...base, last_status: "dry_run" })).toBe("previewed");
    expect(actionState({ ...base, last_status: "succeeded" })).toBe("done");
    expect(actionState({ ...base, last_status: "skipped" })).toBe("done");
    expect(actionState({ ...base, last_status: "failed" })).toBe("to_review");
  });

  it("puts a skipped suggestion under skipped whatever its last run", () => {
    expect(actionState({ ...base, last_status: "dry_run", skipped_at: "2026-12-18" })).toBe(
      "skipped",
    );
  });

  it("groups actions by state", () => {
    const groups = byState([base, { ...base, key: "b", last_status: "dry_run" }]);
    expect(groups.to_review).toHaveLength(1);
    expect(groups.previewed).toHaveLength(1);
    expect(groups.done).toHaveLength(0);
  });
});
