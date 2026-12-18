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
export const modeDescription = (mode: string): string => MODE[mode]?.description ?? "";

const RUN_STATUS: Record<string, TagMeta> = {
  dry_run: { label: "Previewed", tone: "idle", icon: "eye" },
  succeeded: { label: "Done", tone: "ok", icon: "check" },
  failed: { label: "Failed", tone: "bad", icon: "alert-circle" },
  skipped: { label: "Skipped", tone: "idle", icon: "player-skip-forward" },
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

export const signalLabel = (signal: string): string => SIGNAL[signal] ?? humanize(signal);

/** Each action kind's name and the Klaviyo objects it touches (shown as badges). */
const KIND: Record<string, { label: string; objects: string[] }> = {
  pause_promotions: { label: "Pause promotions", objects: ["Catalog"] },
  redirect_to_substitutes: { label: "Redirect to alternatives", objects: ["Catalog", "List"] },
  vip_early_access: { label: "VIP early access", objects: ["Catalog", "List"] },
  open_preorders: { label: "Open pre-orders", objects: ["Catalog", "List"] },
  boost_viewers: { label: "Boost to viewers", objects: ["Catalog", "List"] },
  draft_purchase_order: { label: "Draft purchase order", objects: ["Purchase order"] },
} satisfies Record<ActionKind, { label: string; objects: string[] }>;

export const kindLabel = (kind: string): string => KIND[kind]?.label ?? humanize(kind);
export const kindObjects = (kind: string): string[] => KIND[kind]?.objects ?? [];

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
