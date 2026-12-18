import { describe, expect, it } from "vitest";
import { runStatusMeta } from "./labels";

describe("runStatusMeta", () => {
  it("calls a successful dry run a preview", () => {
    expect(runStatusMeta("succeeded", true).label).toBe("Previewed");
  });

  it("reads Done for a live run, and for a repeat that was refused as already run", () => {
    expect(runStatusMeta("succeeded").label).toBe("Done");
    expect(runStatusMeta("skipped")).toEqual(runStatusMeta("succeeded"));
  });
});
