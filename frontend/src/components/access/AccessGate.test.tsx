import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AccessGate } from "./AccessGate";

function renderGate() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <AccessGate>
        <p>the app</p>
      </AccessGate>
    </QueryClientProvider>,
  );
}

function respond(...responses: Array<{ status: number; body?: unknown }>) {
  const fetchMock = vi.fn();
  for (const r of responses) {
    fetchMock.mockResolvedValueOnce(
      new Response(r.body === undefined ? null : JSON.stringify(r.body), { status: r.status }),
    );
  }
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("AccessGate", () => {
  it("renders the app when no code is required", async () => {
    respond({ status: 200, body: { required: false, granted: true } });
    renderGate();
    expect(await screen.findByText("the app")).toBeInTheDocument();
  });

  it("asks for the code, shows a wrong code, then unlocks", async () => {
    const fetchMock = respond(
      { status: 200, body: { required: true, granted: false } },
      { status: 401, body: { detail: "That code isn't right" } },
      { status: 204 },
    );
    renderGate();
    const input = await screen.findByLabelText("Access code");
    expect(screen.queryByText("the app")).not.toBeInTheDocument();

    fireEvent.change(input, { target: { value: "rose" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("isn't right");

    fireEvent.change(input, { target: { value: "tulip" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByText("the app")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenLastCalledWith(
      expect.stringContaining("/api/access"),
      expect.objectContaining({ method: "POST", body: JSON.stringify({ code: "tulip" }) }),
    );
  });
});
