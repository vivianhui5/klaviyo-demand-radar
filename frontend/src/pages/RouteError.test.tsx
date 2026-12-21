import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { RouteError } from "./RouteError";

function renderFailing(error: Error) {
  const Broken = () => {
    throw error;
  };
  const router = createMemoryRouter([
    { path: "/", element: <Broken />, errorElement: <RouteError /> },
  ]);
  render(<RouterProvider router={router} />);
}

// React logs caught render errors; keep the test output readable.
beforeEach(() => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});
afterEach(() => {
  vi.restoreAllMocks();
});

test("a page whose code is gone after a redeploy offers a reload", () => {
  renderFailing(new TypeError("Failed to fetch dynamically imported module: /assets/x.js"));
  expect(screen.getByRole("alert")).toHaveTextContent("A new version is available");
  expect(screen.getByRole("button", { name: "Reload" })).toBeInTheDocument();
});

test("any other failure shows the error with a retry", () => {
  renderFailing(new Error("boom"));
  expect(screen.getByRole("alert")).toHaveTextContent("Something went wrong");
  expect(screen.getByRole("alert")).toHaveTextContent("boom");
  expect(screen.getByRole("button", { name: /try again/i })).toBeInTheDocument();
});
