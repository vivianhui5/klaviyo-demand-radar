import type { Action, Mode } from "../api/types";

/**
 * Where a suggestion stands: still open, done in Klaviyo, or set aside. A preview
 * changes nothing in Klaviyo, so a previewed suggestion is still open.
 */
export type ActionState = "to_review" | "done" | "skipped";

export function actionState(action: Action): ActionState {
  if (action.skipped_at) return "skipped";
  // A live run that was refused as "already done" still means it's done.
  if (action.last_status === "succeeded" || action.last_status === "skipped") return "done";
  return "to_review"; // never run, only previewed, or the last live run failed
}

/** One product's open suggestions, with what they should bring in together. */
export interface ProductGroup {
  sku: string;
  actions: Action[];
  expectedRevenue: number;
}

/**
 * Stack suggestions by product: products with the most expected sales first, and
 * within a product its biggest action first. Ties keep the order they came in.
 */
export function groupByProduct(actions: Action[]): ProductGroup[] {
  const groups = new Map<string, ProductGroup>();
  for (const action of actions) {
    const group = groups.get(action.sku) ?? { sku: action.sku, actions: [], expectedRevenue: 0 };
    group.actions.push(action);
    group.expectedRevenue += action.expected_revenue;
    groups.set(action.sku, group);
  }
  const out = [...groups.values()];
  for (const group of out) group.actions.sort((a, b) => b.expected_revenue - a.expected_revenue);
  return out.sort((a, b) => b.expectedRevenue - a.expectedRevenue);
}

export function byState(actions: Action[]): Record<ActionState, Action[]> {
  const out: Record<ActionState, Action[]> = { to_review: [], done: [], skipped: [] };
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
