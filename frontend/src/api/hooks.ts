/** React Query hooks, one per endpoint. Components never call `api` directly. */
import { type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import type { RunRequest, SkipRequest } from "./types";

const queryKeys = {
  health: ["health"],
  overview: ["overview"],
  product: (sku: string) => ["product", sku],
  actions: ["actions"],
  activity: ["activity"],
  backtest: ["backtest"],
  forecasting: ["forecasting"],
  purchaseOrders: ["purchase-orders"],
  impact: ["impact"],
  connection: ["connection"],
} as const;

export const useHealth = () => useQuery({ queryKey: queryKeys.health, queryFn: api.health });

export const useOverview = () =>
  useQuery({ queryKey: queryKeys.overview, queryFn: api.overview });

export const useProduct = (sku: string) =>
  useQuery({ queryKey: queryKeys.product(sku), queryFn: () => api.product(sku) });

export const useActions = () => useQuery({ queryKey: queryKeys.actions, queryFn: api.actions });

export const useActivity = () =>
  useQuery({ queryKey: queryKeys.activity, queryFn: api.activity });

export const useBacktest = () =>
  useQuery({ queryKey: queryKeys.backtest, queryFn: api.backtest, staleTime: Infinity });

export const useForecasting = () =>
  useQuery({ queryKey: queryKeys.forecasting, queryFn: api.forecasting });

/** Backtests a selection of signals without saving it. Each selection is cached. */
export const useSignalEvaluation = (signals: string[] | null) =>
  useQuery({
    queryKey: ["forecasting", "evaluate", ...(signals ?? [])],
    queryFn: () => api.evaluateSignals(signals ?? []),
    enabled: signals !== null && signals.length > 0,
    staleTime: Infinity,
    retry: false,
  });

/** Saves the forecast signals. Forecasts, decisions and actions all follow, so refetch all. */
export function useSaveSignals() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.saveSignals,
    onSuccess: (data) => client.setQueryData(queryKeys.forecasting, data),
    onSettled: () => client.invalidateQueries(),
  });
}

export const usePurchaseOrders = () =>
  useQuery({ queryKey: queryKeys.purchaseOrders, queryFn: api.purchaseOrders });

export const useImpact = () =>
  useQuery({ queryKey: queryKeys.impact, queryFn: api.impact, staleTime: Infinity, retry: false });

export const useConnection = () =>
  useQuery({ queryKey: queryKeys.connection, queryFn: api.connection });

/**
 * Which store the pages show: this browser's own Klaviyo account, the shared demo
 * store in a Klaviyo test account, or the simulated demo store. Undefined until
 * the connection and health checks answer, so nothing guesses while they load.
 */
export type StoreKind = "account" | "demo-klaviyo" | "simulated";

export function useStoreKind(): StoreKind | undefined {
  const connection = useConnection().data;
  const health = useHealth().data;
  if (connection?.workspace === "account") return "account";
  if (!connection || !health) return undefined;
  return health.data_source === "klaviyo" ? "demo-klaviyo" : "simulated";
}

/** Forget every store-derived query, so nothing from the previous store flashes on screen. */
function resetStore(client: QueryClient) {
  return client.resetQueries({ predicate: (query) => query.queryKey[0] !== "access" });
}

/** Disconnects this browser's Klaviyo account; the store behind every page changes. */
export function useDisconnect() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.disconnect,
    onSettled: () => resetStore(client),
  });
}

/** Opens the shared demo store, or goes back to the choice. */
export function useChooseWorkspace() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.chooseWorkspace,
    onSuccess: async (connection) => {
      await resetStore(client);
      client.setQueryData(queryKeys.connection, connection);
    },
  });
}

/**
 * Whether live (non dry-run) action runs are possible: a Klaviyo account is
 * connected. Undefined while the overview loads, so callers can wait to say.
 */
export function useLiveEnabled(): boolean | undefined {
  return useOverview().data?.live_enabled;
}

/** Runs actions, then refreshes everything that shows their last status. */
export function useRunActions() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: RunRequest) => api.runActions(body),
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.actions }),
        client.invalidateQueries({ queryKey: ["product"] }),
        client.invalidateQueries({ queryKey: queryKeys.activity }),
      ]),
  });
}

/** Sets suggestions aside or restores them; only the action list changes. */
export function useSkipActions() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: SkipRequest) => api.skipActions(body),
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.actions }),
        client.invalidateQueries({ queryKey: ["product"] }),
      ]),
  });
}
