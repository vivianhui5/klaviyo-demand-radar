import { describe, expect, it } from "vitest";
import { ApiError } from "./client";
import { retryDelay, shouldRetry } from "./retry";

const loading = new ApiError(503, "store_loading");

describe("shouldRetry", () => {
  it("keeps polling while the store loads", () => {
    expect(shouldRetry(0, loading)).toBe(true);
    expect(shouldRetry(150, loading)).toBe(true);
    expect(shouldRetry(200, loading)).toBe(false);
  });

  it("retries server and network errors once", () => {
    expect(shouldRetry(0, new ApiError(500, "boom"))).toBe(true);
    expect(shouldRetry(1, new ApiError(500, "boom"))).toBe(false);
    expect(shouldRetry(0, new TypeError("Failed to fetch"))).toBe(true);
    expect(shouldRetry(0, new ApiError(503, "maintenance"))).toBe(true);
  });

  it("never retries a client error", () => {
    expect(shouldRetry(0, new ApiError(404, "Not found"))).toBe(false);
    expect(shouldRetry(0, new ApiError(422, "Not enough history"))).toBe(false);
  });
});

describe("retryDelay", () => {
  it("polls at a steady pace while the store loads", () => {
    expect(retryDelay(1, loading)).toBe(3000);
    expect(retryDelay(50, loading)).toBe(3000);
  });

  it("backs off exponentially up to 30 seconds otherwise", () => {
    const error = new ApiError(500, "boom");
    expect(retryDelay(0, error)).toBe(1000);
    expect(retryDelay(2, error)).toBe(4000);
    expect(retryDelay(10, error)).toBe(30_000);
  });
});
