/** Plain-English descriptions of the steps an action run performs in Klaviyo. */
import type { RunStep } from "../api/types";
import { formatNumber } from "./format";
import { KLAVIYO_PRODUCTS_URL, klaviyoFlowUrl, klaviyoListUrl } from "./klaviyo";
import { humanize } from "./labels";

interface KlaviyoLink {
  label: string;
  href: string;
}

interface StepDescription {
  title: string;
  details: [label: string, value: string][];
  link?: KlaviyoLink;
}

/** What each list is for, written to lead into its audience ("...to shoppers who"). */
const LIST_PURPOSE: Record<string, string> = {
  Substitutes: "Show substitutes to",
  "VIP early access": "Offer early access to",
  "Pre-order": "Offer pre-orders to",
  Boost: "Remind",
};

function formatValue(value: unknown): string {
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number") return formatNumber(value);
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return value.map(formatValue).join(", ");
  return JSON.stringify(value);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function entries(record: Record<string, unknown>, skip: string[] = []): [string, string][] {
  return Object.entries(record)
    .filter(([key]) => !skip.includes(key))
    .map(([key, value]) => [humanize(key.replace(/^radar_/, "")), formatValue(value)]);
}

/** "Audrey Sheath Dress in Onyx (SKU-1011)" for each SKU in a comma-separated list, when names are known. */
function withNames(skus: string, names: Record<string, unknown>): string {
  return skus
    .split(",")
    .map((sku) => (typeof names[sku] === "string" ? `${names[sku]} (${sku})` : sku))
    .join(", ");
}

/** The product's name when the step carries it (runs logged before names were added don't). */
function productOf(step: RunStep): string {
  return typeof step.product === "string" ? step.product : formatValue(step.sku);
}

export function describeStep(step: RunStep): StepDescription {
  const product = productOf(step);
  switch (step.step) {
    case "catalog_metadata": {
      const fields = isRecord(step.fields) ? { ...step.fields } : {};
      if (typeof fields.radar_substitutes === "string" && isRecord(step.names)) {
        fields.radar_substitutes = withNames(fields.radar_substitutes, step.names);
      }
      return { title: `Update ${product} in the Klaviyo catalog`, details: entries(fields) };
    }
    case "list": {
      const label = formatValue(step.label);
      const purpose = LIST_PURPOSE[label];
      const href = klaviyoListUrl(step.list_id);
      return {
        title:
          purpose && typeof step.audience === "string"
            ? `${purpose} ${step.audience}`
            : `Build list "${label}"`,
        details: [
          ["Profiles", formatValue(step.profiles)],
          ["List", href ? label : formatValue(step.list_id ?? "none, empty audience")],
        ],
        link: href ? { label: "Open list in Klaviyo", href } : undefined,
      };
    }
    case "flow": {
      const href = klaviyoFlowUrl(step.flow_id);
      return {
        title: `Draft an email flow for ${product}`,
        details: [
          ["Subject", formatValue(step.subject)],
          ["Status", "Draft: review and turn on in Klaviyo"],
        ],
        link: href ? { label: "Open flow in Klaviyo", href } : undefined,
      };
    }
    case "purchase_order":
      return {
        title: `Draft purchase order for ${product}`,
        details: [
          ["Quantity", formatValue(step.quantity)],
          ["Expedite", formatValue(step.expedite)],
        ],
      };
    default:
      return {
        title: humanize(formatValue(step.step)),
        details: entries(step, ["step"]),
      };
  }
}

/**
 * Where to see a live run's changes in Klaviyo: each list and flow it created,
 * and the catalog once if it updated products there (Klaviyo has no link to a
 * single product the API can build, so the catalog is searched by SKU).
 * Only for live runs: a dry run changed nothing.
 */
export function klaviyoLinks(steps: RunStep[]): KlaviyoLink[] {
  const links = steps.map((step) => describeStep(step).link).filter((l) => l !== undefined);
  if (steps.some((step) => step.step === "catalog_metadata"))
    links.push({ label: "Open catalog in Klaviyo", href: KLAVIYO_PRODUCTS_URL });
  return links;
}
