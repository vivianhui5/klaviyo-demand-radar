import { describe, expect, it } from "vitest";
import { CHAPTERS, STEPS, routeOf, stepAt } from "./steps";

// Every component's source, to check the tour's anchors still exist after a refactor.
const SOURCES = import.meta.glob<string>(["../../**/*.tsx", "!../../**/*.test.tsx"], {
  query: "?raw",
  import: "default",
  eager: true,
});

describe("tour steps", () => {
  it("has an anchor in the app for every step that spotlights something", () => {
    const code = Object.values(SOURCES).join("\n");
    const targets = STEPS.flatMap((s) => (s.target === undefined ? [] : [s.target].flat()));
    for (const target of targets) {
      const step = { target };
      const anchored =
        code.includes(`"${step.target}"`) &&
        (code.includes(`data-tour="${step.target}"`) ||
          code.includes(`tour="${step.target}"`) ||
          code.includes(`tour: "${step.target}"`) ||
          code.includes(`"${step.target}" : undefined`));
      expect(anchored, `no data-tour anchor for "${step.target}"`).toBe(true);
    }
  });

  it("walks the chapters in order and only navigates with a link to click", () => {
    const chapters = STEPS.map((s) => s.chapter);
    expect([...chapters].sort((a, b) => a - b)).toEqual(chapters);
    expect(new Set(chapters).size).toBe(CHAPTERS.length);
    for (const step of STEPS.filter((s) => s.click)) expect(step.target).toBeDefined();
  });

  it("routes the product steps to the product the user opened", () => {
    const ctx = { summary: undefined, productPath: "/products/SKU-1" };
    const productSteps = STEPS.filter((s) => typeof s.route === "function");
    expect(productSteps.length).toBeGreaterThan(0);
    for (const step of productSteps) expect(routeOf(step, ctx)).toBe("/products/SKU-1");
  });

  it("refuses a step that does not exist", () => {
    expect(() => stepAt(STEPS.length)).toThrow(RangeError);
  });
});
