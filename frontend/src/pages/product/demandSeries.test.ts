import type { Forecast, History, ProductRow } from "../../api/types";
import { buildDemandSeries, runs } from "./demandSeries";

describe("runs", () => {
  it("finds contiguous true ranges", () => {
    expect(runs([false, true, true, false, true])).toEqual([
      { from: 1, to: 2 },
      { from: 4, to: 4 },
    ]);
  });
});

describe("buildDemandSeries", () => {
  const history = {
    dates: ["2026-12-24", "2026-12-25", "2026-12-26"],
    orders: [10, 12, 14],
    in_stock: [true, false, true],
    on_hand: [30, 20, 6],
    signals: {},
  } satisfies History;
  const forecast = {
    dates: ["2026-12-27", "2026-12-28", "2026-12-29", "2026-12-30"],
    radar: [15, 16, 17, 18],
    baseline: [11, 11, 11, 11],
    contributions: {},
  } satisfies Forecast;
  const product = {
    on_hand: 6,
    stockout_date: "2026-12-28",
    earliest_restock: "2026-12-30",
  } as ProductRow;

  it("joins history and forecast at today", () => {
    const s = buildDemandSeries(product, history, forecast, 2);
    expect(s.dates).toHaveLength(6);
    expect(s.todayIndex).toBe(1);
    expect(s.actual).toEqual([12, 14, null, null, null, null]);
    expect(s.radar).toEqual([null, 14, 15, 16, 17, 18]);
  });

  it("marks past and projected stockouts and the restock", () => {
    const s = buildDemandSeries(product, history, forecast, 2);
    expect(s.pastStockouts).toEqual([{ from: 0, to: 0 }]);
    expect(s.projectedStockout).toEqual({ from: 3, to: 4 });
    expect(s.restockIndex).toBe(5);
  });
});
