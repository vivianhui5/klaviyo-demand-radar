import type { Action } from "../../api/types";
import { Button } from "../ui/Button";

interface RunButtonsProps {
  action: Action;
  liveEnabled: boolean;
  busy: boolean;
  onRun: (actions: Action[], dryRun: boolean) => void;
}

/** "Preview" (dry run) always; "Run" only once a Klaviyo account is connected. */
export function RunButtons({ action, liveEnabled, busy, onRun }: RunButtonsProps) {
  return (
    <div className="run-buttons">
      <Button
        size="sm"
        icon="eye"
        disabled={busy}
        aria-label={`Preview: ${action.title}`}
        onClick={() => {
          onRun([action], true);
        }}
      >
        Preview
      </Button>
      {liveEnabled && (
        <Button
          size="sm"
          variant="primary"
          disabled={busy}
          aria-label={`Run in Klaviyo: ${action.title}`}
          onClick={() => {
            onRun([action], false);
          }}
        >
          Run
        </Button>
      )}
    </div>
  );
}
