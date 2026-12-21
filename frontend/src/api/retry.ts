/** How React Query retries failed requests. */
import { ApiError, isStoreLoading } from "./client";

// A live account can take several minutes to load the first time.
const STORE_LOADING_RETRIES = 200;
const STORE_LOADING_DELAY_MS = 3000;
const MAX_DELAY_MS = 30_000;

/**
 * Keep asking while the store loads in the background; retry other network and
 * server errors once; a 4xx won't change on retry.
 */
export function shouldRetry(failureCount: number, error: Error): boolean {
  if (isStoreLoading(error)) return failureCount < STORE_LOADING_RETRIES;
  const clientError = error instanceof ApiError && error.status < 500;
  return !clientError && failureCount < 1;
}

/** A steady poll while the store loads; exponential backoff otherwise. */
export function retryDelay(failureCount: number, error: Error): number {
  return isStoreLoading(error)
    ? STORE_LOADING_DELAY_MS
    : Math.min(1000 * 2 ** failureCount, MAX_DELAY_MS);
}
