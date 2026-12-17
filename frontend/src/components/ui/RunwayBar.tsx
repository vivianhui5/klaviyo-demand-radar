import { formatDays } from "../../lib/format";
import type { Tone } from "../../lib/labels";
import "./RunwayBar.css";

/** A full bar means 90 or more days of stock. */
const FULL_RUNWAY_DAYS = 90;

/** Days of stock as a small bar plus text; `null` means it never runs out. */
export function RunwayBar({ days, tone }: { days: number | null; tone: Tone }) {
  const share = days === null ? 1 : Math.min(days / FULL_RUNWAY_DAYS, 1);
  return (
    <span className="runway-cell">
      <span className="runway" aria-hidden="true">
        <span className={`runway-${tone}`} style={{ width: `${share * 100}%` }} />
      </span>
      {formatDays(days)}
    </span>
  );
}
