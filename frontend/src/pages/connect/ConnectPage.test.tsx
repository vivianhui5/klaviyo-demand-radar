import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ConnectPage } from "./ConnectPage";

const account = {
  workspace: "account",
  oauth_configured: true,
  chosen: true,
  connected: true,
  account_id: "A1",
  account_name: "Acme",
  scopes: [],
  connected_at: null,
};

/** Answers GETs by path; POSTs to disconnect go to `onDisconnect`. */
function serve(onDisconnect: () => Response) {
  const routes: Record<string, unknown> = {
    "/health": { status: "ok", version: "1", data_source: "demo" },
    "/api/connection": account,
    "/api/overview": { live_enabled: true },
  };
  const fetchMock = vi.fn((input: string) => {
    const path = new URL(input, "http://test").pathname;
    if (path === "/api/connection/disconnect") return Promise.resolve(onDisconnect());
    return Promise.resolve(new Response(JSON.stringify(routes[path] ?? {}), { status: 200 }));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ConnectPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const disconnectCalls = (fetchMock: ReturnType<typeof serve>) =>
  fetchMock.mock.calls.filter(([url]) => url.includes("/disconnect"));

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Disconnect", () => {
  it("asks first, and cancelling changes nothing", async () => {
    const fetchMock = serve(() => new Response("{}"));
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "Disconnect" }));
    const dialog = screen.getByRole("dialog", { name: "Disconnect your Klaviyo store?" });
    expect(dialog).toHaveTextContent("deletes the data it kept");
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(disconnectCalls(fetchMock)).toHaveLength(0);
  });

  it("disconnects once confirmed, and says so if it fails", async () => {
    const fetchMock = serve(
      () => new Response(JSON.stringify({ detail: "boom" }), { status: 500 }),
    );
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "Disconnect" }));
    const dialog = screen.getByRole("dialog");
    const confirm = [...dialog.querySelectorAll("button")].find((b) => b.textContent === "Disconnect");
    if (!confirm) throw new Error("no confirm button");
    fireEvent.click(confirm);
    await waitFor(() => {
      expect(disconnectCalls(fetchMock)).toHaveLength(1);
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't disconnect");
  });
});
