import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { WorkspaceGate } from "./WorkspaceGate";

const base = {
  workspace: "demo",
  connected: false,
  account_id: null,
  account_name: null,
  scopes: [],
  connected_at: null,
};

function renderGate() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <WorkspaceGate>
        <p>the app</p>
      </WorkspaceGate>
    </QueryClientProvider>,
  );
}

function respond(...bodies: unknown[]) {
  const fetchMock = vi.fn();
  for (const body of bodies) {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(body), { status: 200 }));
  }
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("WorkspaceGate", () => {
  it("opens the app straight away when the server has no OAuth app", async () => {
    respond({ ...base, oauth_configured: false, chosen: false });
    renderGate();
    expect(await screen.findByText("the app")).toBeInTheDocument();
  });

  it("opens the app when this browser already chose", async () => {
    respond({ ...base, oauth_configured: true, chosen: true });
    renderGate();
    expect(await screen.findByText("the app")).toBeInTheDocument();
  });

  it("offers both stores, then opens the demo store", async () => {
    const chosen = { ...base, oauth_configured: true, chosen: true };
    const fetchMock = respond({ ...base, oauth_configured: true, chosen: false }, chosen, chosen);
    renderGate();
    expect(await screen.findByRole("link", { name: /Connect with Klaviyo/ })).toHaveAttribute(
      "href",
      expect.stringContaining("/oauth/start"),
    );
    fireEvent.click(screen.getByRole("button", { name: "Explore the demo store" }));
    expect(await screen.findByText("the app")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/workspace"),
      expect.objectContaining({ method: "POST", body: JSON.stringify({ workspace: "demo" }) }),
    );
  });

  it("says so when the demo store couldn't be opened", async () => {
    const fetchMock = respond({ ...base, oauth_configured: true, chosen: false });
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "boom" }), { status: 500 }),
    );
    renderGate();
    fireEvent.click(await screen.findByRole("button", { name: "Explore the demo store" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't open the demo store");
  });

  it("drops a failed sign-in from the address once the demo store opens", async () => {
    window.history.replaceState(null, "", "/connect?error=access_denied");
    const chosen = { ...base, oauth_configured: true, chosen: true };
    respond({ ...base, oauth_configured: true, chosen: false }, chosen, chosen);
    renderGate();
    expect(await screen.findByText(/Connecting was cancelled/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Explore the demo store" }));
    expect(await screen.findByText("the app")).toBeInTheDocument();
    expect(window.location.search).toBe("");
    window.history.replaceState(null, "", "/");
  });
});
