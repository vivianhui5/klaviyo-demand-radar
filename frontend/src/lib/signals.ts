/** Choosing forecast signals: comparing selections and describing a backtest result. */
import type { ForecastSignal } from "../api/types";
import { formatPercent } from "./format";

/** A selection in a stable order, so equal choices compare and cache as equal. */
export function normalize(keys: Iterable<string>): string[] {
  return [...new Set(keys)].sort();
}

export function sameSelection(a: Iterable<string>, b: Iterable<string>): boolean {
  const x = normalize(a);
  const y = normalize(b);
  return x.length === y.length && x.every((key, i) => key === y[i]);
}

/** "Viewed product, Added to cart and Started checkout" */
export function listLabels(signals: ForecastSignal[]): string {
  const names = signals.map((s) => s.label);
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/** The range of leads among recommended signals, e.g. "3 to 9 days". */
export function leadRange(signals: ForecastSignal[]): string | null {
  const leads = signals.map((s) => s.lead_days).filter((d): d is number => d != null);
  if (leads.length === 0) return null;
  const lo = Math.min(...leads);
  const hi = Math.max(...leads);
  const unit = hi === 1 ? "day" : "days";
  return lo === hi ? `${lo} ${unit}` : `${lo} to ${hi} ${unit}`;
}

/** How a tested selection compares with the signals in use, in error points. */
export function verdict(tested: number, current: number): { text: string; better: boolean | null } {
  const diff = current - tested;
  if (Math.abs(diff) < 0.0005) return { text: "Same accuracy as the signals in use", better: null };
  const points = formatPercent(Math.abs(diff)).replace("%", " points");
  return diff > 0
    ? { text: `${points} less error than the signals in use`, better: true }
    : { text: `${points} more error than the signals in use`, better: false };
}

/** How closely a signal tracks orders at its lead, in words. Matches the backend's 0.3 bar. */
export function strength(correlation: number | null): "Strong" | "Moderate" | "Weak" | "None" {
  if (correlation == null) return "None";
  if (correlation >= 0.5) return "Strong";
  if (correlation >= 0.3) return "Moderate";
  return "Weak";
}
