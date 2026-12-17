import {
  formatChange,
  formatCurrency,
  formatDate,
  formatDays,
  formatNumber,
  formatPercent,
  formatShortDate,
  parseDate,
} from "./format";

describe("formatNumber", () => {
  it("rounds and groups thousands", () => {
    expect(formatNumber(1234.6)).toBe("1,235");
    expect(formatNumber(0)).toBe("0");
  });
});

describe("formatCurrency", () => {
  it("drops cents by default", () => {
    expect(formatCurrency(56062.99)).toBe("$56,063");
  });

  it("keeps cents when asked", () => {
    expect(formatCurrency(54.1, { cents: true })).toBe("$54.10");
  });
});

describe("formatPercent", () => {
  it("formats a ratio with one decimal by default", () => {
    expect(formatPercent(0.2355)).toBe("23.6%");
    expect(formatPercent(0.2094, 0)).toBe("21%");
  });
});

describe("formatChange", () => {
  it("signs increases and decreases", () => {
    expect(formatChange(1.536)).toBe("+54%");
    expect(formatChange(0.77)).toBe("-23%");
    expect(formatChange(1)).toBe("0%");
  });
});

describe("formatDays", () => {
  it("pluralises and rounds", () => {
    expect(formatDays(5.06)).toBe("5 days");
    expect(formatDays(1.2)).toBe("1 day");
    expect(formatDays(337.54)).toBe("338 days");
  });

  it("treats null as a runway that never ends", () => {
    expect(formatDays(null)).toBe("Never runs out");
  });
});

describe("dates", () => {
  it("parses ISO dates as local calendar days", () => {
    const d = parseDate("2027-02-09");
    expect([d.getFullYear(), d.getMonth(), d.getDate()]).toEqual([2027, 1, 9]);
  });

  it("rejects malformed input", () => {
    expect(() => parseDate("soon")).toThrow(RangeError);
  });

  it("formats short and long dates", () => {
    expect(formatShortDate("2027-02-09")).toBe("Feb 9");
    expect(formatDate("2026-12-26")).toBe("Dec 26, 2026");
  });
});
