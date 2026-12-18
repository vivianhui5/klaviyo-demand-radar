import type { Action } from "../../api/types";
import { formatCurrency, formatNumber } from "../../lib/format";
import { runStatusMeta } from "../../lib/labels";
import { Tag } from "../ui/Tag";

/** Klaviyo objects changed, expected impact and the last run's outcome. */
export function ActionMeta({ action }: { action: Action }) {
  return (
    <div className="action-meta">
      {(action.brief?.creates ?? []).map((object) => (
        <span key={object} className="kbadge">
          {object}
        </span>
      ))}
      {action.expected_revenue > 0 && (
        <span>
          About {formatCurrency(action.expected_revenue)} · {formatNumber(action.expected_units)}{" "}
          units
        </span>
      )}
      {/* A preview changed nothing, so only a real run's outcome (e.g. failed) is shown. */}
      {action.last_status && action.last_status !== "dry_run" && (
        <Tag meta={runStatusMeta(action.last_status)} />
      )}
    </div>
  );
}
