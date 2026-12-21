import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy } from "react";
import { createBrowserRouter, Navigate, RouterProvider } from "react-router-dom";
import { retryDelay, shouldRetry } from "./api/retry";
import { AccessGate } from "./components/access/AccessGate";
import { WorkspaceGate } from "./components/access/WorkspaceGate";
import { AppShell } from "./components/layout/AppShell";
import { ActionsPage } from "./pages/actions/ActionsPage";
import { ConnectPage } from "./pages/connect/ConnectPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { OverviewPage } from "./pages/overview/OverviewPage";
import { PurchaseOrderPage } from "./pages/purchase-orders/PurchaseOrderPage";
import { PurchaseOrdersPage } from "./pages/purchase-orders/PurchaseOrdersPage";
import { RouteError } from "./pages/RouteError";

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
    // The shell itself failed: nothing to draw the page inside.
    errorElement: <RouteError standalone />,
    children: [
      {
        // A page failed to render or its code failed to load: show it inside the shell.
        errorElement: <RouteError />,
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
