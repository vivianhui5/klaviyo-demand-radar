/** Links into the Klaviyo web app for things a run created. */
const APP = "https://www.klaviyo.com";

/** Klaviyo's product pages use an internal number the API never returns, so
 * the best link for a product is the catalog, where it can be searched by SKU. */
export const KLAVIYO_PRODUCTS_URL = `${APP}/catalog/items`;

/** Dry runs report placeholder ids; those have no page to open. */
function real(id: unknown): id is string {
  return typeof id === "string" && id !== "" && !id.startsWith("dry-run:");
}

export function klaviyoListUrl(id: unknown): string | undefined {
  return real(id) ? `${APP}/list/${id}` : undefined;
}

export function klaviyoFlowUrl(id: unknown): string | undefined {
  return real(id) ? `${APP}/flow/${id}/edit` : undefined;
}
