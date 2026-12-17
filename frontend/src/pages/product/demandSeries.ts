/** Builds the series for the product demand chart from history and forecast. */
import type { Forecast, History, ProductRow } from "../../api/types";

/** Days of history shown before today. */
const HISTORY_DAYS = 60;

interface Range {
  from: number;
  to: number;
}

export interface DemandSeries {
  dates: string[];
  actual: (number | null)[];
  radar: (number | null)[];
  baseline: (number | null)[];
  todayIndex: number;
  /** Past days the product was out of stock. */
  pastStockouts: Range[];
  /** Forecast days between the projected sellout and the restock. */
  projectedStockout: Range | null;
  restockIndex: number | null;
}

/** Contiguous runs of `true` in `flags`, as inclusive index ranges. */
export function runs(flags: boolean[]): Range[] {
  const out: Range[] = [];
  let start: number | null = null;
  for (let i = 0; i <= flags.length; i++) {
    const flag = flags[i] ?? false;
    if (flag && start === null) start = i;
    if (!flag && start !== null) {
      out.push({ from: start, to: i - 1 });
      start = null;
    }
  }
  return out;
}

export function buildDemandSeries(
  product: ProductRow,
  history: History,
  forecast: Forecast,
  historyDays = HISTORY_DAYS,
): DemandSeries {
  const skip = Math.max(0, history.dates.length - historyDays);
  const pastDates = history.dates.slice(skip);
  const orders = history.orders.slice(skip);
  const todayIndex = pastDates.length - 1;
  const lastActual = orders[todayIndex] ?? null;
  const pastGap = pastDates.map((_, i) => (i === todayIndex ? lastActual : null));
  const futureGap = forecast.dates.map(() => null);

  const dates = [...pastDates, ...forecast.dates];
  const indexOf = (date: string | null) => {
    const i = date === null ? -1 : dates.indexOf(date);
    return i === -1 ? null : i;
  };

  const restockIndex = indexOf(product.earliest_restock);
  const selloutIndex = product.on_hand <= 0 ? todayIndex + 1 : indexOf(product.stockout_date);
  const projectedStockout =
    selloutIndex !== null && (restockIndex === null || selloutIndex < restockIndex)
      ? { from: selloutIndex, to: (restockIndex ?? dates.length) - 1 }
      : null;

  return {
    dates,
    actual: [...orders, ...futureGap],
    // Forecast lines start at today's actual so they join the history line.
    radar: [...pastGap, ...forecast.radar],
    baseline: [...pastGap, ...forecast.baseline],
    todayIndex,
    pastStockouts: runs(history.in_stock.slice(skip).map((inStock) => !inStock)),
    projectedStockout,
    restockIndex,
  };
}

/** Mean of the first `days` values. */
export function meanOf(values: (number | null)[], days: number): number {
  const window = values.slice(0, days).filter((v): v is number => v !== null);
  return window.length ? window.reduce((a, b) => a + b, 0) / window.length : 0;
}
