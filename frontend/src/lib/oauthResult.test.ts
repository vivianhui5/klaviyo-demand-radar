import { afterEach, describe, expect, it } from "vitest";
import { clearOAuthResult, oauthErrorMessage, readOAuthResult } from "./oauthResult";

afterEach(() => {
  window.history.replaceState(null, "", "/");
});

describe("OAuth result", () => {
  it("reads the outcome the callback left in the URL", () => {
    expect(readOAuthResult("?error=access_denied")).toEqual({ error: "access_denied", connected: false });
    expect(readOAuthResult("?connected=1")).toEqual({ error: null, connected: true });
    expect(readOAuthResult("")).toEqual({ error: null, connected: false });
  });

  it("explains known errors and quotes unknown ones", () => {
    expect(oauthErrorMessage("access_denied")).toBe("Connecting was cancelled in Klaviyo.");
    expect(oauthErrorMessage("weird")).toBe("Klaviyo returned “weird”.");
  });

  it("clears only its own parameters, keeping the router's state", () => {
    window.history.replaceState({ key: "abc" }, "", "/connect?error=access_denied&tour=3#top");
    clearOAuthResult();
    expect(window.location.pathname + window.location.search + window.location.hash).toBe(
      "/connect?tour=3#top",
    );
    expect(window.history.state).toEqual({ key: "abc" });
  });
});
