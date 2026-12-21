/**
 * The outcome Klaviyo's OAuth callback leaves in the URL: `?connected=1`, or
 * `?error=<code>` (backend/src/demand_radar/api/app.py oauth_callback).
 */

const OAUTH_ERRORS: Record<string, string> = {
  access_denied: "Connecting was cancelled in Klaviyo.",
  invalid_state: "That sign-in link expired or was already used. Try connecting again.",
  account_unknown: "Klaviyo didn't say which account it was. Try connecting again.",
  missing_code: "Klaviyo didn't finish the sign-in. Try connecting again.",
};

const PARAMS = ["error", "connected"] as const;

export function oauthErrorMessage(code: string): string {
  return OAUTH_ERRORS[code] ?? `Klaviyo returned “${code}”.`;
}

export interface OAuthResult {
  error: string | null;
  connected: boolean;
}

export function readOAuthResult(search: string = window.location.search): OAuthResult {
  const params = new URLSearchParams(search);
  return { error: params.get("error"), connected: params.has("connected") };
}

/** Drop the outcome from the address once shown, so a reload or a later visit doesn't repeat it. */
export function clearOAuthResult(): void {
  const url = new URL(window.location.href);
  if (!PARAMS.some((p) => url.searchParams.has(p))) return;
  for (const p of PARAMS) url.searchParams.delete(p);
  // Keep the router's history state so back and forward still work.
  window.history.replaceState(window.history.state, "", url);
}
