import type { Action } from "../../api/types";
import { ActionMeta } from "./ActionMeta";
import { RunButtons } from "./RunButtons";
import "./ActionList.css";

interface ActionListProps {
  actions: Action[];
  liveEnabled: boolean;
  busy: boolean;
  onRun: (actions: Action[], dryRun: boolean) => void;
}

/** Numbered list of a product's planned actions, each with Preview / Run. */
export function ActionList({ actions, liveEnabled, busy, onRun }: ActionListProps) {
  return (
    <ol className="action-list">
      {actions.map((action, i) => (
        <li key={action.key} className="action">
          <span className="action-step" aria-hidden="true">
            {i + 1}
          </span>
          <div>
            <div className="action-title">{action.brief?.headline ?? action.title}</div>
            {action.brief && action.brief.steps.length > 0 ? (
              <ul className="action-desc">
                {action.brief.steps.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ul>
            ) : (
              <p className="action-desc">{action.rationale}</p>
            )}
            <ActionMeta action={action} />
          </div>
          <RunButtons action={action} liveEnabled={liveEnabled} busy={busy} onRun={onRun} />
        </li>
      ))}
    </ol>
  );
}
