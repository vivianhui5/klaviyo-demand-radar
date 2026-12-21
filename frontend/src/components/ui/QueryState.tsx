import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { ApiError, isStoreLoading } from "../../api/client";
import { Button } from "./Button";
import { Icon } from "./Icon";
import "./QueryState.css";

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div className="state" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <span>{label}…</span>
    </div>
  );
}

interface EmptyStateProps {
  icon?: string;
  title: string;
  children?: ReactNode;
}

export function EmptyState({ icon = "inbox", title, children }: EmptyStateProps) {
  return (
    <div className="state">
      <Icon name={icon} />
      <p className="state-title">{title}</p>
      {children && <p>{children}</p>}
    </div>
  );
}

function errorMessage(error: Error): string {
  if (error instanceof ApiError) return error.detail;
  if (error instanceof TypeError) return "Can't reach k:inventory. Check your connection and try again.";
  return error.message;
}

export function ErrorState({ error, onRetry }: { error: Error; onRetry: () => void }) {
  return (
    <div className="state state-error" role="alert">
      <Icon name="alert-circle" />
      <p className="state-title">Something went wrong</p>
      <p>{errorMessage(error)}</p>
      <Button size="sm" icon="refresh" onClick={onRetry}>
        Try again
      </Button>
    </div>
  );
}

interface QueryStateProps<T> {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
  /** Return true when the data has nothing to show; `empty` renders instead. */
  isEmpty?: (data: T) => boolean;
  empty?: ReactNode;
  loadingLabel?: string;
  /** Title for a 422: the API can't compute this for the current store. */
  unavailableTitle?: string;
}

/** A 422 means "not computable for this store", which retrying won't change. */
function isUnavailable(error: Error): error is ApiError {
  return error instanceof ApiError && error.status === 422;
}

/** Renders loading, error and empty states for a query, then `children` with its data. */
export function QueryState<T>({
  query,
  children,
  isEmpty,
  empty,
  loadingLabel,
  unavailableTitle = "Not available for this store",
}: QueryStateProps<T>) {
  if (query.isPending && isStoreLoading(query.failureReason)) {
    return (
      <Loading label="Reading the store from Klaviyo. The first time takes a few minutes" />
    );
  }
  if (query.isPending) return <Loading label={loadingLabel} />;
  if (query.isError && isUnavailable(query.error)) {
    return (
      <EmptyState icon="info-circle" title={unavailableTitle}>
        {query.error.detail}
      </EmptyState>
    );
  }
  if (query.isError) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  if (isEmpty?.(query.data)) return <>{empty}</>;
  return <>{children(query.data)}</>;
}
