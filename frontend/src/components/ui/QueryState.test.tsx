import type { UseQueryResult } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { ApiError } from "../../api/client";
import { QueryState } from "./QueryState";

function failed(error: Error): UseQueryResult<string> {
  return {
    isPending: false,
    isError: true,
    error,
    refetch: () => Promise.resolve(),
  } as unknown as UseQueryResult<string>;
}

test("a 422 explains why the data is unavailable, with no retry", () => {
  const error = new ApiError(422, "The backtest needs 120 days of history; this store has 52.");
  render(
    <QueryState query={failed(error)} unavailableTitle="Not enough history yet">
      {(data) => data}
    </QueryState>,
  );
  expect(screen.getByText("Not enough history yet")).toBeInTheDocument();
  expect(screen.getByText(/needs 120 days/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /try again/i })).not.toBeInTheDocument();
});

test("other errors still offer a retry", () => {
  render(<QueryState query={failed(new ApiError(500, "boom"))}>{(data) => data}</QueryState>);
  expect(screen.getByRole("alert")).toHaveTextContent("Something went wrong");
  expect(screen.getByRole("button", { name: /try again/i })).toBeInTheDocument();
});
