/** Turns the forecast model into plain-English statements for the "why" panel. */
import type { SignalModel } from "../../api/types";
import { formatPercent } from "../../lib/format";

/** k:inventory within this share of the sales trend counts as "in line". */
const IN_LINE = 0.1;

/**
 * The signal's correlation with later orders. The API sends `strength` as the
 * squared correlation (share of variance explained), so take the root to compare
 * it with the correlations the Forecasting page shows.
 */
export function correlationOf(signal: SignalModel): number {
  return Math.sqrt(Math.min(Math.max(signal.strength, 0), 1));
}

export function trendSentence(surgeRatio: number): string {
  if (Math.abs(surgeRatio - 1) < IN_LINE) {
    return "Demand over the next two weeks is in line with the sales trend.";
  }
  const direction = surgeRatio > 1 ? "above" : "below";
  const pct = formatPercent(Math.abs(surgeRatio - 1), 0);
  return `Demand over the next two weeks is running ${pct} ${direction} the sales trend.`;
}

export function strongest(signals: SignalModel[]): SignalModel | undefined {
  return signals.reduce<SignalModel | undefined>(
    (best, s) => (best === undefined || s.strength > best.strength ? s : best),
    undefined,
  );
}

/** Sum of the last `days` values. */
export function sumLast(values: number[] | undefined, days: number): number {
  return (values ?? []).slice(-days).reduce((a, b) => a + b, 0);
}

/** Sum of the first `days` values. */
export function sumFirst(values: number[] | undefined, days: number): number {
  return (values ?? []).slice(0, days).reduce((a, b) => a + b, 0);
}
