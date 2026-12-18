import { describeStep } from "./steps";

describe("describeStep", () => {
  it("names the product and its substitutes in catalog updates", () => {
    const step = {
      step: "catalog_metadata",
      sku: "SKU-1001",
      product: "Wrap midi dress, emerald",
      fields: { radar_promote: false, radar_substitutes: "SKU-1011,SKU-1016" },
      names: { "SKU-1011": "Slip dress, navy" },
    };
    expect(describeStep(step)).toEqual({
      title: "Update Wrap midi dress, emerald in the Klaviyo catalog",
      details: [
        ["Promote", "No"],
        ["Substitutes", "Slip dress, navy (SKU-1011), SKU-1016"],
      ],
    });
  });

  it("says who a list reaches and links live lists to Klaviyo", () => {
    const step = {
      step: "list",
      label: "Substitutes",
      audience: "shoppers who viewed Wrap midi dress, emerald but didn't buy",
      list_id: "RDZ7gK",
      profiles: 1470,
    };
    const { title, details, link } = describeStep(step);
    expect(title).toBe(
      "Show substitutes to shoppers who viewed Wrap midi dress, emerald but didn't buy",
    );
    expect(details).toContainEqual(["Profiles", "1,470"]);
    expect(link).toEqual({
      label: "Open list in Klaviyo",
      href: "https://www.klaviyo.com/list/RDZ7gK",
    });
  });

  it("has no link for dry runs or runs logged before names were added", () => {
    const step = { step: "list", label: "Boost", list_id: "dry-run:x", profiles: 3 };
    expect(describeStep(step).title).toBe('Build list "Boost"');
    expect(describeStep(step).link).toBeUndefined();
  });

  it("describes draft flows", () => {
    const step = {
      step: "flow",
      product: "Wrap midi dress, emerald",
      flow_id: "F1",
      subject: "Still thinking about it?",
    };
    const { title, details, link } = describeStep(step);
    expect(title).toBe("Draft an email flow for Wrap midi dress, emerald");
    expect(details).toContainEqual(["Subject", "Still thinking about it?"]);
    expect(link?.href).toBe("https://www.klaviyo.com/flow/F1/edit");
  });

  it("falls back to listing unknown steps", () => {
    expect(describeStep({ step: "send_event", metric: "Radar Test" })).toEqual({
      title: "Send event",
      details: [["Metric", "Radar Test"]],
    });
  });
});
