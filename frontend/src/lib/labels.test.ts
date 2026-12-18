import { describe, expect, it } from "vitest";
import { runStatusMeta } from "./labels";

describe("runStatusMeta", () => {
  it("reads Done for a live run, and for a repeat that was refused as already run", () => {
    expect(runStatusMeta("succeeded").label).toBe("Done");
    expect(runStatusMeta("skipped")).toEqual(runStatusMeta("succeeded"));
  });
});
