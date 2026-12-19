/** Typed fetch client for the k:inventory API. */
import type {
  Access,
  Action,
  ActivityEntry,
  Backtest,
  Connection,
  Evaluation,
  Forecasting,
  Health,
  Impact,
  Overview,
  ProductDetail,
  PurchaseOrder,
  RunRequest,
  RunResult,
  SkipRequest,
} from "./types";

/** Same origin by default: production serves the app from the API, and the dev server proxies it. */
export const BASE_URL = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");

/** A non-2xx response. `detail` is FastAPI's error message when it sent one. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
  ) {
    super(detail);
    this.name = "ApiError";
  }
}

async function errorDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
  } catch {
    // Not JSON; fall through to the status text.
  }
  return response.statusText || `Request failed with status ${response.status}`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");
  const response = await fetch(`${BASE_URL}${path}`, { ...init, headers });
  if (!response.ok) throw new ApiError(response.status, await errorDetail(response));
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  health: () => request<Health>("/health"),
  access: () => request<Access>("/api/access"),
  unlock: (code: string) =>
    request<undefined>("/api/access", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code }),
    }),
  overview: () => request<Overview>("/api/overview"),
  product: (sku: string) => request<ProductDetail>(`/api/products/${encodeURIComponent(sku)}`),
  actions: () => request<Action[]>("/api/actions"),
  runActions: (body: RunRequest) =>
    request<RunResult[]>("/api/actions/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  skipActions: (body: SkipRequest) =>
    request<Action[]>("/api/actions/skip", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  activity: () => request<ActivityEntry[]>("/api/activity"),
  backtest: () => request<Backtest>("/api/backtest"),
  forecasting: () => request<Forecasting>("/api/forecasting"),
  evaluateSignals: (signals: string[]) =>
    request<Evaluation>("/api/forecasting/evaluate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ signals }),
    }),
  saveSignals: (signals: string[]) =>
    request<Forecasting>("/api/forecasting", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ signals }),
    }),
  purchaseOrders: () => request<PurchaseOrder[]>("/api/purchase-orders"),
  impact: () => request<Impact>("/api/impact"),
  connection: () => request<Connection>("/api/connection"),
  /** Open the shared demo store, or go back to choosing (`none`). */
  chooseWorkspace: (workspace: "demo" | "none") =>
    request<Connection>("/api/workspace", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ workspace }),
    }),
  disconnect: () =>
    request<Connection>("/api/connection/disconnect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm: true }),
    }),
};

/** The API's answer while a store is still loading in the background; worth retrying. */
export const STORE_LOADING = "store_loading";

export function isStoreLoading(error: unknown): boolean {
  return error instanceof ApiError && error.status === 503 && error.detail === STORE_LOADING;
}

/** Full-page navigation target that starts the Klaviyo OAuth consent flow. */
export const OAUTH_START_URL = `${BASE_URL}/oauth/start`;
