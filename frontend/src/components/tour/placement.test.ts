import { describe, expect, it } from "vitest";
import { clampToView, placeCard } from "./placement";

const view = { width: 1400, height: 900 };
const card = { width: 380, height: 200 };

describe("placeCard", () => {
  it("centres the card when there is nothing to point at", () => {
    expect(placeCard(null, card, view)).toEqual({ top: 350, left: 510 });
  });

  it("uses the preferred side when the card fits there", () => {
    const target = { top: 100, left: 300, width: 600, height: 120 };
    expect(placeCard(target, card, view, "below")).toEqual({ top: 236, left: 300 });
  });

  it("flips above when there is no room below", () => {
    const target = { top: 600, left: 300, width: 600, height: 200 };
    expect(placeCard(target, card, view, "below")).toEqual({ top: 384, left: 300 });
  });

  it("keeps the card inside the window horizontally", () => {
    const target = { top: 100, left: 1200, width: 150, height: 40 };
    expect(placeCard(target, card, view, "below").left).toBe(1400 - 380 - 12);
  });

  it("falls back to the bottom-right corner when no side fits", () => {
    const target = { top: 10, left: 10, width: 1380, height: 880 };
    expect(placeCard(target, card, view)).toEqual({ top: 688, left: 1008 });
  });
});

describe("clampToView", () => {
  it("pulls a dragged card back on screen", () => {
    expect(clampToView({ top: -50, left: 2000 }, card, view)).toEqual({ top: 12, left: 1008 });
  });
});
