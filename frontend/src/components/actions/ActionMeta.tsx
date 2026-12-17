import type { Action } from "../../api/types";
import { formatCurrency, formatNumber } from "../../lib/format";
import { kindObjects, runStatusMeta } from "../../lib/labels";
import { Tag } from "../ui/Tag";

/** Klaviyo objects touched, expected impact and the last run's outcome. */
export function ActionMeta({ action }: { action: Action }) {
  return (
    <div className="action-meta">
      {kindObjects(action.kind).map((object) => (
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
      {action.last_status && <Tag meta={runStatusMeta(action.last_status)} />}
    </div>
  );
}
