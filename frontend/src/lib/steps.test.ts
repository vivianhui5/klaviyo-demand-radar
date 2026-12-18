import { describeStep, klaviyoLinks } from "./steps";

describe("describeStep", () => {
  it("names the product and its substitutes in catalog updates", () => {
    const step = {
      step: "catalog_metadata",
      sku: "SKU-1001",
      product: "Seraphine Wrap Dress in Bordeaux",
      fields: { radar_promote: false, radar_substitutes: "SKU-1011,SKU-1016" },
      names: { "SKU-1011": "Audrey Sheath Dress in Onyx" },
    };
    expect(describeStep(step)).toEqual({
      title: "Update Seraphine Wrap Dress in Bordeaux in the Klaviyo catalog",
      details: [
        ["Promote", "No"],
        ["Substitutes", "Audrey Sheath Dress in Onyx (SKU-1011), SKU-1016"],
      ],
    });
  });

  it("says who a list reaches and links live lists to Klaviyo", () => {
    const step = {
      step: "list",
      label: "Substitutes",
      audience: "shoppers who viewed Seraphine Wrap Dress in Bordeaux but didn't buy",
      list_id: "RDZ7gK",
      profiles: 1470,
    };
    const { title, details, link } = describeStep(step);
    expect(title).toBe(
      "Show substitutes to shoppers who viewed Seraphine Wrap Dress in Bordeaux but didn't buy",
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
      product: "Seraphine Wrap Dress in Bordeaux",
      flow_id: "F1",
      subject: "Still thinking about it?",
    };
    const { title, details, link } = describeStep(step);
    expect(title).toBe("Draft an email flow for Seraphine Wrap Dress in Bordeaux");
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

describe("klaviyoLinks", () => {
  it("links each list and flow a run created, and the catalog once", () => {
    const links = klaviyoLinks([
      { step: "catalog_metadata", sku: "SKU-1", fields: { radar_promote: false } },
      { step: "catalog_metadata", sku: "SKU-2", fields: { radar_promote: false } },
      { step: "list", label: "Substitutes", list_id: "AbC123", profiles: 4 },
      { step: "flow", flow_id: "Fl0w", subject: "Back soon" },
    ]);
    expect(links.map((l) => l.label)).toEqual([
      "Open list in Klaviyo",
      "Open flow in Klaviyo",
      "Open catalog in Klaviyo",
    ]);
    expect(links[0]?.href).toBe("https://www.klaviyo.com/list/AbC123");
  });

  it("has nothing to open for a purchase order or an empty list", () => {
    expect(
      klaviyoLinks([
        { step: "purchase_order", sku: "SKU-1", quantity: 10, expedite: false },
        { step: "list", label: "Boost", list_id: null, profiles: 0 },
      ]),
    ).toEqual([]);
  });
});
