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

/**
 * The Klaviyo actions page groups suggestions by what they do to demand, one group
 * per planning mode that acts through Klaviyo (purchase orders have their own page).
 */
export const GOALS = [
  {
    id: "slow",
    mode: "calm",
    label: "Slow down",
    blurb:
      "Products that will sell out before new stock arrives. Steer shoppers to alternatives and save what's left for your best customers.",
  },
  {
    id: "sell",
    mode: "boost",
    label: "Sell more",
    blurb:
      "Products with more stock than demand. Feature them to shoppers who already looked, instead of a sitewide sale.",
  },
  {
    id: "win",
    mode: "recover",
    label: "Win back",
    blurb: "Products that are sold out. Let the shoppers waiting for them pre-order now.",
  },
] as const satisfies readonly { id: string; mode: Mode; label: string; blurb: string }[];

export type GoalId = (typeof GOALS)[number]["id"];
