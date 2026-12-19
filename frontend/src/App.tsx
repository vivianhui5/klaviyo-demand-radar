import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy } from "react";
import { createBrowserRouter, Navigate, RouterProvider } from "react-router-dom";
import { ApiError, isStoreLoading } from "./api/client";
import { AccessGate } from "./components/access/AccessGate";
import { WorkspaceGate } from "./components/access/WorkspaceGate";
import { AppShell } from "./components/layout/AppShell";
import { ActionsPage } from "./pages/actions/ActionsPage";
import { ConnectPage } from "./pages/connect/ConnectPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { OverviewPage } from "./pages/overview/OverviewPage";
import { PurchaseOrderPage } from "./pages/purchase-orders/PurchaseOrderPage";
import { PurchaseOrdersPage } from "./pages/purchase-orders/PurchaseOrdersPage";

// A live account can take several minutes to load the first time.
const STORE_LOADING_RETRIES = 200;
const STORE_LOADING_DELAY_MS = 3000;

/**
 * Keep asking while the store loads in the background; retry other network and
 * server errors once; a 4xx won't change on retry.
 */
function shouldRetry(failureCount: number, error: Error): boolean {
  if (isStoreLoading(error)) return failureCount < STORE_LOADING_RETRIES;
  const clientError = error instanceof ApiError && error.status < 500;
  return !clientError && failureCount < 1;
}

function retryDelay(failureCount: number, error: Error): number {
  return isStoreLoading(error) ? STORE_LOADING_DELAY_MS : Math.min(1000 * 2 ** failureCount, 30_000);
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 60_000, retry: shouldRetry, retryDelay, refetchOnWindowFocus: false },
  },
});

// Chart pages load on demand so Chart.js stays out of the initial bundle.
const ProductPage = lazy(() =>
  import("./pages/product/ProductPage").then((m) => ({ default: m.ProductPage })),
);
const ForecastingPage = lazy(() =>
  import("./pages/forecasting/ForecastingPage").then((m) => ({ default: m.ForecastingPage })),
);

const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <OverviewPage /> },
      { path: "products/:sku", element: <ProductPage /> },
      { path: "actions", element: <ActionsPage /> },
      { path: "forecasting", element: <ForecastingPage /> },
      // Accuracy and impact became the Forecasting page.
      { path: "backtest", element: <Navigate to="/forecasting" replace /> },
      { path: "purchase-orders", element: <PurchaseOrdersPage /> },
      { path: "purchase-orders/:supplier", element: <PurchaseOrderPage /> },
      // The actions log merged into Actions; keep old links working.
      { path: "activity", element: <Navigate to="/actions?tab=done" replace /> },
      { path: "connect", element: <ConnectPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AccessGate>
        <WorkspaceGate>
          <RouterProvider router={router} />
        </WorkspaceGate>
      </AccessGate>
    </QueryClientProvider>
  );
}
