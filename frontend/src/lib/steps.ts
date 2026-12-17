/** Plain-English descriptions of the steps an action run performs in Klaviyo. */
import type { RunStep } from "../api/types";
import { formatNumber } from "./format";
import { humanize } from "./labels";

interface StepDescription {
  title: string;
  details: [label: string, value: string][];
}

function formatValue(value: unknown): string {
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number") return formatNumber(value);
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return value.map(formatValue).join(", ");
  return JSON.stringify(value);
}

function entries(record: Record<string, unknown>, skip: string[] = []): [string, string][] {
  return Object.entries(record)
    .filter(([key]) => !skip.includes(key))
    .map(([key, value]) => [humanize(key.replace(/^radar_/, "")), formatValue(value)]);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function describeStep(step: RunStep): StepDescription {
  const sku = formatValue(step.sku);
  switch (step.step) {
    case "catalog_metadata":
      return {
        title: `Update catalog item ${sku}`,
        details: isRecord(step.fields) ? entries(step.fields) : [],
      };
    case "list":
      return {
        title: `Build list "${formatValue(step.label)}"`,
        details: [
          ["Profiles", formatValue(step.profiles)],
          ["List", formatValue(step.list_id)],
        ],
      };
    case "purchase_order":
      return {
        title: `Draft purchase order for ${sku}`,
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
