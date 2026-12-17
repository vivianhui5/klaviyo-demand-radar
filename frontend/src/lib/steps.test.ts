import { describeStep } from "./steps";

describe("describeStep", () => {
  it("describes catalog updates field by field", () => {
    const step = {
      step: "catalog_metadata",
      sku: "SKU-1001",
      fields: { radar_promote: false, radar_substitutes: ["SKU-1011", "SKU-1016"] },
    };
    expect(describeStep(step)).toEqual({
      title: "Update catalog item SKU-1001",
      details: [
        ["Promote", "No"],
        ["Substitutes", "SKU-1011, SKU-1016"],
      ],
    });
  });

  it("describes list builds", () => {
    const step = { step: "list", label: "Boost", list_id: "dry-run:x", profiles: 1470 };
    expect(describeStep(step).title).toBe('Build list "Boost"');
    expect(describeStep(step).details).toContainEqual(["Profiles", "1,470"]);
  });

  it("falls back to listing unknown steps", () => {
    expect(describeStep({ step: "send_event", metric: "Radar Test" })).toEqual({
      title: "Send event",
      details: [["Metric", "Radar Test"]],
    });
  });
});
