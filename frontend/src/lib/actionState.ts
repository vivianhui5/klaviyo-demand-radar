import type { Action, Mode } from "../api/types";

/** Where a suggestion stands: not looked at, previewed, done in Klaviyo, or set aside. */
export type ActionState = "to_review" | "previewed" | "done" | "skipped";

export function actionState(action: Action): ActionState {
  if (action.skipped_at) return "skipped";
  // A live run that was refused as "already done" still means it's done.
  if (action.last_status === "succeeded" || action.last_status === "skipped") return "done";
  if (action.last_status === "dry_run") return "previewed";
  return "to_review"; // never run, or the last live run failed
}

export function byState(actions: Action[]): Record<ActionState, Action[]> {
  const out: Record<ActionState, Action[]> = { to_review: [], previewed: [], done: [], skipped: [] };
  for (const action of actions) out[actionState(action)].push(action);
  return out;
}

/** What a product's situation is called on the action filters, by planning mode. */
export const SITUATION: Record<Mode, { label: string; icon: string }> = {
  calm: { label: "Running low", icon: "alert-triangle" },
  recover: { label: "Sold out", icon: "circle-x" },
  boost: { label: "Too much stock", icon: "stack-2" },
  supply: { label: "Restock", icon: "truck" },
};
