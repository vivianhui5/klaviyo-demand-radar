import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useChooseWorkspace, useStoreKind } from "./hooks";

const connection = (workspace: "demo" | "account") => ({
  workspace,
  oauth_configured: true,
  chosen: true,
  connected: workspace === "account",
  account_id: null,
  account_name: null,
  scopes: [],
  connected_at: null,
});

function setup(client = new QueryClient({ defaultOptions: { queries: { retry: false } } })) {
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  return { client, wrapper };
}

/** Answers each API path with its body; anything else is a 404. */
function serve(routes: Record<string, unknown>) {
  const fetchMock = vi.fn((input: string) => {
    const path = new URL(input, "http://test").pathname;
    const body = routes[path];
    return Promise.resolve(
      body === undefined
        ? new Response(JSON.stringify({ detail: "Not Found" }), { status: 404 })
        : new Response(JSON.stringify(body), { status: 200 }),
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("useStoreKind", () => {
  it("is unknown until both checks answer", () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => undefined)));
    const { wrapper } = setup();
    const { result } = renderHook(() => useStoreKind(), { wrapper });
    expect(result.current).toBeUndefined();
  });

  it("tells the connected account, the Klaviyo demo and the simulated demo apart", async () => {
    for (const [workspace, source, kind] of [
      ["account", "demo", "account"],
      ["demo", "klaviyo", "demo-klaviyo"],
      ["demo", "demo", "simulated"],
    ] as const) {
      serve({
        "/api/connection": connection(workspace),
        "/health": { status: "ok", version: "1", data_source: source },
      });
      const { wrapper } = setup();
      const { result, unmount } = renderHook(() => useStoreKind(), { wrapper });
      await waitFor(() => {
        expect(result.current).toBe(kind);
      });
      unmount();
    }
  });
});

describe("useChooseWorkspace", () => {
  it("forgets the previous store's data but keeps the access check", async () => {
    serve({ "/api/workspace": connection("demo") });
    const { client, wrapper } = setup();
    client.setQueryData(["access"], { required: true, granted: true });
    client.setQueryData(["overview"], { store_name: "Old store" });
    const { result } = renderHook(() => useChooseWorkspace(), { wrapper });

    await act(() => result.current.mutateAsync("demo"));

    expect(client.getQueryData(["overview"])).toBeUndefined();
    expect(client.getQueryData(["access"])).toEqual({ required: true, granted: true });
    expect(client.getQueryData(["connection"])).toEqual(connection("demo"));
  });
});
