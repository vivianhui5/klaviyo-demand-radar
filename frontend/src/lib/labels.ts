/**
 * Human labels and visual treatment for the enums the API sends. Tables are
 * checked against the generated API types, so a new status or action kind on
 * the backend fails the typecheck until it gets a label here. Lookups still
 * fall back to the raw value so a version mismatch degrades gracefully.
 */
import type { ActionKind, Mode, Status } from "../api/types";

export type Tone = "ok" | "warn" | "bad" | "info" | "idle";

export interface TagMeta {
  label: string;
  tone: Tone;
  icon?: string;
}

function lookup(table: Record<string, TagMeta>, key: string): TagMeta {
  return table[key] ?? { label: humanize(key), tone: "idle" };
}

/** "back_in_stock" -> "Back in stock" */
export function humanize(key: string): string {
  const text = key.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

const STATUS: Record<string, TagMeta> = {
  sold_out: { label: "Sold out", tone: "bad", icon: "circle-x" },
  short: { label: "Supply short", tone: "bad", icon: "alert-triangle" },
  reorder: { label: "Reorder soon", tone: "warn", icon: "clock" },
  healthy: { label: "Healthy", tone: "ok", icon: "circle-check" },
  overstock: { label: "Overstocked", tone: "info", icon: "stack-2" },
} satisfies Record<Status, TagMeta>;

export const statusMeta = (status: string): TagMeta => lookup(STATUS, status);

/** Statuses where stock runs out before supply can catch up. */
export function isSupplyRisk(status: string): boolean {
  return status === "short" || status === "sold_out";
}

export const MODES = ["calm", "recover", "boost", "supply"] as const satisfies readonly Mode[];

const MODE: Record<string, TagMeta & { description: string }> = {
  calm: {
    label: "Calm",
    tone: "warn",
    description: "Slow demand for products that will sell out before the restock lands.",
  },
  recover: {
    label: "Recover",
    tone: "ok",
    description: "Turn demand for sold-out products into pre-orders instead of losing it.",
  },
  boost: {
    label: "Boost",
    tone: "info",
    description: "Move overstock by targeting shoppers who already showed interest.",
  },
  supply: {
    label: "Supply",
    tone: "idle",
    description: "Draft purchase orders sized to the forecast and supplier lead time.",
  },
} satisfies Record<Mode, TagMeta & { description: string }>;

export const modeMeta = (mode: string): TagMeta => lookup(MODE, mode);

const RUN_STATUS: Record<string, TagMeta> = {
  dry_run: { label: "Previewed", tone: "idle", icon: "eye" },
  succeeded: { label: "Done", tone: "ok", icon: "check" },
  failed: { label: "Failed", tone: "bad", icon: "alert-circle" },
  // A repeat live run is refused so Klaviyo isn't changed twice; the action is still done.
  skipped: { label: "Done", tone: "ok", icon: "check" },
};

/** Outcome of a run; a successful dry run reads as a preview. */
export function runStatusMeta(status: string, dryRun = false): TagMeta {
  return lookup(RUN_STATUS, dryRun && status === "succeeded" ? "dry_run" : status);
}

const SIGNAL: Record<string, string> = {
  views: "Viewed product",
  carts: "Added to cart",
  checkouts: "Started checkout",
  back_in_stock: "Back-in-stock signup",
  email_clicks: "Clicked email",
};

/** A discovered metric's column ("metric_added_to_wishlist") reads as its name. */
export const signalLabel = (signal: string): string =>
  SIGNAL[signal] ?? humanize(signal.replace(/^metric_/, ""));

/** Each action kind's short name. */
const KIND: Record<string, string> = {
  pause_promotions: "Pause promotions",
  redirect_to_substitutes: "Redirect to alternatives",
  vip_early_access: "VIP early access",
  open_preorders: "Open pre-orders",
  boost_viewers: "Boost to viewers",
  draft_purchase_order: "Draft purchase order",
} satisfies Record<ActionKind, string>;

export const kindLabel = (kind: string): string => KIND[kind] ?? humanize(kind);

const CATEGORY_ICON: Record<string, string> = {
  "Blazers & coats": "hanger",
  Dresses: "shirt",
  "Trousers & skirts": "hanger",
  Tops: "shirt",
  "Shoes & accessories": "shoe",
};

export const categoryIcon = (category: string): string => CATEGORY_ICON[category] ?? "package";

/** The demand-shaping mode a product's status calls for, if any. */
export function modeForStatus(status: string): string | null {
  if (status === "sold_out") return "recover";
  if (status === "short" || status === "reorder") return "calm";
  if (status === "overstock") return "boost";
  return null;
}
