/**
 * Number, currency and date formatting. Every user-facing figure goes through
 * these helpers so the app formats consistently. The locale is fixed so the
 * demo reads the same on every machine.
 */
const LOCALE = "en-US";

const integer = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
const currency = new Intl.NumberFormat(LOCALE, {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});
const preciseCurrency = new Intl.NumberFormat(LOCALE, { style: "currency", currency: "USD" });
const shortDate = new Intl.DateTimeFormat(LOCALE, { month: "short", day: "numeric" });
const longDate = new Intl.DateTimeFormat(LOCALE, {
  month: "short",
  day: "numeric",
  year: "numeric",
});
const dateTime = new Intl.DateTimeFormat(LOCALE, {
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});

/** 1234.6 -> "1,235" */
export function formatNumber(value: number): string {
  return integer.format(value);
}

/** 56062.99 -> "$56,063"; pass `cents` for unit prices ("$54.11"). */
export function formatCurrency(value: number, { cents = false } = {}): string {
  return (cents ? preciseCurrency : currency).format(value);
}

/** A ratio as a percentage: 0.2355 -> "23.6%". */
export function formatPercent(ratio: number, digits = 1): string {
  return new Intl.NumberFormat(LOCALE, {
    style: "percent",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(ratio);
}

/** A multiplier as a signed change: 1.536 -> "+54%", 0.77 -> "-23%". */
export function formatChange(multiplier: number): string {
  const pct = Math.round((multiplier - 1) * 100);
  return pct > 0 ? `+${pct}%` : `${pct}%`;
}

/** Days of stock; `null` means stock never runs out at forecast demand. */
export function formatDays(days: number | null): string {
  if (days === null) return "Never runs out";
  const whole = Math.round(days);
  return `${formatNumber(whole)} ${whole === 1 ? "day" : "days"}`;
}

/**
 * Parse an ISO calendar date ("2027-02-09") as a local date. `new Date()` would
 * read it as UTC midnight, which shows the previous day west of Greenwich.
 */
export function parseDate(iso: string): Date {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!match) throw new RangeError(`Not an ISO date: ${iso}`);
  return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
}

/** "2027-02-09" -> "Feb 9" */
export function formatShortDate(iso: string): string {
  return shortDate.format(parseDate(iso));
}

/** "2027-02-09" -> "Feb 9, 2027" */
export function formatDate(iso: string): string {
  return longDate.format(parseDate(iso));
}

/** A full timestamp in the viewer's time zone: "Dec 17, 4:23 PM". */
export function formatDateTime(iso: string): string {
  return dateTime.format(new Date(iso));
}
