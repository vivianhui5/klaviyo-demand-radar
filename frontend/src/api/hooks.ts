/** React Query hooks, one per endpoint. Components never call `api` directly. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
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

/** Disconnects the Klaviyo account; the store behind every page changes, so refetch all. */
export function useDisconnect() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.disconnect,
    onSettled: () => client.invalidateQueries(),
  });
}

/** Whether live (non dry-run) action runs are possible: a Klaviyo account is connected. */
export function useLiveEnabled(): boolean {
  return useOverview().data?.live_enabled ?? false;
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
